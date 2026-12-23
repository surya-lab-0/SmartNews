from abc import ABC, abstractmethod
from dataclasses import dataclass
import re

TOPICAL_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Artificial Intelligence": (
        "artificial intelligence",
        "machine learning",
        "deep learning",
        "neural network",
        "generative ai",
        "large language model",
        "llm",
        "chatbot",
        "openai",
        "anthropic",
        "deepmind",
        "ai model",
        "ai regulation",
        "computer vision",
    ),
    "Technology": (
        "software",
        "cybersecurity",
        "cloud",
        "semiconductor",
        "chip",
        "smartphone",
        "operating system",
        "browser",
        "data center",
        "developer",
        "open source",
        "tech",
        "robotics",
        "5g",
        "hardware",
        "internet",
    ),
    "Science": (
        "science",
        "researchers",
        "scientists",
        "nasa",
        "isro",
        "space",
        "astronomy",
        "physics",
        "biology",
        "genetics",
        "climate",
        "ocean",
        "fossil",
        "laboratory",
        "peer-reviewed",
        "discovery",
        "telescope",
    ),
    "Business": (
        "market",
        "stocks",
        "economy",
        "economic",
        "inflation",
        "interest rate",
        "central bank",
        "rbi",
        "federal reserve",
        "startup",
        "funding",
        "revenue",
        "earnings",
        "ipo",
        "acquisition",
        "trade",
        "corporate",
        "finance",
    ),
    "Sports": (
        "cricket",
        "football",
        "soccer",
        "tennis",
        "olympics",
        "ipl",
        "world cup",
        "championship",
        "tournament",
        "match",
        "goal",
        "athlete",
        "coach",
        "league",
        "badminton",
        "chess",
    ),
    "Politics": (
        "election",
        "parliament",
        "congress",
        "senate",
        "minister",
        "government",
        "legislation",
        "bill",
        "policy",
        "supreme court",
        "diplomacy",
        "treaty",
        "campaign",
        "voting",
        "cabinet",
    ),
    "Education": (
        "university",
        "college",
        "school",
        "student",
        "curriculum",
        "exam",
        "scholarship",
        "edtech",
        "academic",
        "campus",
        "literacy",
        "teacher",
        "faculty",
        "admissions",
    ),
}

GEOGRAPHIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Indian News": (
        "india",
        "indian",
        "new delhi",
        "mumbai",
        "bengaluru",
        "hyderabad",
        "chennai",
        "kolkata",
        "lok sabha",
        "rajya sabha",
        "rbi",
        "sebi",
        "isro",
        "maharashtra",
        "karnataka",
        "tamil nadu",
    ),
    "World News": (
        "united nations",
        "european union",
        "washington",
        "london",
        "tokyo",
        "beijing",
        "global",
        "international",
        "summit",
        "geopolitics",
        "foreign",
        "nato",
        "middle east",
        "africa",
        "europe",
    ),
}


def _compile_patterns(mapping: dict[str, tuple[str, ...]]) -> dict[str, list[re.Pattern[str]]]:
    compiled: dict[str, list[re.Pattern[str]]] = {}
    for category, keywords in mapping.items():
        compiled[category] = [
            re.compile(rf"\b{re.escape(kw)}\b", re.IGNORECASE)
            for kw in keywords
        ]
    return compiled


_COMPILED_TOPICAL = _compile_patterns(TOPICAL_KEYWORDS)
_COMPILED_GEOGRAPHIC = _compile_patterns(GEOGRAPHIC_KEYWORDS)


@dataclass(frozen=True)
class CategoryPrediction:
    category: str
    confidence: float
    is_geographic: bool = False
    is_primary: bool = False


class BaseCategorizer(ABC):
    """Abstract interface allowing an ML/NLP classifier to replace rule-based categorization."""

    @abstractmethod
    def categorize(
        self,
        title: str,
        summary: str | None = None,
        content: str | None = None,
        seed_category: str | None = None,
        region: str | None = None,
    ) -> list[str]:
        raise NotImplementedError

    def categorize_with_confidence(
        self,
        title: str,
        summary: str | None = None,
        content: str | None = None,
        seed_category: str | None = None,
        region: str | None = None,
    ) -> list[CategoryPrediction]:
        cats = self.categorize(
            title,
            summary=summary,
            content=content,
            seed_category=seed_category,
            region=region,
        )
        return [
            CategoryPrediction(
                category=c,
                confidence=0.8 if idx == 0 else 0.65,
                is_geographic=c in GEOGRAPHIC_KEYWORDS,
                is_primary=idx == 0,
            )
            for idx, c in enumerate(cats)
        ]


class RuleBasedCategorizer(BaseCategorizer):
    @staticmethod
    def _score_patterns(
        patterns: list[re.Pattern[str]],
        title: str,
        body: str,
    ) -> float:
        title_hits = sum(1 for p in patterns if p.search(title))
        body_hits = sum(1 for p in patterns if p.search(body))
        if title_hits == 0 and body_hits == 0:
            return 0.0
        raw = 0.45 + (title_hits * 0.25) + (body_hits * 0.12)
        return round(min(0.99, raw), 3)

    def categorize_with_confidence(
        self,
        title: str,
        summary: str | None = None,
        content: str | None = None,
        seed_category: str | None = None,
        region: str | None = None,
    ) -> list[CategoryPrediction]:
        body_corpus = " ".join(part for part in (summary, content) if part)
        scores: dict[str, float] = {}

        if seed_category and (
            seed_category in TOPICAL_KEYWORDS or seed_category in GEOGRAPHIC_KEYWORDS
        ):
            scores[seed_category] = 0.72

        for category, patterns in _COMPILED_TOPICAL.items():
            conf = self._score_patterns(patterns, title, body_corpus)
            if conf > 0.0:
                scores[category] = max(scores.get(category, 0.0), conf)
                if seed_category == category:
                    scores[category] = round(min(0.99, scores[category] + 0.12), 3)

        if region == "india":
            scores["Indian News"] = max(scores.get("Indian News", 0.0), 0.70)

        for geo_category, patterns in _COMPILED_GEOGRAPHIC.items():
            conf = self._score_patterns(patterns, title, body_corpus)
            if conf > 0.0:
                scores[geo_category] = max(scores.get(geo_category, 0.0), conf)
                if seed_category == geo_category:
                    scores[geo_category] = round(min(0.99, scores[geo_category] + 0.12), 3)

        if not scores:
            scores["World News"] = 0.50

        # Order highest confidence first, preserving seed preference on ties
        ranked = sorted(
            scores.items(),
            key=lambda item: (item[1], item[0] == seed_category),
            reverse=True,
        )
        return [
            CategoryPrediction(
                category=cat,
                confidence=conf,
                is_geographic=cat in GEOGRAPHIC_KEYWORDS,
                is_primary=(idx == 0),
            )
            for idx, (cat, conf) in enumerate(ranked)
        ]

    def categorize(
        self,
        title: str,
        summary: str | None = None,
        content: str | None = None,
        seed_category: str | None = None,
        region: str | None = None,
    ) -> list[str]:
        predictions = self.categorize_with_confidence(
            title,
            summary=summary,
            content=content,
            seed_category=seed_category,
            region=region,
        )
        return [p.category for p in predictions]
