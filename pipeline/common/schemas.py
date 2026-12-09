"""Canonical telemetry and pipeline bundle schemas shared across modules."""

from typing import Any, Literal, Optional, TypedDict

from pipeline.common.contracts import (
    AnomalyRCAResult,
    AnomalyRecord,
    DetectionEvaluation,
    DetectionResult,
    DetectionSummary,
    RCACandidate,
    WindowScoreRecord,
)

SignalType = Literal["metric", "log", "trace"]

CANONICAL_TELEMETRY_COLUMNS: tuple[str, ...] = (
    "timestamp",
    "service_id",
    "signal_type",
    "metric_name",
    "metric_value",
    "log_message",
    "trace_id",
    "severity",
    "label",
    "source_file",
)


class DatasetMetadata(TypedDict, total=False):
    """Descriptive metadata returned alongside loaded raw telemetry."""

    dataset_id: str
    case_id: Optional[str]
    source_path: str
    available_signals: list[str]
    unavailable_signals: list[str]
    inject_time: Optional[str]
    ground_truth_service: Optional[str]
    fault_type: Optional[str]
    notes: list[str]


class RawDatasetBundle(TypedDict):
    """Return contract for Member 1: load_dataset(dataset_id)."""

    dataset_id: str
    tables: dict[str, Any]
    metadata: DatasetMetadata


class DataQualityReport(TypedDict):
    """Data-quality and missingness summary emitted during preprocessing."""

    missingness: dict[str, float]
    parse_errors: int
    duplicate_count: int
    out_of_order_count: int
    unavailable_signals: list[str]
    notes: list[str]


class PreprocessedTelemetryBundle(TypedDict):
    """Return contract for Member 2: preprocess_telemetry(raw_data, config)."""

    aligned_df: Any
    feature_df: Any
    quality_report: DataQualityReport
    metadata: dict[str, Any]


class RcaResult(TypedDict):
    """Return contract for Member 4: rank_root_causes(...)."""

    hypotheses: list[AnomalyRCAResult]
    summary: dict[str, Any]


class PipelineRunSummary(TypedDict):
    """Return contract for Member 5: run_analysis(dataset_id, config)."""

    run_id: str
    dataset_id: str
    status: str
    detector_name: str
    records_processed: int
    anomaly_count: int
    services_affected: int
    error_message: Optional[str]


__all__ = [
    "AnomalyRCAResult",
    "AnomalyRecord",
    "CANONICAL_TELEMETRY_COLUMNS",
    "DataQualityReport",
    "DatasetMetadata",
    "DetectionEvaluation",
    "DetectionResult",
    "DetectionSummary",
    "PipelineRunSummary",
    "PreprocessedTelemetryBundle",
    "RCACandidate",
    "RawDatasetBundle",
    "RcaResult",
    "SignalType",
    "WindowScoreRecord",
]
