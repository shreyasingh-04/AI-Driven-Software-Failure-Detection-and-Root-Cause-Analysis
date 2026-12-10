"""Dataset metadata API routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.database import get_db
from app.schemas.dataset import DatasetCreate, DatasetListResponse, DatasetRead
from app.services.dataset_service import (
    create_dataset_record,
    get_dataset,
    list_datasets,
)

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.get("", response_model=DatasetListResponse)
def get_datasets(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatasetListResponse:
    """List available registered and locally discovered datasets."""
    return DatasetListResponse(
        datasets=list_datasets(db, raw_data_dir=settings.raw_data_dir)
    )


@router.post("", response_model=DatasetRead, status_code=status.HTTP_201_CREATED)
def register_dataset(
    payload: DatasetCreate, db: Session = Depends(get_db)
) -> DatasetRead:
    """Register a local dataset record."""
    if get_dataset(db, payload.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Dataset '{payload.id}' already exists.",
        )
    return create_dataset_record(db, payload)
