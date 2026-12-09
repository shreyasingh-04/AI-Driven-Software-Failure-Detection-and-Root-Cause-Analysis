"""Shared module interface contracts and canonical field constants.

These contracts align Member 1 (ingestion), Member 2 (preprocessing/features),
Member 3 (anomaly detection), Member 4 (RCA), and Member 5 (backend/dashboard).
"""

from __future__ import annotations

from typing import Any, Literal, Optional, Protocol, TypedDict


# Canonical metadata columns expected in Member 2's per-service/per-window feature table.
FEATURE_TABLE_META_COLUMNS: tuple[str, ...] = (
    "service_id",
    "window_start",
    "window_end",
)

# Optional ground-truth columns (present only when dataset supplies validated labels).
OPTIONAL_LABEL_COLUMNS: tuple[str, ...] = (
    "label",
    "is_anomaly",
    "fault_onset_time",
    "root_cause_service",
)

# Prefix convention for missing-signal indicator columns emitted by preprocessing.
MISSING_INDICATOR_PREFIX = "missing_"

SUPPORTED_DETECTORS: tuple[str, ...] = (
    "baseline_zscore",
    "isolation_forest",
)


class AnomalyRecord(TypedDict):
    """Single detected anomalous observation or time window."""

    anomaly_id: str
    service_id: str
    start_time: str
    end_time: str
    anomaly_score: float
    is_anomaly: bool
    detector_name: str
    feature_context: dict[str, float | None]
    missing_features: list[str]


class WindowScoreRecord(TypedDict):
    """Scored observation or time window (both normal and anomalous)."""

    service_id: str
    start_time: str
    end_time: str
    anomaly_score: float
    is_anomaly: bool
    split: Literal["train", "eval", "all"]
    feature_context: dict[str, float | None]


class DetectionSummary(TypedDict):
    """Aggregate summary statistics for an anomaly detection run."""

    total_windows: int
    anomaly_count: int
    services_affected: list[str]
    feature_columns_used: list[str]
    skipped_missing_rows: int


class DetectionEvaluation(TypedDict):
    """Evaluation metrics computed only when valid ground-truth labels exist."""

    label_column: str
    eval_split: str
    support_total: int
    support_positive: int
    support_negative: int
    precision: float
    recall: float
    f1_score: float
    false_positive_rate: float
    detection_delay_seconds: float | None
    notes: list[str]


class DetectionResult(TypedDict):
    """Contract returned by ``detect_anomalies(feature_df, config)``."""

    detector_name: str
    status: Literal["completed", "skipped", "failed"]
    config_used: dict[str, Any]
    summary: DetectionSummary
    anomalies: list[AnomalyRecord]
    window_scores: list[WindowScoreRecord]
    evaluation: DetectionEvaluation | None
    warnings: list[str]


class RCACandidate(TypedDict):
    """Single ranked root-cause hypothesis returned by Member 4's RCA module."""

    service_id: str
    rank: int
    score: float
    evidence: list[str]
    uncertainty: list[str]


class AnomalyRCAResult(TypedDict):
    """RCA output per detected anomaly window."""

    anomaly_id: str
    ranked_candidates: list[RCACandidate]
    diagnosis_note: str


class DatasetLoader(Protocol):
    """Member 1 interface: load raw telemetry tables and dataset metadata."""

    def __call__(self, dataset_id: str) -> dict[str, Any]: ...


class TelemetryPreprocessor(Protocol):
    """Member 2 interface: clean, align, and extract per-window features."""

    def __call__(
        self, raw_data: dict[str, Any], config: dict[str, Any]
    ) -> dict[str, Any]: ...


class AnomalyDetector(Protocol):
    """Member 3 interface: detect anomalous intervals and attach scores."""

    def __call__(
        self, feature_df: Any, config: Optional[dict[str, Any]] = None
    ) -> DetectionResult: ...


class RootCauseAnalyzer(Protocol):
    """Member 4 interface: rank probable causes with evidence and uncertainty."""

    def __call__(
        self,
        anomalies: list[AnomalyRecord],
        telemetry: Any,
        topology: Optional[Any] = None,
        config: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]: ...


class AnalysisOrchestrator(Protocol):
    """Member 5 interface: execute the end-to-end pipeline and persist results."""

    def __call__(
        self, dataset_id: str, config: dict[str, Any]
    ) -> dict[str, Any]: ...


def _require_keys(payload: dict[str, Any], required: tuple[str, ...], name: str) -> None:
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError(f"{name} missing required keys: {', '.join(missing)}")


def validate_raw_bundle(bundle: dict[str, Any]) -> None:
    """Validate structural contract for Member 1 output."""
    _require_keys(bundle, ("dataset_id", "tables", "metadata"), "RawDatasetBundle")
    if not isinstance(bundle["tables"], dict):
        raise ValueError("RawDatasetBundle['tables'] must be a dict.")
    if not isinstance(bundle["metadata"], dict):
        raise ValueError("RawDatasetBundle['metadata'] must be a dict.")


def validate_preprocessed_bundle(bundle: dict[str, Any]) -> None:
    """Validate structural contract for Member 2 output."""
    _require_keys(
        bundle,
        ("aligned_df", "feature_df", "quality_report", "metadata"),
        "PreprocessedTelemetryBundle",
    )
    _require_keys(
        bundle["quality_report"],
        (
            "missingness",
            "parse_errors",
            "duplicate_count",
            "out_of_order_count",
            "unavailable_signals",
            "notes",
        ),
        "DataQualityReport",
    )


def validate_detection_result(result: dict[str, Any]) -> None:
    """Validate structural contract for Member 3 output."""
    _require_keys(
        result,
        (
            "detector_name",
            "status",
            "config_used",
            "summary",
            "anomalies",
            "window_scores",
            "evaluation",
            "warnings",
        ),
        "DetectionResult",
    )
    if not isinstance(result["anomalies"], list):
        raise ValueError("DetectionResult['anomalies'] must be a list.")
    for item in result["anomalies"]:
        _require_keys(
            item,
            (
                "anomaly_id",
                "service_id",
                "start_time",
                "end_time",
                "anomaly_score",
                "is_anomaly",
                "detector_name",
                "feature_context",
                "missing_features",
            ),
            "AnomalyRecord",
        )


def validate_rca_result(result: dict[str, Any]) -> None:
    """Validate structural contract for Member 4 output."""
    _require_keys(result, ("hypotheses", "summary"), "RcaResult")
    for hyp in result["hypotheses"]:
        _require_keys(
            hyp,
            ("anomaly_id", "ranked_candidates", "diagnosis_note"),
            "AnomalyRCAResult",
        )
        for cand in hyp["ranked_candidates"]:
            _require_keys(
                cand,
                ("service_id", "rank", "score", "evidence", "uncertainty"),
                "RCACandidate",
            )
            if cand["rank"] < 1:
                raise ValueError("RCACandidate['rank'] must be >= 1.")
