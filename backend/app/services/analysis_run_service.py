"""Service layer for analysis run persistence (no ML execution yet)."""

import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AnalysisRun, Dataset
from app.schemas.analysis_run import AnalysisRunCreate, AnalysisRunRead


def _to_schema(record: AnalysisRun) -> AnalysisRunRead:
    """Convert an AnalysisRun ORM model to its API schema."""
    try:
        config = json.loads(record.configuration_json or "{}")
    except json.JSONDecodeError:
        config = {}

    return AnalysisRunRead(
        id=record.id,
        dataset_id=record.dataset_id,
        status=record.status,
        detector_name=record.detector_name,
        configuration=config,
        started_at=record.started_at,
        completed_at=record.completed_at,
        error_message=record.error_message,
    )


def list_analysis_runs(
    db: Session, dataset_id: str | None = None
) -> list[AnalysisRunRead]:
    """Return stored analysis runs, optionally filtered by dataset_id."""
    stmt = select(AnalysisRun).order_by(AnalysisRun.started_at.desc())
    if dataset_id:
        stmt = stmt.where(AnalysisRun.dataset_id == dataset_id)
    records = db.scalars(stmt).all()
    return [_to_schema(record) for record in records]


def get_analysis_run(db: Session, run_id: str) -> AnalysisRunRead | None:
    """Return a single analysis run by ID, or None if not found."""
    record = db.get(AnalysisRun, run_id)
    if record is None:
        return None
    return _to_schema(record)


def create_analysis_run_record(
    db: Session, payload: AnalysisRunCreate
) -> AnalysisRunRead:
    """Validate dataset existence and persist a pending analysis run record."""
    dataset = db.get(Dataset, payload.dataset_id)
    if dataset is None:
        raise LookupError(f"Dataset '{payload.dataset_id}' is not registered.")

    run_id = f"run-{uuid.uuid4().hex[:12]}"
    record = AnalysisRun(
        id=run_id,
        dataset_id=payload.dataset_id,
        status="pending",
        detector_name=payload.detector_name,
        configuration_json=json.dumps(payload.configuration),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _to_schema(record)
