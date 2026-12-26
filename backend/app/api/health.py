"""Health-check endpoint for Twiggy Genie API."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import settings
from app.db.session import SessionLocal, check_database_connection
from app.models.food import Restaurant

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    database: str
    dataset_loaded: bool


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Return service, database, and dataset readiness status."""
    db_ok = check_database_connection()
    dataset_loaded = False
    if db_ok:
        db = SessionLocal()
        try:
            dataset_loaded = db.query(Restaurant.id).first() is not None
        except Exception:
            dataset_loaded = False
        finally:
            db.close()

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        database="connected" if db_ok else "unreachable",
        dataset_loaded=dataset_loaded,
    )
