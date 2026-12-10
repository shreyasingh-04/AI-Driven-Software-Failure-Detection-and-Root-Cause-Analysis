"""Unit tests for Member 1 ingestion and validation modules.

All fixtures created in this test file are synthetic test data constructed solely
for verifying loader and validator behavior—not real RCAEval telemetry records.
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pandas as pd
import pytest

from pipeline.ingestion import (
    DatasetNotFoundError,
    EmptyTelemetryFileError,
    InvalidAnnotationError,
    MissingRequiredFileError,
    UnsupportedFileFormatError,
    load_dataset,
    read_telemetry_table,
    validate_case,
)


def _synthetic_metrics_df() -> pd.DataFrame:
    """Return a minimal synthetic metrics DataFrame (test fixture only)."""
    return pd.DataFrame(
        {
            "time": [1700000000, 1700000001, 1700000002, 1700000003],
            "frontend_cpu": [1.5, 1.8, 2.0, 2.2],
            "checkoutservice_mem": [1000.0, 1024.0, 1050.0, 1100.0],
        }
    )


def _synthetic_logs_df() -> pd.DataFrame:
    """Return a minimal synthetic logs DataFrame (test fixture only)."""
    return pd.DataFrame(
        {
            "timestamp": [1700000000, 1700000001, 1700000002],
            "container_name": ["frontend", "checkoutservice", "frontend"],
            "message": [
                "synthetic log request started",
                "synthetic log processing order",
                "synthetic log request complete",
            ],
        }
    )


def _synthetic_traces_df() -> pd.DataFrame:
    """Return a minimal synthetic traces DataFrame (test fixture only)."""
    return pd.DataFrame(
        {
            "time": ["00:00", "00:00", "00:00"],
            "traceID": ["trace001", "trace001", "trace002"],
            "spanID": ["span001", "span002", "span003"],
            "serviceName": ["frontendservice", "checkoutservice", "frontendservice"],
            "methodName": [None, "PlaceOrder", None],
            "operationName": ["frontend", "hipstershop.CheckoutService/PlaceOrder", "frontend"],
            "parentSpanID": [None, "span001", None],
            "startTimeMillis": [1700000000100, 1700000001200, 1700000002300],
            "startTime": [1700000000100000, 1700000001200000, 1700000002300000],
            "duration": [500, 1200, 450],
            "statusCode": [None, 0, None],
        }
    )


def _write_synthetic_case(
    case_dir: Path,
    *,
    fmt: str = "parquet",
    include_logs: bool = True,
    include_traces: bool = True,
    inject_time: str | None = "1700000002",
    metrics_df: pd.DataFrame | None = None,
    logs_df: pd.DataFrame | None = None,
    traces_df: pd.DataFrame | None = None,
) -> Path:
    """Write a synthetic case directory using CSV or Parquet fixtures."""
    case_dir.mkdir(parents=True, exist_ok=True)
    m_df = metrics_df if metrics_df is not None else _synthetic_metrics_df()
    if fmt == "parquet":
        m_df.to_parquet(case_dir / "metrics.parquet", index=False)
    else:
        m_df.to_csv(case_dir / "metrics.csv", index=False)

    if include_logs:
        l_df = logs_df if logs_df is not None else _synthetic_logs_df()
        if fmt == "parquet":
            l_df.to_parquet(case_dir / "logs.parquet", index=False)
        else:
            l_df.to_csv(case_dir / "logs.csv", index=False)

    if include_traces:
        t_df = traces_df if traces_df is not None else _synthetic_traces_df()
        if fmt == "parquet":
            t_df.to_parquet(case_dir / "traces.parquet", index=False)
        else:
            t_df.to_csv(case_dir / "traces.csv", index=False)

    if inject_time is not None:
        (case_dir / "inject_time.txt").write_text(inject_time, encoding="utf-8")

    return case_dir


def test_load_dataset_signature_matches_contract() -> None:
    sig = inspect.signature(load_dataset)
    params = list(sig.parameters.values())
    assert len(params) == 1
    assert params[0].name == "dataset_id"


def test_valid_dataset_loading_parquet_and_ground_truth_separation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_root = tmp_path / "raw"
    case_dir = raw_root / "rcaeval" / "SYNTHETIC-RE2-OB" / "re2ob_checkoutservice_cpu_99"
    _write_synthetic_case(case_dir, fmt="parquet")
    monkeypatch.setenv("RCA_DATA_RAW_DIR", str(raw_root))

    result = load_dataset("SYNTHETIC-RE2-OB")

    assert result["dataset_id"] == "SYNTHETIC-RE2-OB"
    assert result["case_ids"] == ["re2ob_checkoutservice_cpu_99"]
    assert result["validation_summary"]["is_valid"] is True
    assert result["validation_summary"]["error_count" if "error_count" in result["validation_summary"] else "errors"] == []

    case_entry = result["cases"]["re2ob_checkoutservice_cpu_99"]
    telemetry = case_entry["telemetry"]
    assert set(telemetry.keys()) == {"metrics", "logs", "traces"}
    assert len(telemetry["metrics"]) == 4
    assert len(telemetry["logs"]) == 3
    assert len(telemetry["traces"]) == 3

    # Ground truth must stay separated from telemetry inputs to prevent leakage
    assert "inject_time" not in telemetry
    assert "root_cause_service" not in telemetry
    gt = result["ground_truth"]["re2ob_checkoutservice_cpu_99"]
    assert gt["inject_time"] == 1700000002
    assert gt["root_cause_service"] == "checkoutservice"
    assert gt["fault_type"] == "cpu"
    assert gt["repetition"] == 99


def test_csv_and_parquet_loading(tmp_path: Path) -> None:
    csv_case = _write_synthetic_case(tmp_path / "synthetic_csv_case", fmt="csv")
    pq_case = _write_synthetic_case(tmp_path / "synthetic_pq_case", fmt="parquet")

    csv_result = load_dataset(str(csv_case))
    pq_result = load_dataset(str(pq_case))

    csv_case_data = csv_result["cases"]["synthetic_csv_case"]
    pq_case_data = pq_result["cases"]["synthetic_pq_case"]

    assert csv_case_data["metadata"]["file_formats"]["metrics"] == "csv"
    assert pq_case_data["metadata"]["file_formats"]["metrics"] == "parquet"
    assert len(csv_case_data["telemetry"]["metrics"]) == 4
    assert len(pq_case_data["telemetry"]["metrics"]) == 4
    assert csv_result["ground_truth"]["synthetic_csv_case"]["root_cause_service"] is None


def test_missing_dataset_directory_raises_clear_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RCA_DATA_RAW_DIR", str(tmp_path / "raw"))
    with pytest.raises(DatasetNotFoundError, match="could not be found"):
        load_dataset("NONEXISTENT-DATASET")


def test_missing_required_metrics_file_raises_error(tmp_path: Path) -> None:
    case_dir = tmp_path / "synthetic_missing_metrics"
    case_dir.mkdir()
    _synthetic_logs_df().to_csv(case_dir / "logs.csv", index=False)

    with pytest.raises(MissingRequiredFileError, match="Required metrics file"):
        load_dataset(str(case_dir))


def test_optional_missing_logs_handled_safely(tmp_path: Path) -> None:
    case_dir = _write_synthetic_case(
        tmp_path / "synthetic_no_logs", fmt="csv", include_logs=False, include_traces=True
    )
    result = load_dataset(str(case_dir))
    case_data = result["cases"]["synthetic_no_logs"]

    assert case_data["telemetry"]["logs"] is None
    assert case_data["telemetry"]["traces"] is not None
    assert "logs" in case_data["metadata"]["missing_signals"]
    assert result["validation_summary"]["is_valid"] is True
    assert any("Optional logs file not available" in w for w in case_data["validation"]["warnings"])


def test_optional_missing_traces_handled_safely(tmp_path: Path) -> None:
    case_dir = _write_synthetic_case(
        tmp_path / "synthetic_no_traces", fmt="csv", include_logs=True, include_traces=False
    )
    result = load_dataset(str(case_dir))
    case_data = result["cases"]["synthetic_no_traces"]

    assert case_data["telemetry"]["traces"] is None
    assert case_data["telemetry"]["logs"] is not None
    assert "traces" in case_data["metadata"]["missing_signals"]
    assert result["validation_summary"]["is_valid"] is True
    assert any("Optional traces file not available" in w for w in case_data["validation"]["warnings"])


def test_empty_required_metrics_file_raises_and_empty_optional_warns(tmp_path: Path) -> None:
    # 1. Zero-byte metrics file raises EmptyTelemetryFileError
    empty_metrics_dir = tmp_path / "synthetic_empty_metrics"
    empty_metrics_dir.mkdir()
    (empty_metrics_dir / "metrics.csv").write_text("", encoding="utf-8")

    with pytest.raises(EmptyTelemetryFileError):
        load_dataset(str(empty_metrics_dir))

    # Validation directly on disk also reports the empty file without crashing
    val_report = validate_case(empty_metrics_dir)
    assert "metrics.csv" in val_report["empty_files"]
    assert val_report["is_valid"] is False

    # 2. Header-only optional logs.csv is safely skipped with warning
    header_only_logs_dir = _write_synthetic_case(
        tmp_path / "synthetic_empty_logs", fmt="csv", include_logs=False
    )
    (header_only_logs_dir / "logs.csv").write_text("timestamp,container_name,message\n", encoding="utf-8")

    loaded = load_dataset(str(header_only_logs_dir))
    case_data = loaded["cases"]["synthetic_empty_logs"]
    assert case_data["telemetry"]["logs"] is None
    assert "logs.csv" in case_data["validation"]["empty_files"]
    assert any("was skipped" in w for w in case_data["validation"]["warnings"])


def test_unexpected_columns_reported_as_warnings(tmp_path: Path) -> None:
    metrics_with_extra = _synthetic_metrics_df().assign(unexpected_col=1.0, frontend_custommetric=5.0)
    logs_with_extra = _synthetic_logs_df().assign(extra_log_field="synthetic")
    case_dir = _write_synthetic_case(
        tmp_path / "synthetic_unexpected_cols",
        fmt="csv",
        metrics_df=metrics_with_extra,
        logs_df=logs_with_extra,
    )

    loaded = load_dataset(str(case_dir))
    val = loaded["cases"]["synthetic_unexpected_cols"]["validation"]

    assert val["is_valid"] is True
    assert "unexpected_col" in val["signals"]["metrics"]["unexpected_columns"]
    assert "frontend_custommetric" in val["signals"]["metrics"]["unexpected_columns"]
    assert "extra_log_field" in val["signals"]["logs"]["unexpected_columns"]


def test_missing_values_reported_and_preserved(tmp_path: Path) -> None:
    metrics_with_nulls = _synthetic_metrics_df().copy()
    metrics_with_nulls.loc[1, "frontend_cpu"] = None
    metrics_with_nulls.loc[2, "checkoutservice_mem"] = None

    case_dir = _write_synthetic_case(
        tmp_path / "synthetic_missing_vals", fmt="csv", metrics_df=metrics_with_nulls
    )
    loaded = load_dataset(str(case_dir))
    case_data = loaded["cases"]["synthetic_missing_vals"]

    # Member 1 must preserve missing rows rather than deleting them
    assert len(case_data["telemetry"]["metrics"]) == 4
    m_val = case_data["validation"]["signals"]["metrics"]
    assert m_val["total_missing_cells"] == 2
    assert m_val["columns_with_missing"] == {"frontend_cpu": 1, "checkoutservice_mem": 1}


def test_duplicate_records_reported_and_preserved(tmp_path: Path) -> None:
    logs_with_dups = pd.concat([_synthetic_logs_df(), _synthetic_logs_df().iloc[[0, 0]]], ignore_index=True)
    case_dir = _write_synthetic_case(
        tmp_path / "synthetic_duplicates", fmt="csv", logs_df=logs_with_dups
    )
    loaded = load_dataset(str(case_dir))
    case_data = loaded["cases"]["synthetic_duplicates"]

    # Member 1 must preserve duplicates rather than deleting them
    assert len(case_data["telemetry"]["logs"]) == 5
    l_val = case_data["validation"]["signals"]["logs"]
    assert l_val["duplicate_row_count"] == 2
    assert any("duplicate row" in w for w in case_data["validation"]["warnings"])


def test_unsupported_extension_and_invalid_inject_time(tmp_path: Path) -> None:
    bad_file = tmp_path / "metrics.json"
    bad_file.write_text("{}", encoding="utf-8")
    with pytest.raises(UnsupportedFileFormatError):
        read_telemetry_table(bad_file)

    bad_inject_dir = _write_synthetic_case(
        tmp_path / "synthetic_bad_inject", fmt="csv", inject_time="not_an_integer"
    )
    with pytest.raises(InvalidAnnotationError):
        load_dataset(str(bad_inject_dir))
