from sqlalchemy.orm import Session

from app.models.article import Category

DEFAULT_CATEGORIES = [
    "Technology",
    "Artificial Intelligence",
    "Science",
    "Business",
    "Sports",
    "Politics",
    "Education",
    "Indian News",
    "World News",
]


def ensure_default_categories(db: Session) -> dict[str, Category]:
    existing = {
        cat.category_name: cat
        for cat in db.query(Category).all()
    }
    created = False
    for name in DEFAULT_CATEGORIES:
        if name not in existing:
            cat = Category(category_name=name)
            db.add(cat)
            existing[name] = cat
            created = True
    if created:
        db.commit()
        for cat in existing.values():
            db.refresh(cat)
    return existing
