"""Service layer for dataset metadata and local dataset discovery."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT
from app.db.models import Dataset
from app.schemas.dataset import DatasetCreate, DatasetRead
from pipeline.ingestion.schema import parse_case_annotations


def _has_telemetry_table(directory: Path) -> bool:
    """Return True if a directory looks like a telemetry case folder."""
    return any(
        (directory / f"metrics{ext}").is_file()
        for ext in (".parquet", ".csv")
    )


def _format_case_description(suite_name: str, case_id: str) -> str:
    """Build a concise human-readable description from RCAEval case metadata."""
    parsed = parse_case_annotations(case_id)
    if parsed.get("fault_type") and parsed.get("root_cause_service"):
        return (
            f"Suite {suite_name} failure case "
            f"(fault: {parsed['fault_type']}, label service: {parsed['root_cause_service']})."
        )
    return f"Local telemetry case discovered under {suite_name}."


def sync_local_datasets(db: Session, raw_data_dir: Path) -> None:
    """Discover local telemetry cases under raw_data_dir and register missing ones."""
    rcaeval_dir = raw_data_dir / "rcaeval"
    if not rcaeval_dir.is_dir():
        return

    discovered: list[tuple[str, str, str, str]] = []
    for suite_dir in sorted(
        p for p in rcaeval_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
    ):
        for case_dir in sorted(
            p for p in suite_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
        ):
            if _has_telemetry_table(case_dir):
                try:
                    rel_path = case_dir.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
                except ValueError:
                    rel_path = str(case_dir.resolve())
                discovered.append(
                    (
                        case_dir.name,
                        f"{suite_dir.name} / {case_dir.name}",
                        _format_case_description(suite_dir.name, case_dir.name),
                        rel_path,
                    )
                )

    if not discovered:
        return

    existing_ids = set(db.scalars(select(Dataset.id)).all())
    added = False
    for ds_id, name, desc, src_path in discovered:
        if ds_id not in existing_ids:
            db.add(
                Dataset(
                    id=ds_id,
                    name=name,
                    description=desc,
                    source_path=src_path,
                )
            )
            added = True

    if added:
        db.commit()


def list_datasets(
    db: Session, raw_data_dir: Path | None = None
) -> list[DatasetRead]:
    """Sync local raw datasets when configured, then return all registered datasets."""
    if raw_data_dir is not None:
        sync_local_datasets(db, raw_data_dir)
    stmt = select(Dataset).order_by(Dataset.id.asc())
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
