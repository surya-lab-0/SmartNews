from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Sequence

from app.config import get_settings

SOURCE_CREDIBILITY_REGISTRY: dict[str, float] = {
    "nature": 95.0,
    "reuters": 94.0,
    "associated press": 94.0,
    "ap news": 94.0,
    "bbc": 90.0,
    "bbc technology": 90.0,
    "bbc science & environment": 91.0,
    "bbc business": 90.0,
    "bbc sport": 88.0,
    "bbc politics": 89.0,
    "bbc world": 90.0,
    "bbc education": 89.0,
    "the hindu": 88.0,
    "the hindu national": 88.0,
    "the hindu business": 88.0,
    "the hindu sport": 86.0,
    "the hindu education": 87.0,
    "npr": 89.0,
    "mit technology review": 90.0,
    "sciencedaily": 87.0,
    "indian express": 84.0,
    "indian express india": 84.0,
    "ars technica": 84.0,
    "the verge": 86.0,
    "techcrunch": 85.0,
    "techcrunch ai": 85.0,
    "wired": 86.0,
    "ieee spectrum": 90.0,
    "livemint": 82.0,
    "espn": 82.0,
    "education week": 84.0,
    "inside higher ed": 83.0,
    "google news": 74.0,
    "google news ai": 74.0,
}

HIGH_IMPACT_KEYWORDS: tuple[str, ...] = (
    "breakthrough",
    "discovery",
    "historic",
    "emergency",
    "national security",
    "supreme court",
    "legislation",
    "parliament passes",
    "congress passes",
    "central bank",
    "federal reserve",
    "reserve bank",
    "rbi",
    "interest rate",
    "inflation",
    "recession",
    "treaty",
    "ceasefire",
    "sanctions",
    "climate",
    "isro",
    "nasa",
    "nuclear",
    "vaccine",
    "clinical trial",
    "zero-day",
    "critical vulnerability",
    "ransomware",
    "regulation",
    "ai safety",
    "billion",
    "trillion",
    "election",
    "summit",
    "pandemic",
)

MODERATE_IMPACT_KEYWORDS: tuple[str, ...] = (
    "announces",
    "launches",
    "policy",
    "researchers",
    "scientists",
    "study",
    "report",
    "funding",
    "ipo",
    "acquisition",
    "partnership",
    "mission",
    "spacecraft",
    "telescope",
    "semiconductor",
    "AI model",
    "open source",
    "championship",
    "world cup",
    "olympics",
    "curriculum",
    "university",
    "scholarship",
    "infrastructure",
    "budget",
)

LOW_IMPACT_PENALTY_KEYWORDS: tuple[str, ...] = (
    "buying guide",
    "best deals",
    "promo code",
    "sponsored",
    "opinion:",
    "editorial:",
    "rumor",
    "gossip",
    "celebrity",
    "horoscope",
    "top 10",
    "review:",
    "hands-on",
    "weekly roundup",
)

NOVELTY_BOOST_KEYWORDS: tuple[str, ...] = (
    "first-ever",
    "first time",
    "newly discovered",
    "discovers",
    "unveils",
    "announces",
    "approves",
    "passes",
    "launches",
    "releases",
    "published today",
    "breaking",
    "wins",
    "reaches",
)

RECAP_PENALTY_KEYWORDS: tuple[str, ...] = (
    "recap",
    "what we know",
    "explained:",
    "timeline:",
    "in case you missed",
    "roundup",
    "best of",
    "look back",
)


@dataclass
class ImportanceBreakdown:
    importance_score: float
    importance_level: str  # CRITICAL | HIGH | MEDIUM | LOW
    impact_score: float
    novelty_score: float
    source_credibility_score: float
    relevance_score: float
    timeliness_score: float
    coverage_score: float
    reason: str


@dataclass
class QualificationDecision:
    is_qualified: bool
    reason: str


def _keyword_hits(text: str, keywords: Sequence[str]) -> int:
    lowered = text.lower()
    return sum(1 for kw in keywords if kw in lowered)


def score_source_credibility(publisher: str | None) -> float:
    clean = re.sub(r"\s+", " ", (publisher or "").strip().lower())
    if not clean or clean == "unknown":
        return 45.0
    if clean in SOURCE_CREDIBILITY_REGISTRY:
        return SOURCE_CREDIBILITY_REGISTRY[clean]
    for key, val in SOURCE_CREDIBILITY_REGISTRY.items():
        if key in clean or clean in key:
            return val
    return 66.0


def score_impact(title: str, summary: str | None, content: str | None) -> float:
    title_text = title or ""
    body_text = " ".join(part for part in (title, summary, content) if part)
    high_title_hits = _keyword_hits(title_text, HIGH_IMPACT_KEYWORDS)
    high_body_hits = _keyword_hits(body_text, HIGH_IMPACT_KEYWORDS)
    mod_hits = _keyword_hits(body_text, MODERATE_IMPACT_KEYWORDS)
    penalty_hits = _keyword_hits(body_text, LOW_IMPACT_PENALTY_KEYWORDS)

    # Neutral substantive baseline of 44 plus transparent keyword evidence
    score = 44.0 + min(34.0, high_title_hits * 14.0 + high_body_hits * 7.0) + min(18.0, mod_hits * 4.5)
    score -= min(30.0, penalty_hits * 14.0)
    if content and len(content) >= 200:
        score += 4.0
    return round(max(5.0, min(100.0, score)), 2)


def score_novelty(
    title: str,
    summary: str | None,
    *,
    is_duplicate: bool = False,
) -> float:
    corpus = f"{title} {summary or ''}"
    boost_hits = _keyword_hits(corpus, NOVELTY_BOOST_KEYWORDS)
    recap_hits = _keyword_hits(corpus, RECAP_PENALTY_KEYWORDS)
    score = 54.0 + min(34.0, boost_hits * 11.0) - min(30.0, recap_hits * 15.0)
    if is_duplicate:
        score = min(score, 28.0)
    return round(max(5.0, min(100.0, score)), 2)


def score_relevance(
    category_confidence: float,
    quality_score: float,
    matched_category_count: int = 1,
) -> float:
    # Confident classification + complete metadata raises category relevance
    conf_component = max(0.0, min(1.0, category_confidence)) * 75.0
    quality_component = max(0.0, min(100.0, quality_score)) * 0.20
    specificity_bonus = 5.0 if 1 <= matched_category_count <= 3 else 2.0
    return round(max(10.0, min(100.0, conf_component + quality_component + specificity_bonus)), 2)


def score_timeliness(
    published_at: datetime | None,
    discovered_at: datetime | None = None,
    now_utc: datetime | None = None,
) -> tuple[float, float | None]:
    now = now_utc or datetime.now(timezone.utc)
    if published_at is not None:
        ref = published_at if published_at.tzinfo else published_at.replace(tzinfo=timezone.utc)
        age_hours = max(0.0, (now - ref).total_seconds() / 3600.0)
        if age_hours <= 6:
            return 100.0, age_hours
        if age_hours <= 12:
            return 92.0, age_hours
        if age_hours <= 24:
            return 82.0, age_hours
        if age_hours <= 48:
            return 68.0, age_hours
        if age_hours <= 72:
            return 54.0, age_hours
        if age_hours <= 168:
            return 38.0, age_hours
        if age_hours <= 336:
            return 22.0, age_hours
        return 10.0, age_hours

    if discovered_at is not None:
        ref = discovered_at if discovered_at.tzinfo else discovered_at.replace(tzinfo=timezone.utc)
        age_hours = max(0.0, (now - ref).total_seconds() / 3600.0)
        # Missing publication timestamp is slightly capped at 60 until verified
        return (60.0 if age_hours <= 24 else 35.0), None

    return 40.0, None


def score_coverage(coverage_count: int) -> float:
    if coverage_count >= 4:
        return 100.0
    if coverage_count == 3:
        return 88.0
    if coverage_count == 2:
        return 72.0
    return 45.0


def evaluate_article_importance(
    *,
    title: str,
    summary: str | None = None,
    content: str | None = None,
    publisher: str | None = None,
    published_at: datetime | None = None,
    discovered_at: datetime | None = None,
    category_confidence: float = 0.72,
    matched_category_count: int = 1,
    quality_score: float = 70.0,
    coverage_count: int = 1,
    is_duplicate: bool = False,
    now_utc: datetime | None = None,
) -> ImportanceBreakdown:
    """Compute subscriber-count-independent global news importance on a 0-100 scale."""
    settings = get_settings()

    impact = score_impact(title, summary, content)
    novelty = score_novelty(title, summary, is_duplicate=is_duplicate)
    credibility = score_source_credibility(publisher)
    relevance = score_relevance(category_confidence, quality_score, matched_category_count)
    timeliness, age_hours = score_timeliness(published_at, discovered_at, now_utc=now_utc)
    coverage = score_coverage(coverage_count)

    weighted = (
        settings.importance_weight_impact * impact
        + settings.importance_weight_novelty * novelty
        + settings.importance_weight_credibility * credibility
        + settings.importance_weight_relevance * relevance
        + settings.importance_weight_timeliness * timeliness
        + settings.importance_weight_coverage * coverage
    )
    total_score = round(max(0.0, min(100.0, weighted)), 2)

    is_recent_for_breaking = age_hours is None or age_hours <= 48.0
    if (
        total_score >= settings.importance_threshold_critical
        and is_recent_for_breaking
        and impact >= 72.0
        and novelty >= 60.0
        and not is_duplicate
    ):
        level = "CRITICAL"
    elif total_score >= settings.importance_threshold_high:
        level = "HIGH"
    elif total_score >= settings.importance_threshold_medium:
        level = "MEDIUM"
    else:
        level = "LOW"

    reason = (
        f"{level} importance ({total_score:.1f}/100): "
        f"Impact {impact:.0f}, Novelty {novelty:.0f}, Credibility {credibility:.0f}, "
        f"Relevance {relevance:.0f}, Timeliness {timeliness:.0f}, Coverage {coverage:.0f} "
        f"({coverage_count} independent source{'s' if coverage_count != 1 else ''})."
    )
    if total_score >= settings.importance_threshold_critical and level != "CRITICAL":
        reason += " Capped at HIGH because breaking status requires a recent significant development."

    return ImportanceBreakdown(
        importance_score=total_score,
        importance_level=level,
        impact_score=impact,
        novelty_score=novelty,
        source_credibility_score=credibility,
        relevance_score=relevance,
        timeliness_score=timeliness,
        coverage_score=coverage,
        reason=reason,
    )


def evaluate_global_qualification(
    *,
    quality_score: float,
    quality_status: str,
    importance_score: float,
    is_duplicate: bool,
    min_quality_score: float | None = None,
    min_importance_score: float | None = None,
) -> QualificationDecision:
    """Stage 1 global news pool qualification independent of subscriber counts."""
    settings = get_settings()
    min_q = (
        min_quality_score
        if min_quality_score is not None
        else settings.quality_min_qualified_score
    )
    min_imp = (
        min_importance_score
        if min_importance_score is not None
        else settings.newsletter_min_importance_score
    )

    if quality_status == "FAILED":
        return QualificationDecision(False, "Excluded: article quality status is FAILED")
    if is_duplicate:
        return QualificationDecision(False, "Excluded: duplicate coverage linked to primary story")
    if quality_score < min_q:
        return QualificationDecision(
            False,
            f"Excluded: quality score {quality_score:.1f} below threshold {min_q:.1f}",
        )
    if importance_score < min_imp:
        return QualificationDecision(
            False,
            f"Excluded: importance score {importance_score:.1f} below threshold {min_imp:.1f}",
        )
    return QualificationDecision(True, "Qualified for global newsletter pool")
