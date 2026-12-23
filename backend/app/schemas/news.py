from datetime import datetime
from pydantic import BaseModel


class ArticleResponse(BaseModel):
    id: int
    title: str
    url: str
    canonical_url: str
    source: str
    author: str | None = None
    summary: str | None = None
    published_at: datetime | None = None
    fetched_at: datetime
    extraction_status: str
    extraction_method: str = "rss_fallback"
    quality_score: float = 0.0
    importance_score: float = 0.0
    importance_level: str = "LOW"
    categories: list[str]


class NewsListResponse(BaseModel):
    items: list[ArticleResponse]
    total: int
    page: int
    page_size: int


class CategoryCountResponse(BaseModel):
    id: int
    category_name: str
    article_count: int
