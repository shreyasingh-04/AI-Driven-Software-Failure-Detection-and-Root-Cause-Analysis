"""Dataset ingestion module for Member 1 (RCAEval RE2-OB and compatible layouts)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd

from pipeline.ingestion.exceptions import (
    DatasetNotFoundError,
    EmptyTelemetryFileError,
    InvalidAnnotationError,
    MissingRequiredFileError,
    UnsupportedFileFormatError,
)
from pipeline.ingestion.schema import SUPPORTED_TABLE_EXTENSIONS, parse_case_annotations
from pipeline.ingestion.validator import validate_case, validate_dataset

# Resolve repository root dynamically: <repo_root>/pipeline/ingestion/loader.py -> parents[2]
REPO_ROOT = Path(__file__).resolve().parents[2]


def get_raw_data_root() -> Path:
    """Return the configured raw data root directory (defaults to ``<repo_root>/data/raw``)."""
    env_override = os.environ.get("RCA_DATA_RAW_DIR")
    if env_override:
        return Path(env_override)
    return REPO_ROOT / "data" / "raw"


def resolve_dataset_path(dataset_id: str) -> tuple[Path, str]:
    """Locate a dataset or case directory from ``dataset_id`` or an explicit path."""
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise ValueError("dataset_id must be a non-empty string.")

    cleaned = dataset_id.strip()
    direct_path = Path(cleaned)
    if direct_path.exists():
        if not direct_path.is_dir():
            raise DatasetNotFoundError(f"Expected a directory for dataset '{cleaned}', found a file: {direct_path}")
        return direct_path.resolve(), direct_path.name

    raw_root = get_raw_data_root()
    candidates = [
        raw_root / "rcaeval" / cleaned,
        raw_root / cleaned,
    ]

    # Also allow passing a single case_id directly (e.g., "re2ob_checkoutservice_cpu_1")
    rcaeval_dir = raw_root / "rcaeval"
    if rcaeval_dir.is_dir():
        for suite_dir in sorted(p for p in rcaeval_dir.iterdir() if p.is_dir() and not p.name.startswith(".")):
            candidates.append(suite_dir / cleaned)

    for candidate in candidates:
        if candidate.is_dir():
            return candidate.resolve(), cleaned

    expected_default = raw_root / "rcaeval" / cleaned
    raise DatasetNotFoundError(
        f"Dataset '{cleaned}' could not be found. Looked under '{expected_default}' and '{raw_root / cleaned}'. "
        "Refer to data/README.md for dataset download and directory setup instructions."
    )


def _locate_signal_file(case_dir: Path, signal_name: str) -> Path | None:
    """Find ``<signal_name>.parquet`` or ``<signal_name>.csv`` in ``case_dir``."""
    for ext in SUPPORTED_TABLE_EXTENSIONS:
        candidate = case_dir / f"{signal_name}{ext}"
        if candidate.is_file():
            return candidate
    return None


def read_telemetry_table(file_path: Path) -> pd.DataFrame:
    """Read a CSV or Parquet telemetry file with clear error messages."""
    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_TABLE_EXTENSIONS:
        raise UnsupportedFileFormatError(
            f"Unsupported telemetry file format '{suffix}' for '{file_path.name}'. "
            f"Supported formats: {SUPPORTED_TABLE_EXTENSIONS}."
        )

    if file_path.stat().st_size == 0:
        raise EmptyTelemetryFileError(f"Telemetry file '{file_path}' is empty (0 bytes).")

    try:
        if suffix == ".parquet":
            df = pd.read_parquet(file_path)
        else:
            df = pd.read_csv(file_path)
    except pd.errors.EmptyDataError as exc:
        raise EmptyTelemetryFileError(f"CSV file '{file_path}' has no columns or data.") from exc
    except Exception as exc:
        raise EmptyTelemetryFileError(f"Failed to read telemetry file '{file_path}': {exc}") from exc

    if df.empty:
        raise EmptyTelemetryFileError(f"Telemetry file '{file_path}' contains 0 data rows.")

    return df


def read_inject_time(case_dir: Path) -> tuple[int | None, str | None]:
    """Read optional ``inject_time.txt`` returning ``(timestamp, file_name)``."""
    inject_path = case_dir / "inject_time.txt"
    if not inject_path.is_file():
        return None, None

    raw_text = inject_path.read_text(encoding="utf-8").strip()
    if not raw_text:
        raise InvalidAnnotationError(f"Fault injection file '{inject_path}' is empty.")

    try:
        return int(raw_text), inject_path.name
    except ValueError as exc:
        raise InvalidAnnotationError(
            f"Fault injection file '{inject_path}' must contain an integer Unix timestamp, got {raw_text!r}."
        ) from exc


def _load_optional_signal(
    case_dir: Path,
    signal_name: str,
    notes: list[str],
) -> tuple[pd.DataFrame | None, Path | None]:
    """Load an optional signal (``logs`` or ``traces``), skipping missing or empty files safely."""
    signal_path = _locate_signal_file(case_dir, signal_name)
    if signal_path is None:
        return None, None

    try:
        df = read_telemetry_table(signal_path)
        return df, signal_path
    except EmptyTelemetryFileError as exc:
        notes.append(f"Optional {signal_name} file '{signal_path.name}' was skipped: {exc}")
        return None, signal_path


def _build_case_metadata(
    case_dir: Path,
    file_map: dict[str, str | None],
    validation: dict[str, Any],
    tables: dict[str, pd.DataFrame | None],
) -> dict[str, Any]:
    """Build clean telemetry metadata without leaking ground-truth labels."""
    available_signals = [name for name in ("metrics", "logs", "traces") if tables.get(name) is not None]
    missing_signals = [name for name in ("logs", "traces") if tables.get(name) is None]

    file_formats = {
        sig: Path(fname).suffix.lstrip(".").lower()
        for sig, fname in file_map.items()
        if fname is not None
    }

    row_counts = {
        sig: (int(len(df)) if df is not None else 0)
        for sig, df in tables.items()
    }
    column_counts = {
        sig: (int(len(df.columns)) if df is not None else 0)
        for sig, df in tables.items()
    }

    signals_val = validation.get("signals", {})
    service_identifiers = {
        "metrics_prefixes": signals_val.get("metrics", {}).get("service_identifiers", {}).get("service_prefixes", []),
        "logs_containers": sorted(
            signals_val.get("logs", {}).get("service_identifiers", {}).get("container_names", {}).keys()
        ),
        "traces_services": sorted(
            signals_val.get("traces", {}).get("service_identifiers", {}).get("service_names", {}).keys()
        ),
    }

    timestamp_ranges: dict[str, Any] = {}
    for sig in available_signals:
        ts_checks = signals_val.get(sig, {}).get("timestamp_checks", {})
        if ts_checks:
            timestamp_ranges[sig] = ts_checks

    return {
        "case_id": case_dir.name,
        "case_path": str(case_dir),
        "available_signals": available_signals,
        "missing_signals": missing_signals,
        "files": file_map,
        "file_formats": file_formats,
        "row_counts": row_counts,
        "column_counts": column_counts,
        "service_identifiers": service_identifiers,
        "timestamp_ranges": timestamp_ranges,
    }


def _build_ground_truth(case_dir: Path, inject_time: int | None) -> dict[str, Any]:
    """Assemble ground-truth labels separately from telemetry inputs to prevent leakage."""
    parsed = parse_case_annotations(case_dir.name)
    root_cause_file = case_dir / "root_cause.txt"
    root_cause_text = root_cause_file.read_text(encoding="utf-8").strip() if root_cause_file.is_file() else None

    sources: list[str] = []
    if inject_time is not None:
        sources.append("inject_time.txt")
    if parsed.get("label_source"):
        sources.append(parsed["label_source"])
    if root_cause_text is not None:
        sources.append("root_cause.txt")

    return {
        "inject_time": inject_time,
        "root_cause_service": parsed["root_cause_service"],
        "fault_type": parsed["fault_type"],
        "repetition": parsed["repetition"],
        "root_cause_text": root_cause_text,
        "label_source": " + ".join(sources) if sources else None,
    }


def load_case(case_dir: str | Path) -> dict[str, Any]:
    """Load and validate a single failure case directory."""
    case_path = Path(case_dir).resolve()
    if not case_path.is_dir():
        raise DatasetNotFoundError(f"Case directory does not exist: {case_path}")

    metrics_path = _locate_signal_file(case_path, "metrics")
    if metrics_path is None:
        raise MissingRequiredFileError(
            f"Required metrics file ('metrics.parquet' or 'metrics.csv') not found in case '{case_path.name}' ({case_path})."
        )

    metrics_df = read_telemetry_table(metrics_path)
    notes: list[str] = []
    logs_df, logs_path = _load_optional_signal(case_path, "logs", notes)
    traces_df, traces_path = _load_optional_signal(case_path, "traces", notes)
    inject_time, inject_file = read_inject_time(case_path)

    tables = {
        "metrics": metrics_df,
        "logs": logs_df,
        "traces": traces_df,
    }
    file_map = {
        "metrics": metrics_path.name,
        "logs": logs_path.name if logs_path else None,
        "traces": traces_path.name if traces_path else None,
        "inject_time": inject_file,
    }

    validation = validate_case(
        case_path,
        tables=tables,
        inject_time=inject_time,
        file_notes=notes,
    )
    metadata = _build_case_metadata(case_path, file_map, validation, tables)
    ground_truth = _build_ground_truth(case_path, inject_time)

    return {
        "case_id": case_path.name,
        "case_path": str(case_path),
        "telemetry": tables,
        "metadata": metadata,
        "validation": validation,
        "ground_truth": ground_truth,
    }


def _discover_case_dirs(dataset_path: Path) -> list[Path]:
    """Identify failure case directories under ``dataset_path`` (or treat it as one case)."""
    if _locate_signal_file(dataset_path, "metrics") is not None:
        return [dataset_path]

    # If the directory looks like a single case folder (has logs/traces/inject_time),
    # return it so load_case raises a clear MissingRequiredFileError for metrics.
    if any(
        _locate_signal_file(dataset_path, sig) is not None for sig in ("logs", "traces")
    ) or (dataset_path / "inject_time.txt").is_file():
        return [dataset_path]

    subdirs = sorted(
        p for p in dataset_path.iterdir()
        if p.is_dir() and not p.name.startswith(".")
    )
    if not subdirs:
        raise MissingRequiredFileError(
            f"No case subdirectories and no 'metrics.parquet'/'metrics.csv' found in '{dataset_path}'."
        )
    return subdirs


def load_dataset(dataset_id: str) -> dict[str, Any]:
    """Load telemetry tables, metadata, validation results, and separated ground truth.

    Args:
        dataset_id: Dataset identifier (for example ``'RE2-OB'``), a single case ID
            (for example ``'re2ob_checkoutservice_cpu_1'``), or a local directory path.

    Returns:
        Dictionary containing ``dataset_id``, ``dataset_path``, ``case_ids``,
        ``cases`` (telemetry + metadata + per-case validation), ``ground_truth``
        (strictly separated from telemetry inputs), and ``validation_summary``.
    """
    dataset_path, resolved_id = resolve_dataset_path(dataset_id)
    case_dirs = _discover_case_dirs(dataset_path)

    cases: dict[str, Any] = {}
    ground_truth: dict[str, Any] = {}
    case_validations: dict[str, dict[str, Any]] = {}

    for case_dir in case_dirs:
        loaded = load_case(case_dir)
        cid = loaded["case_id"]
        cases[cid] = {
            "case_id": cid,
            "case_path": loaded["case_path"],
            "telemetry": loaded["telemetry"],
            "metadata": loaded["metadata"],
            "validation": loaded["validation"],
        }
        ground_truth[cid] = loaded["ground_truth"]
        case_validations[cid] = loaded["validation"]

    validation_summary = validate_dataset(dataset_path, case_validations=case_validations)

    return {
        "dataset_id": resolved_id,
        "dataset_path": str(dataset_path),
        "case_ids": list(cases.keys()),
        "cases": cases,
        "ground_truth": ground_truth,
        "validation_summary": validation_summary,
    }
