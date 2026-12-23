from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import check_database_health, get_db

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    settings = get_settings()
    dialect = db.bind.dialect.name if db.bind else "unknown"
    try:
        check_database_health(db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database health check failed ({type(exc).__name__}, dialect={dialect}).",
        ) from exc

    return {
        "status": "ok",
        "database": "connected",
        "dialect": dialect,
        "environment": settings.app_env,
    }
