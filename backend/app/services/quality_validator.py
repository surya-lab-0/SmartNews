from dataclasses import dataclass, field
from datetime import datetime
import json


@dataclass
class QualityAssessment:
    score: float
    status: str  # HIGH_QUALITY | ACCEPTABLE | PARTIAL | FAILED
    missing_fields: list[str] = field(default_factory=list)
    is_usable: bool = True

    def missing_fields_json(self) -> str:
        return json.dumps(self.missing_fields)


def evaluate_article_quality(
    *,
    title: str | None,
    url: str | None,
    content: str | None,
    summary: str | None,
    published_at: datetime | None,
    publisher: str | None,
    author: str | None,
    categories: list[str] | None,
) -> QualityAssessment:
    """Evaluate extracted article completeness on a transparent 0-100 scale.

    Weighting:
    - Valid title: 15 points
    - Valid URL: 10 points
    - Meaningful article content: 30 points (20 points for shorter excerpt >= 80 chars)
    - Valid publication date: 10 points
    - Publisher information: 10 points
    - Author information: 5 points
    - Meaningful description/summary: 10 points
    - Valid category assignment: 10 points
    Total: 100 points.
    """
    score = 0.0
    missing: list[str] = []

    clean_title = (title or "").strip()
    has_valid_title = len(clean_title) >= 5
    if has_valid_title:
        score += 15.0
    else:
        missing.append("title")

    clean_url = (url or "").strip()
    has_valid_url = clean_url.startswith("http://") or clean_url.startswith("https://")
    if has_valid_url:
        score += 10.0
    else:
        missing.append("url")

    clean_content = (content or "").strip()
    if len(clean_content) >= 200 and len(clean_content.split()) >= 25:
        score += 30.0
    elif len(clean_content) >= 80 and len(clean_content.split()) >= 12:
        score += 20.0
    else:
        missing.append("content")

    if published_at is not None:
        score += 10.0
    else:
        missing.append("published_at")

    clean_pub = (publisher or "").strip()
    if clean_pub and clean_pub.lower() != "unknown":
        score += 10.0
    else:
        missing.append("publisher")

    if (author or "").strip():
        score += 5.0
    else:
        missing.append("author")

    clean_summary = (summary or "").strip()
    if len(clean_summary) >= 20:
        score += 10.0
    else:
        missing.append("description")

    if categories and len(categories) >= 1:
        score += 10.0
    else:
        missing.append("categories")

    rounded = round(min(100.0, score), 2)
    is_usable = has_valid_title and has_valid_url and (
        bool(clean_summary) or bool(clean_content) or bool(clean_pub and clean_pub.lower() != "unknown")
    )

    if not is_usable:
        status = "FAILED"
    elif rounded >= 80.0:
        status = "HIGH_QUALITY"
    elif rounded >= 60.0:
        status = "ACCEPTABLE"
    else:
        status = "PARTIAL"

    return QualityAssessment(
        score=rounded,
        status=status,
        missing_fields=missing,
        is_usable=is_usable,
    )
