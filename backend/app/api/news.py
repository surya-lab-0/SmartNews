from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, load_only

from app.database.seed import DEFAULT_CATEGORIES, ensure_default_categories
from app.database.session import get_db
from app.models.article import Article, ArticleCategory, Category
from app.schemas.news import ArticleResponse, CategoryCountResponse, NewsListResponse

router = APIRouter(prefix="/news", tags=["News"])

PUBLIC_NEWS_CACHE_CONTROL = "public, s-maxage=60, stale-while-revalidate=300"


def _article_summary_options():
    return (
        load_only(
            Article.id,
            Article.title,
            Article.url,
            Article.canonical_url,
            Article.source,
            Article.author,
            Article.summary,
            Article.published_at,
            Article.fetched_at,
            Article.extraction_status,
            Article.extraction_method,
            Article.quality_score,
            Article.importance_score,
            Article.importance_level,
        ),
        joinedload(Article.categories).joinedload(ArticleCategory.category),
    )


def _serialize_article(article: Article) -> ArticleResponse:
    category_names = sorted(
        {
            link.category.category_name
            for link in article.categories
            if link.category is not None
        }
    )
    return ArticleResponse(
        id=article.id,
        title=article.title,
        url=article.url,
        canonical_url=article.canonical_url,
        source=article.source,
        author=article.author,
        summary=article.summary,
        published_at=article.published_at,
        fetched_at=article.fetched_at,
        extraction_status=article.extraction_status,
        extraction_method=article.extraction_method,
        quality_score=article.quality_score,
        importance_score=article.importance_score,
        importance_level=article.importance_level,
        categories=category_names,
    )


def _apply_period_filter(query, period: Literal["day", "week", "month"] | None):
    if not period:
        return query
    now = datetime.now(timezone.utc)
    hours = 24 if period == "day" else 24 * 7 if period == "week" else 24 * 30
    cutoff = now - timedelta(hours=hours)
    return query.filter(func.coalesce(Article.published_at, Article.fetched_at) >= cutoff)


@router.get("", response_model=NewsListResponse)
def list_news(
    response: Response,
    category: str | None = Query(default=None, max_length=80),
    search: str | None = Query(default=None, max_length=160),
    period: Literal["day", "week", "month"] | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=12, ge=1, le=50),
    db: Session = Depends(get_db),
):
    query = db.query(Article).options(*_article_summary_options())

    query = _apply_period_filter(query, period)

    if category:
        query = (
            query.join(ArticleCategory, ArticleCategory.article_id == Article.id)
            .join(Category, Category.id == ArticleCategory.category_id)
            .filter(Category.category_name == category.strip())
        )

    if search and search.strip():
        query = query.filter(Article.title.ilike(f"%{search.strip()}%"))

    if date_from:
        start_dt = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        query = query.filter(
            func.coalesce(Article.published_at, Article.fetched_at) >= start_dt
        )

    if date_to:
        end_dt = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        query = query.filter(
            func.coalesce(Article.published_at, Article.fetched_at) <= end_dt
        )

    items = (
        query.order_by(
            Article.published_at.desc().nullslast(),
            Article.fetched_at.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    if page == 1 and len(items) < page_size:
        total = len(items)
    else:
        total = query.distinct().count() if category else query.count()

    response.headers["Cache-Control"] = PUBLIC_NEWS_CACHE_CONTROL
    return NewsListResponse(
        items=[_serialize_article(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/latest", response_model=list[ArticleResponse])
def get_latest_news(
    response: Response,
    category: str | None = Query(default=None, max_length=80),
    period: Literal["day", "week", "month"] | None = Query(default=None),
    limit: int = Query(default=9, ge=1, le=30),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Article)
        .options(*_article_summary_options())
        .filter(Article.is_duplicate.is_(False))
    )
    query = _apply_period_filter(query, period)
    if category:
        query = (
            query.join(ArticleCategory, ArticleCategory.article_id == Article.id)
            .join(Category, Category.id == ArticleCategory.category_id)
            .filter(Category.category_name == category.strip())
        )

    articles = (
        query.order_by(
            Article.published_at.desc().nullslast(),
            Article.fetched_at.desc(),
        )
        .limit(limit)
        .all()
    )
    response.headers["Cache-Control"] = PUBLIC_NEWS_CACHE_CONTROL
    return [_serialize_article(item) for item in articles]


def _fetch_category_counts(db: Session):
    return (
        db.query(
            Category.id,
            Category.category_name,
            func.count(ArticleCategory.article_id).label("article_count"),
        )
        .outerjoin(ArticleCategory, ArticleCategory.category_id == Category.id)
        .group_by(Category.id, Category.category_name)
        .order_by(Category.id.asc())
        .all()
    )


@router.get("/categories", response_model=list[CategoryCountResponse])
def get_news_categories(response: Response, db: Session = Depends(get_db)):
    rows = _fetch_category_counts(db)
    if len(rows) < len(DEFAULT_CATEGORIES):
        ensure_default_categories(db)
        rows = _fetch_category_counts(db)

    response.headers["Cache-Control"] = PUBLIC_NEWS_CACHE_CONTROL
    return [
        CategoryCountResponse(
            id=row.id,
            category_name=row.category_name,
            article_count=row.article_count,
        )
        for row in rows
    ]


@router.get("/{article_id}", response_model=ArticleResponse)
def get_article_detail(article_id: int, response: Response, db: Session = Depends(get_db)):
    article = (
        db.query(Article)
        .options(*_article_summary_options())
        .filter(Article.id == article_id)
        .first()
    )
    if not article:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found.",
        )
    response.headers["Cache-Control"] = PUBLIC_NEWS_CACHE_CONTROL
    return _serialize_article(article)
