"""Interface protocols and structural validators for pipeline modules."""

from typing import Any, Optional, Protocol

from pipeline.common.schemas import (
    AnomalyEvent,
    DetectionResult,
    PipelineRunSummary,
    PreprocessedTelemetryBundle,
    RawDatasetBundle,
    RcaResult,
)


class DatasetLoader(Protocol):
    """Member 1 interface: load raw telemetry tables and dataset metadata."""

    def __call__(self, dataset_id: str) -> RawDatasetBundle: ...


class TelemetryPreprocessor(Protocol):
    """Member 2 interface: clean, align, and extract per-window features."""

    def __call__(
        self, raw_data: RawDatasetBundle, config: dict[str, Any]
    ) -> PreprocessedTelemetryBundle: ...


class AnomalyDetector(Protocol):
    """Member 3 interface: detect anomalous intervals and attach scores."""

    def __call__(
        self, feature_df: Any, config: dict[str, Any]
    ) -> DetectionResult: ...


class RootCauseAnalyzer(Protocol):
    """Member 4 interface: rank probable causes with evidence and uncertainty."""

    def __call__(
        self,
        anomalies: list[AnomalyEvent],
        telemetry: Any,
        topology: Optional[Any] = None,
        config: Optional[dict[str, Any]] = None,
    ) -> RcaResult: ...


class AnalysisOrchestrator(Protocol):
    """Member 5 interface: execute the end-to-end pipeline and persist results."""

    def __call__(
        self, dataset_id: str, config: dict[str, Any]
    ) -> PipelineRunSummary: ...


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
        ("detector_name", "anomalies", "scored_df", "summary"),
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
                "feature_summary",
            ),
            "AnomalyEvent",
        )


def validate_rca_result(result: dict[str, Any]) -> None:
    """Validate structural contract for Member 4 output."""
    _require_keys(result, ("hypotheses", "summary"), "RcaResult")
    for hyp in result["hypotheses"]:
        _require_keys(
            hyp,
            ("anomaly_id", "ranked_candidates", "diagnosis_note", "topology_available"),
            "RcaHypothesis",
        )
        for cand in hyp["ranked_candidates"]:
            _require_keys(
                cand,
                (
                    "service_id",
                    "rank",
                    "score",
                    "evidence",
                    "uncertainty",
                    "score_breakdown",
                ),
                "RcaCandidate",
            )
            if cand["rank"] < 1:
                raise ValueError("RcaCandidate['rank'] must be >= 1.")
