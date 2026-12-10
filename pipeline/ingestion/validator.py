"""Dataset inspection and validation functions for Member 1 (no data mutation)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from pipeline.ingestion.schema import (
    KNOWN_LOG_COLUMNS,
    KNOWN_TRACE_COLUMNS,
    REQUIRED_LOG_COLUMNS,
    REQUIRED_METRICS_TIMESTAMP_COL,
    REQUIRED_TRACE_COLUMNS,
    SUPPORTED_TABLE_EXTENSIONS,
    extract_metric_services_and_types,
    parse_case_annotations,
)

SIGNAL_NAMES = ("metrics", "logs", "traces")
ALLOWED_CASE_EXTENSIONS = SUPPORTED_TABLE_EXTENSIONS + (".txt",)


def _inspect_timestamp_series(series: pd.Series, column_name: str, expected_kind: str) -> dict[str, Any]:
    """Summarize timestamp properties without mutating the input series."""
    non_null = series.dropna()
    info: dict[str, Any] = {
        "column": column_name,
        "dtype": str(series.dtype),
        "expected_kind": expected_kind,
        "non_null_count": int(len(non_null)),
        "null_count": int(series.isna().sum()),
        "valid": True,
    }

    if non_null.empty:
        info["valid"] = False
        info["note"] = "All timestamp values are missing."
        return info

    if expected_kind == "clock_hhmm":
        sample_values = [str(val) for val in non_null.head(3).tolist()]
        info["min"] = str(non_null.min())
        info["max"] = str(non_null.max())
        info["sample_values"] = sample_values
        info["note"] = "Clock-time string (HH:MM); use startTimeMillis/startTime for epoch alignment."
        return info

    numeric = pd.to_numeric(non_null, errors="coerce")
    unparseable = int(numeric.isna().sum())
    info["unparseable_count"] = unparseable
    if unparseable > 0:
        info["valid"] = False
        info["note"] = f"{unparseable} non-numeric timestamp values found."
        return info

    info["min"] = int(numeric.min())
    info["max"] = int(numeric.max())
    info["unique_count"] = int(numeric.nunique())
    info["is_monotonic_increasing"] = bool(numeric.is_monotonic_increasing)
    info["duplicate_timestamp_count"] = int(len(numeric) - numeric.nunique())
    return info


def validate_table(
    df: pd.DataFrame,
    signal_type: str,
    file_name: str | None = None,
) -> dict[str, Any]:
    """Inspect and validate a single loaded telemetry DataFrame.

    Never drops or modifies missing values or duplicate rows; reports them
    transparently for downstream stages.
    """
    columns = [str(col) for col in df.columns]
    dtypes = {str(col): str(dtype) for col, dtype in df.dtypes.items()}
    missing_by_col = {str(col): int(df[col].isna().sum()) for col in df.columns}
    columns_with_missing = {k: v for k, v in missing_by_col.items() if v > 0}
    total_missing = int(sum(missing_by_col.values()))
    duplicate_rows = int(df.duplicated().sum())

    warnings: list[str] = []
    errors: list[str] = []
    unexpected_columns: list[str] = []
    missing_required_columns: list[str] = []
    timestamp_checks: dict[str, Any] = {}
    service_identifiers: dict[str, Any] = {}

    if df.empty:
        msg = f"{signal_type} table ({file_name or signal_type}) has 0 rows."
        if signal_type == "metrics":
            errors.append(msg)
        else:
            warnings.append(msg)

    if signal_type == "metrics":
        if REQUIRED_METRICS_TIMESTAMP_COL not in columns:
            missing_required_columns.append(REQUIRED_METRICS_TIMESTAMP_COL)
            errors.append(f"Metrics table is missing required timestamp column '{REQUIRED_METRICS_TIMESTAMP_COL}'.")
        elif not df.empty:
            timestamp_checks["time"] = _inspect_timestamp_series(df["time"], "time", "unix_seconds")
            if not timestamp_checks["time"]["valid"]:
                errors.append(f"Invalid metrics 'time' column: {timestamp_checks['time'].get('note')}")

        parsed = extract_metric_services_and_types(columns)
        service_identifiers["service_prefixes"] = parsed["service_prefixes"]
        service_identifiers["metric_suffixes"] = parsed["metric_suffixes"]
        if parsed["columns_without_separator"]:
            unexpected_columns.extend(parsed["columns_without_separator"])
            warnings.append(
                f"Metrics columns without '<service>_<metric>' separator: {parsed['columns_without_separator']}"
            )
        if parsed["unexpected_metric_columns"]:
            unexpected_columns.extend(parsed["unexpected_metric_columns"])
            warnings.append(
                f"Metrics columns with unexpected suffixes: {parsed['unexpected_metric_columns']}"
            )

    elif signal_type == "logs":
        missing_required_columns = [c for c in REQUIRED_LOG_COLUMNS if c not in columns]
        if missing_required_columns:
            errors.append(f"Logs table missing required columns: {missing_required_columns}")

        unexpected_columns = sorted(c for c in columns if c not in KNOWN_LOG_COLUMNS)
        if unexpected_columns:
            warnings.append(f"Unexpected columns in logs table: {unexpected_columns}")

        if "timestamp" in columns and not df.empty:
            timestamp_checks["timestamp"] = _inspect_timestamp_series(df["timestamp"], "timestamp", "unix_seconds")
        if "container_name" in columns:
            counts = df["container_name"].value_counts(dropna=False)
            service_identifiers["container_names"] = {str(k): int(v) for k, v in counts.items()}

    elif signal_type == "traces":
        missing_required_columns = [c for c in REQUIRED_TRACE_COLUMNS if c not in columns]
        if missing_required_columns:
            errors.append(f"Traces table missing required columns: {missing_required_columns}")

        unexpected_columns = sorted(c for c in columns if c not in KNOWN_TRACE_COLUMNS)
        if unexpected_columns:
            warnings.append(f"Unexpected columns in traces table: {unexpected_columns}")

        if not df.empty:
            if "startTimeMillis" in columns:
                timestamp_checks["startTimeMillis"] = _inspect_timestamp_series(
                    df["startTimeMillis"], "startTimeMillis", "unix_milliseconds"
                )
            if "startTime" in columns:
                timestamp_checks["startTime"] = _inspect_timestamp_series(
                    df["startTime"], "startTime", "unix_microseconds"
                )
            if "time" in columns:
                # Distinguish HH:MM strings (RE2-OB released parquet) from numeric unix seconds
                sample = df["time"].dropna().head(1)
                if not sample.empty and ":" in str(sample.iloc[0]):
                    timestamp_checks["time"] = _inspect_timestamp_series(df["time"], "time", "clock_hhmm")
                else:
                    timestamp_checks["time"] = _inspect_timestamp_series(df["time"], "time", "unix_seconds")

        if "serviceName" in columns:
            counts = df["serviceName"].value_counts(dropna=False)
            service_identifiers["service_names"] = {str(k): int(v) for k, v in counts.items()}
        if "parentSpanID" in columns:
            service_identifiers["root_span_count_null_parent"] = int(df["parentSpanID"].isna().sum())

    if total_missing > 0:
        warnings.append(
            f"{signal_type} has {total_missing} missing cells across {len(columns_with_missing)} column(s)."
        )
    if duplicate_rows > 0:
        warnings.append(f"{signal_type} contains {duplicate_rows} exact duplicate row(s).")

    return {
        "signal_type": signal_type,
        "file_name": file_name,
        "is_empty": bool(df.empty),
        "row_count": int(len(df)),
        "column_count": int(len(columns)),
        "columns": columns,
        "dtypes": dtypes,
        "total_missing_cells": total_missing,
        "missing_by_column": missing_by_col,
        "columns_with_missing": columns_with_missing,
        "duplicate_row_count": duplicate_rows,
        "missing_required_columns": missing_required_columns,
        "unexpected_columns": sorted(set(unexpected_columns)),
        "timestamp_checks": timestamp_checks,
        "service_identifiers": service_identifiers,
        "warnings": warnings,
        "errors": errors,
        "is_valid": len(errors) == 0,
    }


def _find_signal_file(case_dir: Path, signal_name: str) -> Path | None:
    """Locate `<signal>.parquet` or `<signal>.csv` inside ``case_dir``."""
    for ext in SUPPORTED_TABLE_EXTENSIONS:
        candidate = case_dir / f"{signal_name}{ext}"
        if candidate.is_file():
            return candidate
    return None


def _inspect_inject_time(case_dir: Path, inject_time: int | None) -> dict[str, Any]:
    """Validate fault-injection timestamp file existence and parseability."""
    inject_path = case_dir / "inject_time.txt"
    if not inject_path.is_file():
        return {
            "present": False,
            "file_name": None,
            "inject_time": None,
            "valid": True,
            "note": "Optional inject_time.txt not present.",
        }

    raw_text = inject_path.read_text(encoding="utf-8").strip()
    if not raw_text:
        return {
            "present": True,
            "file_name": "inject_time.txt",
            "inject_time": None,
            "valid": False,
            "note": "inject_time.txt is empty.",
        }

    if inject_time is not None:
        return {
            "present": True,
            "file_name": "inject_time.txt",
            "inject_time": inject_time,
            "valid": True,
            "note": "Parsed integer fault-injection timestamp.",
        }

    try:
        parsed = int(raw_text)
        return {
            "present": True,
            "file_name": "inject_time.txt",
            "inject_time": parsed,
            "valid": True,
            "note": "Parsed integer fault-injection timestamp.",
        }
    except ValueError:
        return {
            "present": True,
            "file_name": "inject_time.txt",
            "inject_time": None,
            "valid": False,
            "note": f"Non-integer value in inject_time.txt: {raw_text!r}",
        }


def validate_case(
    case_dir: str | Path,
    tables: dict[str, pd.DataFrame | None] | None = None,
    inject_time: int | None = None,
    file_notes: list[str] | None = None,
) -> dict[str, Any]:
    """Validate a single failure case directory and its telemetry tables."""
    case_path = Path(case_dir)
    case_id = case_path.name
    exists = case_path.is_dir()

    if not exists:
        return {
            "case_id": case_id,
            "case_path": str(case_path),
            "case_directory_exists": False,
            "available_files": [],
            "supported_files": [],
            "unsupported_files": [],
            "empty_files": [],
            "signals": {},
            "fault_injection": {"present": False, "inject_time": None, "valid": False},
            "root_cause_annotations": parse_case_annotations(case_id),
            "warnings": [],
            "errors": [f"Case directory does not exist: {case_path}"],
            "is_valid": False,
        }

    available_files = sorted(p.name for p in case_path.iterdir() if p.is_file())
    supported_files = [f for f in available_files if Path(f).suffix.lower() in ALLOWED_CASE_EXTENSIONS]
    unsupported_files = [f for f in available_files if Path(f).suffix.lower() not in ALLOWED_CASE_EXTENSIONS]
    empty_files = [f for f in available_files if (case_path / f).stat().st_size == 0]

    warnings: list[str] = list(file_notes or [])
    errors: list[str] = []

    if unsupported_files:
        warnings.append(f"Unsupported file format(s) present: {unsupported_files}")
    for empty_name in empty_files:
        msg = f"Zero-byte empty file detected: {empty_name}"
        if empty_name.startswith("metrics."):
            errors.append(msg)
        else:
            warnings.append(msg)

    signal_reports: dict[str, Any] = {}
    for signal_name in SIGNAL_NAMES:
        signal_file = _find_signal_file(case_path, signal_name)
        df = tables.get(signal_name) if tables is not None else None

        if df is None and signal_file is not None and signal_file.stat().st_size > 0 and tables is None:
            if signal_file.suffix.lower() == ".parquet":
                df = pd.read_parquet(signal_file)
            else:
                df = pd.read_csv(signal_file)

        if df is not None:
            table_report = validate_table(
                df,
                signal_type=signal_name,
                file_name=signal_file.name if signal_file else None,
            )
            if table_report["is_empty"] and signal_file is not None and signal_file.name not in empty_files:
                empty_files.append(signal_file.name)
            signal_reports[signal_name] = table_report
            warnings.extend(table_report["warnings"])
            errors.extend(table_report["errors"])
        else:
            if signal_name == "metrics":
                if signal_file is None:
                    errors.append("Required metrics file (metrics.parquet or metrics.csv) is missing.")
                signal_reports[signal_name] = {
                    "signal_type": signal_name,
                    "present": False,
                    "is_valid": False,
                }
            else:
                if signal_file is not None and signal_file.stat().st_size > 0:
                    # Header-only CSV or 0-row Parquet skipped during loading
                    if signal_file.name not in empty_files:
                        empty_files.append(signal_file.name)
                    signal_reports[signal_name] = {
                        "signal_type": signal_name,
                        "file_name": signal_file.name,
                        "present": True,
                        "is_empty": True,
                        "row_count": 0,
                        "is_valid": True,
                    }
                else:
                    if signal_file is None:
                        warnings.append(f"Optional {signal_name} file not available.")
                    signal_reports[signal_name] = {
                        "signal_type": signal_name,
                        "present": signal_file is not None,
                        "is_empty": signal_file is not None,
                        "is_valid": True,
                    }

    fault_injection = _inspect_inject_time(case_path, inject_time)
    if not fault_injection["valid"]:
        errors.append(str(fault_injection["note"]))
    elif fault_injection["present"] and fault_injection["inject_time"] is not None:
        metrics_ts = signal_reports.get("metrics", {}).get("timestamp_checks", {}).get("time", {})
        t_min = metrics_ts.get("min")
        t_max = metrics_ts.get("max")
        inj = fault_injection["inject_time"]
        if t_min is not None and t_max is not None:
            in_range = t_min <= inj <= t_max
            fault_injection["within_metrics_window"] = in_range
            if not in_range:
                warnings.append(
                    f"inject_time ({inj}) falls outside metrics window [{t_min}, {t_max}]."
                )

    annotations = parse_case_annotations(case_id)
    root_cause_file = case_path / "root_cause.txt"
    annotations["has_root_cause_file"] = root_cause_file.is_file()
    if root_cause_file.is_file():
        annotations["root_cause_text"] = root_cause_file.read_text(encoding="utf-8").strip()

    return {
        "case_id": case_id,
        "case_path": str(case_path),
        "case_directory_exists": True,
        "available_files": available_files,
        "supported_files": supported_files,
        "unsupported_files": unsupported_files,
        "empty_files": sorted(set(empty_files)),
        "signals": signal_reports,
        "fault_injection": fault_injection,
        "root_cause_annotations": annotations,
        "warnings": warnings,
        "errors": errors,
        "is_valid": len(errors) == 0,
    }


def validate_dataset(
    dataset_dir: str | Path,
    case_validations: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate a dataset directory (multi-case or single-case) and summarize findings."""
    path = Path(dataset_dir)
    if not path.is_dir():
        return {
            "dataset_path": str(path),
            "dataset_directory_exists": False,
            "case_count": 0,
            "valid_case_count": 0,
            "cases": {},
            "warnings": [],
            "errors": [f"Dataset directory does not exist: {path}"],
            "is_valid": False,
        }

    if case_validations is None:
        subdirs = sorted(p for p in path.iterdir() if p.is_dir() and not p.name.startswith("."))
        case_dirs = subdirs if subdirs else [path]
        case_validations = {c.name: validate_case(c) for c in case_dirs}

    all_warnings: list[str] = []
    all_errors: list[str] = []
    valid_count = 0

    for cid, report in case_validations.items():
        if report.get("is_valid"):
            valid_count += 1
        for w in report.get("warnings", []):
            all_warnings.append(f"[{cid}] {w}")
        for e in report.get("errors", []):
            all_errors.append(f"[{cid}] {e}")

    return {
        "dataset_path": str(path),
        "dataset_directory_exists": True,
        "case_count": len(case_validations),
        "valid_case_count": valid_count,
        "cases": case_validations,
        "warnings": all_warnings,
        "errors": all_errors,
        "is_valid": len(all_errors) == 0 and len(case_validations) > 0,
    }
