"""End-to-end pipeline orchestration and SQLite persistence service."""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT, Settings, ensure_repo_on_sys_path
from app.db.models import (
    AnalysisRun,
    Anomaly,
    DataQualityReportRecord,
    Dataset,
    RcaCandidate,
    WindowScore,
    utc_now,
)
from app.schemas.analysis_run import AnalysisRunCreate, AnalysisRunRead
from app.services.analysis_run_service import to_run_schema

ensure_repo_on_sys_path()

from pipeline.anomaly_detection import detect_anomalies
from pipeline.common.contracts import SUPPORTED_DETECTORS
from pipeline.common.schemas import PipelineRunSummary
from pipeline.ingestion import DatasetNotFoundError, IngestionError, load_dataset
from pipeline.preprocessing import build_service_alias_map, preprocess_telemetry
from pipeline.preprocessing.alignment import normalize_service_name
from pipeline.rca import rank_root_causes

logger = logging.getLogger(__name__)


class DatasetMissingError(Exception):
    """Raised when a requested dataset record or directory is missing."""


class PipelineValidationError(Exception):
    """Raised when input configuration or telemetry data fails validation."""


def _resolve_loader_target(dataset: Dataset, case_id: str | None) -> str:
    """Resolve the filesystem path or dataset ID to pass into load_dataset."""
    src_path = Path(dataset.source_path)
    resolved = src_path if src_path.is_absolute() else (PROJECT_ROOT / src_path)
    if case_id:
        case_sub = resolved / case_id
        if case_sub.is_dir():
            return str(case_sub)
    if resolved.exists():
        return str(resolved)
    return case_id or dataset.id


def extract_trace_topology(
    raw_data: dict[str, Any],
    alias_map: dict[str, str],
) -> list[tuple[str, str]] | None:
    """Derive unique (caller -> callee) service edges from observed trace spans.

    Returns ``None`` if trace telemetry or parent/child span links are unavailable.
    Never fabricates edges.
    """
    trace_frames: list[pd.DataFrame] = []
    if "cases" in raw_data and isinstance(raw_data["cases"], dict):
        for case_obj in raw_data["cases"].values():
            traces = (case_obj.get("telemetry") or {}).get("traces")
            if isinstance(traces, pd.DataFrame) and not traces.empty:
                trace_frames.append(traces)
    elif "telemetry" in raw_data and isinstance(raw_data["telemetry"], dict):
        traces = raw_data["telemetry"].get("traces")
        if isinstance(traces, pd.DataFrame) and not traces.empty:
            trace_frames.append(traces)

    if not trace_frames:
        return None

    edges: set[tuple[str, str]] = set()
    for df in trace_frames:
        required = {"spanID", "parentSpanID", "serviceName"}
        if not required.issubset(df.columns):
            continue

        span_df = df[["spanID", "parentSpanID", "serviceName"]].dropna(
            subset=["spanID", "serviceName"]
        )
        if span_df.empty:
            continue

        span_to_service = dict(
            zip(
                span_df["spanID"].astype(str),
                span_df["serviceName"].astype(str),
            )
        )
        child_df = span_df.dropna(subset=["parentSpanID"])
        if child_df.empty:
            continue

        for parent_id, child_raw_svc in zip(
            child_df["parentSpanID"].astype(str),
            child_df["serviceName"].astype(str),
        ):
            parent_raw_svc = span_to_service.get(parent_id)
            if not parent_raw_svc:
                continue
            src = normalize_service_name(parent_raw_svc, alias_map)
            dst = normalize_service_name(child_raw_svc, alias_map)
            if src and dst and src != dst:
                edges.add((src, dst))

    return sorted(edges) if edges else None


def _count_raw_records(raw_data: dict[str, Any]) -> int:
    """Count total raw telemetry rows loaded across cases."""
    total = 0
    for case_obj in (raw_data.get("cases") or {}).values():
        row_counts = (case_obj.get("metadata") or {}).get("row_counts") or {}
        total += sum(int(v) for v in row_counts.values())
    return total


def _collect_signal_lists(raw_data: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Summarize available and unavailable telemetry signals across loaded cases."""
    avail: set[str] = set()
    missing: set[str] = set()
    for case_obj in (raw_data.get("cases") or {}).values():
        meta = case_obj.get("metadata") or {}
        avail.update(meta.get("available_signals") or [])
        missing.update(meta.get("missing_signals") or [])
    return sorted(avail), sorted(missing - avail)


def _extract_ground_truth_info(
    raw_data: dict[str, Any], selected_case_id: str | None
) -> dict[str, Any]:
    """Extract isolated ground-truth metadata for post-hoc evaluation and UI display."""
    gt_map = raw_data.get("ground_truth") or {}
    if not isinstance(gt_map, dict) or not gt_map:
        return {}
    if selected_case_id and selected_case_id in gt_map:
        return dict(gt_map[selected_case_id] or {})
    first_key = next(iter(gt_map))
    return dict(gt_map[first_key] or {})


def run_analysis(dataset_id: str, config: dict[str, Any]) -> PipelineRunSummary:
    """Execute the pure Python pipeline (Member 1 -> 4) without DB persistence.

    Matches the Section 13 module contract for standalone/CLI invocations.
    """
    cfg = dict(config or {})
    detector_name = str(cfg.get("detector", "baseline_zscore"))
    if detector_name not in SUPPORTED_DETECTORS:
        raise ValueError(
            f"Unsupported detector '{detector_name}'. Supported: {', '.join(SUPPORTED_DETECTORS)}"
        )

    raw_data = load_dataset(dataset_id)
    preprocessed = preprocess_telemetry(raw_data, cfg)
    alias_map = build_service_alias_map(cfg)
    topology_edges = extract_trace_topology(raw_data, alias_map)

    detection_cfg = {
        "detector": detector_name,
        "train_fraction": cfg.get("train_fraction", 0.45),
        "detector_params": cfg.get("detector_params") or {},
    }
    detection = detect_anomalies(preprocessed["feature_df"], detection_cfg)

    gt_info = _extract_ground_truth_info(raw_data, cfg.get("case_id"))
    rca_cfg = dict(cfg.get("rca_config") or {})
    if gt_info.get("root_cause_service"):
        rca_cfg.setdefault("ground_truth_causes", gt_info["root_cause_service"])

    rank_root_causes(
        anomalies=detection,
        telemetry=preprocessed,
        topology=topology_edges,
        config=rca_cfg,
    )

    return PipelineRunSummary(
        run_id=f"run-{uuid.uuid4().hex[:12]}",
        dataset_id=dataset_id,
        status="completed",
        detector_name=detector_name,
        records_processed=_count_raw_records(raw_data),
        anomaly_count=detection["summary"]["anomaly_count"],
        services_affected=len(detection["summary"]["services_affected"]),
        error_message=None,
    )


def _persist_run_outputs(
    db: Session,
    run_id: str,
    detection: dict[str, Any],
    rca_result: dict[str, Any],
    preprocessed: dict[str, Any],
) -> None:
    """Persist anomalies, RCA candidates, data-quality metrics, and window scores."""
    uid_to_db_id: dict[str, int] = {}
    for item in detection["anomalies"]:
        anom_row = Anomaly(
            run_id=run_id,
            anomaly_uid=item["anomaly_id"],
            service_id=item["service_id"],
            start_time=item["start_time"],
            end_time=item["end_time"],
            anomaly_score=float(item["anomaly_score"]),
            detector_name=item["detector_name"],
            feature_summary_json=json.dumps(item.get("feature_context") or {}),
            missing_features_json=json.dumps(item.get("missing_features") or []),
        )
        db.add(anom_row)
        db.flush()
        uid_to_db_id[item["anomaly_id"]] = anom_row.id

    for hyp in rca_result.get("hypotheses") or []:
        anom_uid = hyp["anomaly_id"]
        anom_db_id = uid_to_db_id.get(anom_uid)
        if anom_db_id is None:
            continue
        for cand in hyp.get("ranked_candidates") or []:
            db.add(
                RcaCandidate(
                    run_id=run_id,
                    anomaly_record_id=anom_db_id,
                    anomaly_uid=anom_uid,
                    service_id=cand["service_id"],
                    rank=int(cand["rank"]),
                    score=float(cand["score"]),
                    evidence_json=json.dumps(cand.get("evidence") or []),
                    uncertainty_json=json.dumps(cand.get("uncertainty") or []),
                    score_breakdown_json=json.dumps(
                        cand.get("score_breakdown") or {}
                    ),
                    diagnosis_note=hyp.get("diagnosis_note")
                    or "Ranked hypothesis; not proof of causation.",
                    topology_available=bool(hyp.get("topology_available", False)),
                )
            )

    qr = preprocessed["quality_report"]
    db.add(
        DataQualityReportRecord(
            run_id=run_id,
            missingness_json=json.dumps(qr.get("missingness") or {}),
            parse_errors=int(qr.get("parse_errors", 0)),
            duplicate_count=int(qr.get("duplicate_count", 0)),
            out_of_order_count=int(qr.get("out_of_order_count", 0)),
            unavailable_signals_json=json.dumps(
                qr.get("unavailable_signals") or []
            ),
            notes_json=json.dumps(qr.get("notes") or []),
        )
    )

    for ws in detection.get("window_scores") or []:
        db.add(
            WindowScore(
                run_id=run_id,
                service_id=ws["service_id"],
                start_time=ws["start_time"],
                end_time=ws["end_time"],
                anomaly_score=float(ws["anomaly_score"]),
                is_anomaly=bool(ws["is_anomaly"]),
                split=str(ws.get("split", "all")),
                feature_context_json=json.dumps(ws.get("feature_context") or {}),
            )
        )


def execute_analysis_run(
    db: Session,
    payload: AnalysisRunCreate,
    settings: Settings,
) -> AnalysisRunRead:
    """Create an AnalysisRun record, execute Members 1->4, and persist all outputs."""
    dataset = db.get(Dataset, payload.dataset_id)
    if dataset is None:
        raise DatasetMissingError(
            f"Dataset '{payload.dataset_id}' is not registered."
        )

    if payload.detector_name not in SUPPORTED_DETECTORS:
        raise PipelineValidationError(
            f"Unsupported detector '{payload.detector_name}'. "
            f"Choose one of: {', '.join(SUPPORTED_DETECTORS)}."
        )

    effective_config = dict(payload.configuration or {})
    effective_config["window_seconds"] = int(
        effective_config.get("window_seconds", payload.window_seconds)
    )
    effective_config["detector"] = payload.detector_name
    if payload.case_id:
        effective_config["case_id"] = payload.case_id

    run_id = f"run-{uuid.uuid4().hex[:12]}"
    run_record = AnalysisRun(
        id=run_id,
        dataset_id=dataset.id,
        case_id=payload.case_id or dataset.id,
        status="running",
        detector_name=payload.detector_name,
        configuration_json=json.dumps(effective_config),
    )
    db.add(run_record)
    db.commit()
    db.refresh(run_record)

    try:
        loader_target = _resolve_loader_target(dataset, payload.case_id)
        raw_data = load_dataset(loader_target)

        case_ids = raw_data.get("case_ids") or []
        resolved_case_id = payload.case_id or (case_ids[0] if len(case_ids) == 1 else None)
        preprocess_cfg = dict(effective_config)
        if resolved_case_id:
            preprocess_cfg["case_id"] = resolved_case_id

        preprocessed = preprocess_telemetry(raw_data, preprocess_cfg)
        alias_map = build_service_alias_map(preprocess_cfg)
        topology_edges = extract_trace_topology(raw_data, alias_map)

        detection_cfg = {
            "detector": payload.detector_name,
            "train_fraction": effective_config.get("train_fraction", 0.45),
            "detector_params": effective_config.get("detector_params") or {},
        }
        detection = detect_anomalies(preprocessed["feature_df"], detection_cfg)

        gt_info = _extract_ground_truth_info(raw_data, resolved_case_id)
        rca_cfg = dict(effective_config.get("rca_config") or {})
        if gt_info.get("root_cause_service"):
            rca_cfg.setdefault("ground_truth_causes", gt_info["root_cause_service"])

        rca_result = rank_root_causes(
            anomalies=detection,
            telemetry=preprocessed,
            topology=topology_edges,
            config=rca_cfg,
        )

        _persist_run_outputs(
            db=db,
            run_id=run_id,
            detection=detection,
            rca_result=rca_result,
            preprocessed=preprocessed,
        )

        avail_signals, unavail_signals = _collect_signal_lists(raw_data)
        warnings = list(
            dict.fromkeys(
                [
                    *(detection.get("warnings") or []),
                    *(rca_result.get("warnings") or []),
                ]
            )
        )
        summary_payload = {
            "records_processed": _count_raw_records(raw_data),
            "total_windows": int(detection["summary"]["total_windows"]),
            "anomaly_count": int(detection["summary"]["anomaly_count"]),
            "services_affected": list(detection["summary"]["services_affected"]),
            "service_names": list(preprocessed["metadata"].get("service_ids") or []),
            "available_signals": avail_signals,
            "unavailable_signals": unavail_signals,
            "topology_available": topology_edges is not None,
            "topology_edge_count": len(topology_edges) if topology_edges else 0,
            "inject_time": gt_info.get("inject_time"),
            "ground_truth_service": gt_info.get("root_cause_service"),
            "fault_type": gt_info.get("fault_type"),
            "rca_evaluation": rca_result.get("evaluation"),
            "warnings": warnings,
        }

        run_record.case_id = resolved_case_id or dataset.id
        run_record.status = "completed"
        run_record.completed_at = utc_now()
        run_record.summary_json = json.dumps(summary_payload)
        db.commit()
        db.refresh(run_record)
        return to_run_schema(run_record)

    except DatasetNotFoundError as exc:
        logger.warning("Dataset missing during run %s: %s", run_id, exc)
        run_record.status = "failed"
        run_record.completed_at = utc_now()
        run_record.error_message = str(exc)
        db.commit()
        raise DatasetMissingError(str(exc)) from exc

    except (IngestionError, ValueError, TypeError, FileNotFoundError) as exc:
        logger.warning("Validation/pipeline error during run %s: %s", run_id, exc)
        run_record.status = "failed"
        run_record.completed_at = utc_now()
        run_record.error_message = str(exc)
        db.commit()
        raise PipelineValidationError(str(exc)) from exc

    except Exception as exc:
        logger.exception("Unexpected error during analysis run %s", run_id)
        run_record.status = "failed"
        run_record.completed_at = utc_now()
        run_record.error_message = "Pipeline execution failed due to an internal error."
        db.commit()
        raise RuntimeError("Pipeline execution failed.") from exc
