from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
import math
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy.orm import Session

from app.models.article import Article

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "has", "he", "in", "is", "it", "its", "of", "on", "that", "the",
    "to", "was", "were", "will", "with", "over", "after", "says",
}

TRACKING_PARAM_PREFIXES = ("utm_", "mc_", "ga_")
TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "ocid",
    "cmpid",
    "ref",
    "source",
    "guccounter",
    "guce_referrer",
    "guce_referrer_sig",
    "ved",
    "usg",
}


def normalize_url(url: str) -> str:
    """Normalize URL by canonicalizing scheme/host, stripping fragments and tracking params."""
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]

    path = re.sub(r"/+", "/", parsed.path or "/")
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    clean_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not (
            k.lower() in TRACKING_PARAMS
            or any(k.lower().startswith(prefix) for prefix in TRACKING_PARAM_PREFIXES)
        )
    ]
    clean_params.sort(key=lambda item: item[0])
    query = urlencode(clean_params)

    return urlunparse((scheme, netloc, path, "", query, ""))


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", title.lower()).strip()


def _significant_tokens(text: str) -> list[str]:
    norm = normalize_title(text)
    return [tok for tok in norm.split() if len(tok) > 1 and tok not in STOPWORDS]


def compute_cosine_similarity(text_a: str, text_b: str) -> float:
    tokens_a = _significant_tokens(text_a)
    tokens_b = _significant_tokens(text_b)
    if not tokens_a or not tokens_b:
        return 0.0
    counts_a = Counter(tokens_a)
    counts_b = Counter(tokens_b)
    common = set(counts_a.keys()) & set(counts_b.keys())
    if not common:
        return 0.0
    dot = sum(counts_a[t] * counts_b[t] for t in common)
    norm_a = math.sqrt(sum(v * v for v in counts_a.values()))
    norm_b = math.sqrt(sum(v * v for v in counts_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def compute_title_similarity(title_a: str, title_b: str) -> float:
    norm_a = re.sub(r"\s+", " ", normalize_title(title_a))
    norm_b = re.sub(r"\s+", " ", normalize_title(title_b))
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0
    seq_ratio = SequenceMatcher(None, norm_a, norm_b).ratio()
    cos_ratio = compute_cosine_similarity(title_a, title_b)
    return max(seq_ratio, 0.55 * seq_ratio + 0.45 * cos_ratio, cos_ratio if len(_significant_tokens(title_a)) >= 4 else 0.0)


def compute_content_similarity(content_a: str | None, content_b: str | None) -> float:
    if not content_a or not content_b:
        return 0.0
    if len(content_a.strip()) < 60 or len(content_b.strip()) < 60:
        return 0.0
    return compute_cosine_similarity(content_a[:1500], content_b[:1500])


def are_titles_similar(title_a: str, title_b: str, threshold: float = 0.78) -> bool:
    return compute_title_similarity(title_a, title_b) >= threshold


@dataclass
class DuplicateMatch:
    matched_article: Article
    level: str  # "exact_url" | "title_similarity" | "content_similarity"
    similarity: float
    same_publisher: bool


def _utc_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def find_duplicate_match(
    db: Session,
    canonical_url: str,
    title: str,
    *,
    publisher: str | None = None,
    content: str | None = None,
    summary: str | None = None,
    published_at=None,
    title_threshold: float = 0.72,
    content_threshold: float = 0.65,
    preloaded_by_url: dict[str, Article] | None = None,
    preloaded_candidates: list[Article] | None = None,
) -> DuplicateMatch | None:
    """Three-level deduplication: 1) canonical URL, 2) title similarity, 3) content similarity."""
    # Level 1: Exact canonical URL
    if preloaded_by_url is not None:
        existing = preloaded_by_url.get(canonical_url)
    else:
        existing = (
            db.query(Article)
            .filter(Article.canonical_url == canonical_url)
            .first()
        )
    if existing:
        return DuplicateMatch(
            matched_article=existing,
            level="exact_url",
            similarity=1.0,
            same_publisher=True,
        )

    # Candidate window for Level 2 & Level 3
    pub_utc = _utc_dt(published_at)
    if preloaded_candidates is not None:
        if pub_utc is not None:
            window_start = pub_utc - timedelta(days=3)
            window_end = pub_utc + timedelta(days=3)
            recent_articles = [
                cand
                for cand in preloaded_candidates
                if cand.published_at is None
                or (window_start <= _utc_dt(cand.published_at) <= window_end)
            ][:250]
        else:
            recent_articles = preloaded_candidates[:250]
    else:
        query = db.query(Article)
        if pub_utc is not None:
            window_start = pub_utc - timedelta(days=3)
            window_end = pub_utc + timedelta(days=3)
            query = query.filter(
                (Article.published_at.is_(None))
                | (
                    (Article.published_at >= window_start)
                    & (Article.published_at <= window_end)
                )
            )

        recent_articles = query.order_by(Article.fetched_at.desc()).limit(250).all()
    clean_pub = (publisher or "").strip().lower()
    body_text = content or summary

    best_match: DuplicateMatch | None = None
    for candidate in recent_articles:
        cand_pub = (candidate.publisher or candidate.source or "").strip().lower()
        same_pub = bool(clean_pub and cand_pub and clean_pub == cand_pub)

        # Level 2: Title similarity
        title_sim = compute_title_similarity(candidate.title, title)
        if title_sim >= title_threshold:
            if best_match is None or title_sim > best_match.similarity:
                best_match = DuplicateMatch(
                    matched_article=candidate,
                    level="title_similarity",
                    similarity=round(title_sim, 3),
                    same_publisher=same_pub,
                )
            continue

        # Level 3: Content similarity
        cand_body = candidate.content or candidate.summary
        content_sim = compute_content_similarity(cand_body, body_text)
        if content_sim >= content_threshold:
            if best_match is None or content_sim > best_match.similarity:
                best_match = DuplicateMatch(
                    matched_article=candidate,
                    level="content_similarity",
                    similarity=round(content_sim, 3),
                    same_publisher=same_pub,
                )

    return best_match


def find_existing_article(
    db: Session,
    canonical_url: str,
    title: str,
    published_at=None,
) -> Article | None:
    match = find_duplicate_match(
        db,
        canonical_url=canonical_url,
        title=title,
        published_at=published_at,
        title_threshold=0.78,
    )
    return match.matched_article if match else None


def merge_article_metadata(
    existing: Article,
    *,
    title: str | None = None,
    summary: str | None = None,
    content: str | None = None,
    author: str | None = None,
    image_url: str | None = None,
    published_at=None,
    updated_at_source=None,
    extraction_status: str | None = None,
    extraction_method: str | None = None,
) -> bool:
    """Safely fill missing fields and detect meaningful story updates without duplicating or degrading records."""
    changed = False

    # Meaningful development detection: require substantial content or headline evolution (never just timestamp bump)
    meaningful_update = False
    if title and existing.title:
        title_sim = compute_title_similarity(existing.title, title)
        if 0.55 <= title_sim < 0.90:
            meaningful_update = True
            if len(title.strip()) >= len(existing.title.strip()):
                existing.title = title[:500]
                changed = True

    if not existing.author and author:
        existing.author = author[:160]
        changed = True
    if not existing.image_url and image_url:
        existing.image_url = image_url[:2048]
        changed = True
    if summary and (not existing.summary or len(summary.strip()) > len(existing.summary.strip())):
        if existing.summary and len(summary.strip()) - len(existing.summary.strip()) >= 80:
            if compute_cosine_similarity(existing.summary, summary) < 0.80:
                meaningful_update = True
        existing.summary = summary
        existing.description = summary
        changed = True
    if content and (not existing.content or len(content.strip()) > len(existing.content.strip())):
        if existing.content and len(content.strip()) - len(existing.content.strip()) >= 150:
            if compute_cosine_similarity(existing.content, content) < 0.80:
                meaningful_update = True
        existing.content = content
        changed = True
    if existing.published_at is None and published_at is not None:
        existing.published_at = published_at
        existing.is_date_known = True
        changed = True
    if updated_at_source is not None:
        new_upd = updated_at_source if updated_at_source.tzinfo else updated_at_source.replace(tzinfo=timezone.utc)
        old_upd = (
            existing.updated_at_source.replace(tzinfo=timezone.utc)
            if existing.updated_at_source and existing.updated_at_source.tzinfo is None
            else existing.updated_at_source
        )
        if old_upd is None or new_upd > old_upd:
            existing.updated_at_source = new_upd
            changed = True
    if existing.extraction_status != "enriched" and extraction_status == "enriched":
        existing.extraction_status = "enriched"
        existing.is_permanently_blocked = False
        existing.next_retry_at = None
        if extraction_method:
            existing.extraction_method = extraction_method
        changed = True

    if meaningful_update:
        existing.story_update_count = (existing.story_update_count or 0) + 1
        changed = True

    return changed
