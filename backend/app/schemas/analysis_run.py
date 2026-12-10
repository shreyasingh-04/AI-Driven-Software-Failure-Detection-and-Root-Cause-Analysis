"""Pydantic schemas for analysis runs, anomalies, RCA results, quality, and timelines."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

RunStatus = Literal["pending", "running", "completed", "failed"]


class AnalysisRunCreate(BaseModel):
    """Request payload to run or record an analysis."""

    dataset_id: str = Field(..., min_length=1, max_length=100)
    case_id: Optional[str] = Field(default=None, max_length=255)
    detector_name: str = Field(
        default="baseline_zscore", min_length=1, max_length=100
    )
    window_seconds: int = Field(default=60, ge=5, le=3600)
    configuration: dict[str, Any] = Field(default_factory=dict)


class AnalysisRunSummaryPayload(BaseModel):
    """Structured summary persisted on a completed analysis run."""

    records_processed: int = 0
    total_windows: int = 0
    anomaly_count: int = 0
    services_affected: list[str] = Field(default_factory=list)
    service_names: list[str] = Field(default_factory=list)
    available_signals: list[str] = Field(default_factory=list)
    unavailable_signals: list[str] = Field(default_factory=list)
    topology_available: bool = False
    topology_edge_count: int = 0
    inject_time: Optional[int] = None
    ground_truth_service: Optional[str] = None
    fault_type: Optional[str] = None
    rca_evaluation: Optional[dict[str, Any]] = None
    warnings: list[str] = Field(default_factory=list)


class AnalysisRunRead(BaseModel):
    """Serialized analysis run record returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    case_id: Optional[str] = None
    status: str
    detector_name: str
    configuration: dict[str, Any] = Field(default_factory=dict)
    summary: Optional[AnalysisRunSummaryPayload] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None


class AnalysisRunListResponse(BaseModel):
    """Wrapper list response for analysis runs."""

    runs: list[AnalysisRunRead]


class AnomalyRead(BaseModel):
    """Persisted anomaly record for a given run."""

    anomaly_id: str
    service_id: str
    start_time: str
    end_time: str
    anomaly_score: float
    detector_name: str
    feature_context: dict[str, Optional[float]] = Field(default_factory=dict)
    missing_features: list[str] = Field(default_factory=list)


class AnomalyListResponse(BaseModel):
    """Response payload for GET /api/analysis-runs/{run_id}/anomalies."""

    run_id: str
    anomalies: list[AnomalyRead]


class RcaCandidateRead(BaseModel):
    """Ranked candidate cause for an anomaly."""

    service_id: str
    rank: int
    score: float
    evidence: list[str] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)
    score_breakdown: dict[str, float] = Field(default_factory=dict)


class RcaHypothesisRead(BaseModel):
    """Ranked RCA hypotheses for a single anomaly interval."""

    anomaly_id: str
    anomaly_service_id: str
    start_time: str
    end_time: str
    ranked_candidates: list[RcaCandidateRead] = Field(default_factory=list)
    diagnosis_note: str
    topology_available: bool = False


class RcaResponse(BaseModel):
    """Response payload for GET /api/analysis-runs/{run_id}/rca."""

    run_id: str
    hypotheses: list[RcaHypothesisRead] = Field(default_factory=list)
    diagnosis_disclaimer: str = (
        "Ranked hypotheses are based on available evidence and do not prove causation."
    )


class DataQualityRead(BaseModel):
    """Response payload for GET /api/analysis-runs/{run_id}/quality."""

    run_id: str
    missingness: dict[str, float] = Field(default_factory=dict)
    parse_errors: int = 0
    duplicate_count: int = 0
    out_of_order_count: int = 0
    unavailable_signals: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class TimelinePointRead(BaseModel):
    """Single scored window entry for timeline charts."""

    service_id: str
    start_time: str
    end_time: str
    anomaly_score: float
    is_anomaly: bool
    split: str
    feature_context: dict[str, Optional[float]] = Field(default_factory=dict)


class TimelineResponse(BaseModel):
    """Response payload for GET /api/analysis-runs/{run_id}/timeline."""

    run_id: str
    services: list[str] = Field(default_factory=list)
    inject_time: Optional[int] = None
    points: list[TimelinePointRead] = Field(default_factory=list)
