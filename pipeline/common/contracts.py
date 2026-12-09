"""Shared module interface contracts and canonical field constants.

These contracts align Member 1 (ingestion), Member 2 (preprocessing/features),
Member 3 (anomaly detection), Member 4 (RCA), and Member 5 (backend/dashboard).
"""

from __future__ import annotations

from typing import Any, Literal, TypedDict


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
