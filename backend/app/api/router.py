"""Top-level API router aggregating backend route modules."""

from fastapi import APIRouter

from app.api.routes.analysis_runs import router as analysis_runs_router
from app.api.routes.datasets import router as datasets_router
from app.api.routes.health import router as health_router

api_router = APIRouter(prefix="/api")
api_router.include_router(health_router)
api_router.include_router(datasets_router)
api_router.include_router(analysis_runs_router)
