"""Canonical schemas and typed data structures shared across pipeline modules."""

from typing import Any, Literal, Optional, TypedDict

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
    tables: dict[str, Any]  # e.g. {"metrics": DataFrame, "logs": DataFrame, "traces": DataFrame}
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

    aligned_df: Any  # pandas.DataFrame aligned by timestamp and service_id
    feature_df: Any  # pandas.DataFrame of per-service/per-window features
    quality_report: DataQualityReport
    metadata: dict[str, Any]


class AnomalyEvent(TypedDict):
    """Single detected anomalous interval or observation."""

    anomaly_id: str
    service_id: str
    start_time: str
    end_time: str
    anomaly_score: float
    is_anomaly: bool
    detector_name: str
    feature_summary: dict[str, Any]


class DetectionResult(TypedDict):
    """Return contract for Member 3: detect_anomalies(feature_df, config)."""

    detector_name: str
    anomalies: list[AnomalyEvent]
    scored_df: Any  # pandas.DataFrame with anomaly scores and labels attached
    summary: dict[str, Any]
    evaluation: Optional[dict[str, float]]


class RcaCandidate(TypedDict):
    """Single ranked root-cause hypothesis for an anomaly interval."""

    service_id: str
    rank: int
    score: float
    evidence: list[str]
    uncertainty: list[str]
    score_breakdown: dict[str, float]


class RcaHypothesis(TypedDict):
    """Ranked root-cause output for one detected anomaly."""

    anomaly_id: str
    ranked_candidates: list[RcaCandidate]
    diagnosis_note: str
    topology_available: bool


class RcaResult(TypedDict):
    """Return contract for Member 4: rank_root_causes(...)."""

    hypotheses: list[RcaHypothesis]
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
