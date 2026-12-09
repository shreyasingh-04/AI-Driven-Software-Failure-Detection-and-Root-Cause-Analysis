"""Shared contracts and canonical schema definitions across pipeline modules."""

from pipeline.common.contracts import (
    AnomalyRCAResult,
    AnomalyRecord,
    DetectionEvaluation,
    DetectionResult,
    DetectionSummary,
    FEATURE_TABLE_META_COLUMNS,
    MISSING_INDICATOR_PREFIX,
    OPTIONAL_LABEL_COLUMNS,
    RCACandidate,
    SUPPORTED_DETECTORS,
    WindowScoreRecord,
)

__all__ = [
    "AnomalyRCAResult",
    "AnomalyRecord",
    "DetectionEvaluation",
    "DetectionResult",
    "DetectionSummary",
    "FEATURE_TABLE_META_COLUMNS",
    "MISSING_INDICATOR_PREFIX",
    "OPTIONAL_LABEL_COLUMNS",
    "RCACandidate",
    "SUPPORTED_DETECTORS",
    "WindowScoreRecord",
]
