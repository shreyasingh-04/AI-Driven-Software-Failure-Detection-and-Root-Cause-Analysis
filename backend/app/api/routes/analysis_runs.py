"""Analysis run execution and result retrieval API routes."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.database import get_db
from app.schemas.analysis_run import (
    AnalysisRunCreate,
    AnalysisRunListResponse,
    AnalysisRunRead,
    AnomalyListResponse,
    DataQualityRead,
    RcaResponse,
    TimelineResponse,
)
from app.services.analysis_run_service import (
    get_analysis_run,
    get_run_anomalies,
    get_run_quality,
    get_run_rca,
    get_run_timeline,
    list_analysis_runs,
)
from app.services.pipeline_service import (
    DatasetMissingError,
    PipelineValidationError,
    execute_analysis_run,
)

router = APIRouter(prefix="/analysis-runs", tags=["analysis-runs"])


@router.get("", response_model=AnalysisRunListResponse)
def get_analysis_runs(
    dataset_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> AnalysisRunListResponse:
    """List analysis runs, optionally filtered by dataset ID."""
    return AnalysisRunListResponse(runs=list_analysis_runs(db, dataset_id=dataset_id))


@router.post("", response_model=AnalysisRunRead, status_code=status.HTTP_201_CREATED)
def create_and_run_analysis(
    payload: AnalysisRunCreate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalysisRunRead:
    """Trigger the end-to-end analysis pipeline and persist results."""
    try:
        return execute_analysis_run(db, payload, settings)
    except DatasetMissingError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except PipelineValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get("/{run_id}", response_model=AnalysisRunRead)
def get_analysis_run_by_id(
    run_id: str, db: Session = Depends(get_db)
) -> AnalysisRunRead:
    """Retrieve a single analysis run record and summary by ID."""
    run = get_analysis_run(db, run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis run '{run_id}' not found.",
        )
    return run


@router.get("/{run_id}/anomalies", response_model=AnomalyListResponse)
def get_analysis_run_anomalies(
    run_id: str,
    service_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> AnomalyListResponse:
    """Retrieve detected anomalies for an analysis run."""
    anomalies = get_run_anomalies(db, run_id, service_id=service_id)
    if anomalies is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis run '{run_id}' not found.",
        )
    return AnomalyListResponse(run_id=run_id, anomalies=anomalies)


@router.get("/{run_id}/rca", response_model=RcaResponse)
def get_analysis_run_rca(
    run_id: str, db: Session = Depends(get_db)
) -> RcaResponse:
    """Retrieve ranked RCA candidates, evidence, and uncertainty for a run."""
    rca = get_run_rca(db, run_id)
    if rca is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis run '{run_id}' not found.",
        )
    return rca


@router.get("/{run_id}/quality", response_model=DataQualityRead)
def get_analysis_run_quality(
    run_id: str, db: Session = Depends(get_db)
) -> DataQualityRead:
    """Retrieve the data-quality report for an analysis run."""
    quality = get_run_quality(db, run_id)
    if quality is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis run '{run_id}' not found.",
        )
    return quality


@router.get("/{run_id}/timeline", response_model=TimelineResponse)
def get_analysis_run_timeline(
    run_id: str,
    service_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> TimelineResponse:
    """Retrieve window-level anomaly score series for timeline visualizations."""
    timeline = get_run_timeline(db, run_id, service_id=service_id)
    if timeline is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis run '{run_id}' not found.",
        )
    return timeline
