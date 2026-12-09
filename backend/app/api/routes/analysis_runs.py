"""Analysis run metadata API routes."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.analysis_run import (
    AnalysisRunCreate,
    AnalysisRunListResponse,
    AnalysisRunRead,
)
from app.services.analysis_run_service import (
    create_analysis_run_record,
    get_analysis_run,
    list_analysis_runs,
)

router = APIRouter(prefix="/analysis-runs", tags=["analysis-runs"])


@router.get("", response_model=AnalysisRunListResponse)
def get_analysis_runs(
    dataset_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> AnalysisRunListResponse:
    """List analysis runs, optionally filtered by dataset ID."""
    return AnalysisRunListResponse(runs=list_analysis_runs(db, dataset_id=dataset_id))


@router.get("/{run_id}", response_model=AnalysisRunRead)
def get_analysis_run_by_id(
    run_id: str, db: Session = Depends(get_db)
) -> AnalysisRunRead:
    """Retrieve a single analysis run record by ID."""
    run = get_analysis_run(db, run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis run '{run_id}' not found.",
        )
    return run


@router.post("", response_model=AnalysisRunRead, status_code=status.HTTP_201_CREATED)
def create_analysis_run(
    payload: AnalysisRunCreate, db: Session = Depends(get_db)
) -> AnalysisRunRead:
    """Create a pending analysis run record for a registered dataset."""
    try:
        return create_analysis_run_record(db, payload)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
