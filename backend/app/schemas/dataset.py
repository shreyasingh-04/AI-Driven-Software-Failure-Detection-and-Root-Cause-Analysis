"""Pydantic schemas for dataset metadata."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class DatasetCreate(BaseModel):
    """Payload to register a dataset record."""

    id: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    source_path: str = Field(..., min_length=1, max_length=500)


class DatasetRead(BaseModel):
    """Serialized dataset metadata returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str] = None
    source_path: str
    created_at: datetime


class DatasetListResponse(BaseModel):
    """Wrapper list response for available datasets."""

    datasets: list[DatasetRead]
