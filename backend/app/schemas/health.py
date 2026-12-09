"""Pydantic schema for backend health checks."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response payload for GET /api/health."""

    status: str
    app_name: str
    version: str
    environment: str
    database: str
