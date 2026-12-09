"""Service logic for system health checks."""

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.database import check_db_connection
from app.schemas.health import HealthResponse


def get_health_status(db: Session, settings: Settings) -> HealthResponse:
    """Evaluate application and SQLite database connectivity."""
    db_ok = check_db_connection(db)
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database="connected" if db_ok else "unreachable",
    )
