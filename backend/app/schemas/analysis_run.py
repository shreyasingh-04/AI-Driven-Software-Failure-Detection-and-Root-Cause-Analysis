"""Pydantic schemas for analysis run metadata and status."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


RunStatus = Literal["pending", "running", "completed", "failed"]


class AnalysisRunCreate(BaseModel):
    """Request payload to create a new analysis run record."""

    dataset_id: str = Field(..., min_length=1, max_length=100)
    detector_name: str = Field(
        default="baseline_zscore", min_length=1, max_length=100
    )
    configuration: dict[str, Any] = Field(default_factory=dict)


class AnalysisRunRead(BaseModel):
    """Serialized analysis run record returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    status: str
    detector_name: str
    configuration: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None


class AnalysisRunListResponse(BaseModel):
    """Wrapper list response for analysis runs."""

    runs: list[AnalysisRunRead]
