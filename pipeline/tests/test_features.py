"""Unit tests for Member 2 feature extraction and Member 3 contract compliance."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pipeline.anomaly_detection import detect_anomalies
from pipeline.common.contracts import FEATURE_TABLE_META_COLUMNS
from pipeline.features import extract_features
from pipeline.preprocessing import preprocess_telemetry


def test_extract_features_types_uniqueness_and_gt_stripping() -> None:
    aligned_df = pd.DataFrame(
        {
            "service_id": ["checkoutservice", "frontend"],
            "window_start": pd.to_datetime(
                ["2025-01-01T00:00:00Z", "2025-01-01T00:00:00Z"], utc=True
            ),
            "window_end": pd.to_datetime(
                ["2025-01-01T00:01:00Z", "2025-01-01T00:01:00Z"], utc=True
            ),
            "metric_cpu_mean": [0.45, np.nan],
            "metric_mem_max": [1024.0, 2048.0],
            "log_count": [12.0, 30.0],
            "log_error_keyword_count": [2.0, 0.0],
            "trace_span_count": [20.0, 45.0],
            "trace_duration_mean": [150.0, 220.0],
            "trace_error_status_count": [1.0, np.nan],
            "missing_metrics": [0, 0],
            "missing_logs": [0, 0],
            "missing_traces": [0, 0],
            # Provenance and forbidden ground-truth columns that must be excluded
            "case_id": ["case_1", "case_1"],
            "raw_service_names": ["checkoutservice", "frontend,frontendservice"],
            "root_cause_service": ["checkoutservice", "checkoutservice"],
            "inject_time": [1735689600, 1735689600],
            "label": [1, 0],
        }
    )

    feature_df, feature_cols = extract_features(aligned_df)

    assert tuple(feature_df.columns[:3]) == FEATURE_TABLE_META_COLUMNS
    assert not feature_df.duplicated(subset=list(FEATURE_TABLE_META_COLUMNS)).any()

    # Ground-truth and string provenance columns must be stripped
    for forbidden in ("case_id", "raw_service_names", "root_cause_service", "inject_time", "label"):
        assert forbidden not in feature_df.columns

    # Missing values must remain NaN, never coerced to 0
    fe_row = feature_df[feature_df["service_id"] == "frontend"].iloc[0]
    assert np.isnan(fe_row["metric_cpu_mean"])
    assert np.isnan(fe_row["trace_error_status_count"])

    # Every column outside FEATURE_TABLE_META_COLUMNS must be numeric and non-bool
    for col in feature_df.columns:
        if col in FEATURE_TABLE_META_COLUMNS:
            continue
        assert pd.api.types.is_numeric_dtype(feature_df[col])
        assert not pd.api.types.is_bool_dtype(feature_df[col])

    assert set(feature_cols) == {
        "metric_cpu_mean",
        "metric_mem_max",
        "log_count",
        "log_error_keyword_count",
        "trace_span_count",
        "trace_duration_mean",
        "trace_error_status_count",
    }


def test_extract_features_rejects_duplicate_service_windows() -> None:
    dup_df = pd.DataFrame(
        {
            "service_id": ["svc-a", "svc-a"],
            "window_start": pd.to_datetime(
                ["2025-01-01T00:00:00Z", "2025-01-01T00:00:00Z"], utc=True
            ),
            "window_end": pd.to_datetime(
                ["2025-01-01T00:01:00Z", "2025-01-01T00:01:00Z"], utc=True
            ),
            "metric_cpu_mean": [0.1, 0.2],
            "missing_metrics": [0, 0],
        }
    )
    with pytest.raises(ValueError, match="Duplicate"):
        extract_features(dup_df)


def test_preprocessed_features_feed_into_member3_detectors() -> None:
    # Build 12 60s windows with an injected CPU & log-error spike in window 10
    base_ts = 1700000040  # 2023-11-14T22:14:00Z (window-aligned)
    metric_rows = []
    log_rows = []
    for w in range(12):
        ts = base_ts + w * 60
        is_spike = w == 10
        metric_rows.append(
            {
                "time": ts,
                "checkoutservice_cpu": 95.0 if is_spike else 12.0 + (w % 3) * 0.5,
                "frontend_cpu": 10.0 + (w % 2) * 0.4,
            }
        )
        log_rows.append(
            {
                "timestamp": ts + 1,
                "container_name": "checkoutservice",
                "message": "fatal timeout exception" if is_spike else "order ok",
            }
        )

    raw_bundle = {
        "dataset_id": "SYNTHETIC-FLOW",
        "cases": {
            "case_1": {
                "case_id": "case_1",
                "telemetry": {
                    "metrics": pd.DataFrame(metric_rows),
                    "logs": pd.DataFrame(log_rows),
                    "traces": None,
                },
            }
        },
    }

    preprocessed = preprocess_telemetry(raw_bundle)
    feature_df = preprocessed["feature_df"]

    det = detect_anomalies(
        feature_df,
        config={"detector": "baseline_zscore", "train_fraction": 0.6},
    )
    assert det["status"] == "completed"
    assert det["summary"]["anomaly_count"] >= 1
    assert "checkoutservice" in det["summary"]["services_affected"]
    assert "missing_traces" not in det["summary"]["feature_columns_used"]


def test_extract_features_can_omit_missing_indicators() -> None:
    aligned_df = pd.DataFrame(
        {
            "service_id": ["frontend"],
            "window_start": pd.to_datetime(["2025-01-01T00:00:00Z"], utc=True),
            "window_end": pd.to_datetime(["2025-01-01T00:01:00Z"], utc=True),
            "metric_cpu_mean": [0.25],
            "missing_metrics": [0],
            "missing_logs": [1],
            "missing_traces": [1],
        }
    )

    feature_df, feature_cols = extract_features(
        aligned_df, config={"include_missing_indicators": False}
    )
    assert feature_cols == ["metric_cpu_mean"]
    assert list(feature_df.columns) == [
        "service_id",
        "window_start",
        "window_end",
        "metric_cpu_mean",
    ]
    assert not any(c.startswith("missing_") for c in feature_df.columns)
