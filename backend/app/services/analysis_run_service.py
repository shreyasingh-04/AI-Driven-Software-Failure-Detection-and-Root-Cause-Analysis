"""Service layer for querying analysis runs and persisted results."""

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AnalysisRun,
    Anomaly,
    DataQualityReportRecord,
    RcaCandidate,
    WindowScore,
)
from app.schemas.analysis_run import (
    AnalysisRunRead,
    AnalysisRunSummaryPayload,
    AnomalyRead,
    DataQualityRead,
    RcaCandidateRead,
    RcaHypothesisRead,
    RcaResponse,
    TimelinePointRead,
    TimelineResponse,
)


def _safe_json_load(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def to_run_schema(record: AnalysisRun) -> AnalysisRunRead:
    """Convert an AnalysisRun ORM model into its API response schema."""
    config = _safe_json_load(record.configuration_json, {})
    summary_raw = _safe_json_load(record.summary_json, None)
    summary = (
        AnalysisRunSummaryPayload(**summary_raw)
        if isinstance(summary_raw, dict)
        else None
    )

    return AnalysisRunRead(
        id=record.id,
        dataset_id=record.dataset_id,
        case_id=record.case_id,
        status=record.status,
        detector_name=record.detector_name,
        configuration=config if isinstance(config, dict) else {},
        summary=summary,
        started_at=record.started_at,
        completed_at=record.completed_at,
        error_message=record.error_message,
    )


def list_analysis_runs(
    db: Session, dataset_id: str | None = None
) -> list[AnalysisRunRead]:
    """Return stored analysis runs ordered newest-first."""
    stmt = select(AnalysisRun).order_by(AnalysisRun.started_at.desc())
    if dataset_id:
        stmt = stmt.where(AnalysisRun.dataset_id == dataset_id)
    records = db.scalars(stmt).all()
    return [to_run_schema(record) for record in records]


def get_analysis_run(db: Session, run_id: str) -> AnalysisRunRead | None:
    """Return a single analysis run by ID, or None if not found."""
    record = db.get(AnalysisRun, run_id)
    if record is None:
        return None
    return to_run_schema(record)


def get_run_anomalies(
    db: Session, run_id: str, service_id: str | None = None
) -> list[AnomalyRead] | None:
    """Return persisted anomalies for a run, or None if run does not exist."""
    if db.get(AnalysisRun, run_id) is None:
        return None

    stmt = (
        select(Anomaly)
        .where(Anomaly.run_id == run_id)
        .order_by(Anomaly.start_time.asc(), Anomaly.anomaly_score.desc())
    )
    if service_id:
        stmt = stmt.where(Anomaly.service_id == service_id)

    rows = db.scalars(stmt).all()
    return [
        AnomalyRead(
            anomaly_id=row.anomaly_uid,
            service_id=row.service_id,
            start_time=row.start_time,
            end_time=row.end_time,
            anomaly_score=row.anomaly_score,
            detector_name=row.detector_name,
            feature_context=_safe_json_load(row.feature_summary_json, {}),
            missing_features=_safe_json_load(row.missing_features_json, []),
        )
        for row in rows
    ]


def get_run_rca(db: Session, run_id: str) -> RcaResponse | None:
    """Return ranked RCA hypotheses grouped by anomaly for a run."""
    if db.get(AnalysisRun, run_id) is None:
        return None

    anom_rows = db.scalars(
        select(Anomaly)
        .where(Anomaly.run_id == run_id)
        .order_by(Anomaly.start_time.asc(), Anomaly.id.asc())
    ).all()
    anom_meta = {row.anomaly_uid: row for row in anom_rows}

    cand_rows = db.scalars(
        select(RcaCandidate)
        .where(RcaCandidate.run_id == run_id)
        .order_by(RcaCandidate.anomaly_record_id.asc(), RcaCandidate.rank.asc())
    ).all()

    grouped: dict[str, list[RcaCandidate]] = {}
    for cand in cand_rows:
        grouped.setdefault(cand.anomaly_uid, []).append(cand)

    hypotheses: list[RcaHypothesisRead] = []
    for anom in anom_rows:
        cands = grouped.get(anom.anomaly_uid, [])
        first = cands[0] if cands else None
        hypotheses.append(
            RcaHypothesisRead(
                anomaly_id=anom.anomaly_uid,
                anomaly_service_id=anom.service_id,
                start_time=anom.start_time,
                end_time=anom.end_time,
                ranked_candidates=[
                    RcaCandidateRead(
                        service_id=c.service_id,
                        rank=c.rank,
                        score=c.score,
                        evidence=_safe_json_load(c.evidence_json, []),
                        uncertainty=_safe_json_load(c.uncertainty_json, []),
                        score_breakdown=_safe_json_load(c.score_breakdown_json, {}),
                    )
                    for c in cands
                ],
                diagnosis_note=(
                    first.diagnosis_note
                    if first
                    else "Ranked hypothesis based on available evidence; not proof of causation."
                ),
                topology_available=bool(first.topology_available) if first else False,
            )
        )

    return RcaResponse(run_id=run_id, hypotheses=hypotheses)


def get_run_quality(db: Session, run_id: str) -> DataQualityRead | None:
    """Return persisted data-quality report for a run."""
    if db.get(AnalysisRun, run_id) is None:
        return None

    record = db.scalar(
        select(DataQualityReportRecord).where(DataQualityReportRecord.run_id == run_id)
    )
    if record is None:
        return DataQualityRead(
            run_id=run_id,
            notes=["Data-quality report has not been generated for this run."],
        )

    return DataQualityRead(
        run_id=run_id,
        missingness=_safe_json_load(record.missingness_json, {}),
        parse_errors=record.parse_errors,
        duplicate_count=record.duplicate_count,
        out_of_order_count=record.out_of_order_count,
        unavailable_signals=_safe_json_load(record.unavailable_signals_json, []),
        notes=_safe_json_load(record.notes_json, []),
    )


def get_run_timeline(
    db: Session, run_id: str, service_id: str | None = None
) -> TimelineResponse | None:
    """Return window-by-window anomaly score series for charting."""
    run = db.get(AnalysisRun, run_id)
    if run is None:
        return None

    summary_raw = _safe_json_load(run.summary_json, {})
    inject_time = (
        summary_raw.get("inject_time") if isinstance(summary_raw, dict) else None
    )

    all_services = sorted(
        set(
            db.scalars(
                select(WindowScore.service_id).where(WindowScore.run_id == run_id)
            ).all()
        )
    )

    stmt = (
        select(WindowScore)
        .where(WindowScore.run_id == run_id)
        .order_by(WindowScore.start_time.asc(), WindowScore.service_id.asc())
    )
    if service_id:
        stmt = stmt.where(WindowScore.service_id == service_id)

    rows = db.scalars(stmt).all()
    points = [
        TimelinePointRead(
            service_id=row.service_id,
            start_time=row.start_time,
            end_time=row.end_time,
            anomaly_score=row.anomaly_score,
            is_anomaly=row.is_anomaly,
            split=row.split,
            feature_context=_safe_json_load(row.feature_context_json, {}),
        )
        for row in rows
    ]

    return TimelineResponse(
        run_id=run_id,
        services=all_services,
        inject_time=inject_time,
        points=points,
    )
