"""Service layer for dataset metadata records."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Dataset
from app.schemas.dataset import DatasetCreate, DatasetRead


def list_datasets(db: Session) -> list[DatasetRead]:
    """Return all registered dataset records ordered by creation time."""
    stmt = select(Dataset).order_by(Dataset.created_at.desc())
    records = db.scalars(stmt).all()
    return [DatasetRead.model_validate(record) for record in records]


def get_dataset(db: Session, dataset_id: str) -> DatasetRead | None:
    """Return a single dataset record by ID, or None if missing."""
    record = db.get(Dataset, dataset_id)
    if record is None:
        return None
    return DatasetRead.model_validate(record)


def create_dataset_record(db: Session, payload: DatasetCreate) -> DatasetRead:
    """Persist a new dataset metadata record."""
    record = Dataset(
        id=payload.id,
        name=payload.name,
        description=payload.description,
        source_path=payload.source_path,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return DatasetRead.model_validate(record)
