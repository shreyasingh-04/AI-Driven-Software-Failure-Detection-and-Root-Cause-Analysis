"""Unit tests for Member 3 anomaly detection using clearly labelled synthetic fixtures."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from pipeline.anomaly_detection import detect_anomalies


def _make_synthetic_telemetry(
    n_windows: int = 20,
    anomaly_indices: set[int] | None = None,
    include_labels: bool = False,
    fault_onset_index: int | None = None,
) -> pd.DataFrame:
    """Create a synthetic per-service, per-window feature DataFrame for unit testing."""
    anomaly_indices = anomaly_indices or set()
    rng = np.random.default_rng(123)
    base_time = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    rows: list[dict] = []

    for i in range(n_windows):
        start = base_time + timedelta(minutes=i)
        end = start + timedelta(minutes=1)
        onset_ts = (
            base_time + timedelta(minutes=fault_onset_index)
            if fault_onset_index is not None
            else pd.NaT
        )

        # Normal baseline for frontend (bounded jitter around stable baseline)
        rows.append(
            {
                "service_id": "frontend",
                "window_start": start,
                "window_end": end,
                "latency_mean": float(20.0 + rng.uniform(-0.8, 0.8)),
                "error_rate": float(0.005 + rng.uniform(-0.001, 0.001)),
                "cpu_usage_mean": float(0.30 + rng.uniform(-0.02, 0.02)),
                "missing_logs": 0,
                **({"label": 0} if include_labels else {}),
                **({"fault_onset_time": onset_ts} if include_labels else {}),
            }
        )

        # checkoutservice with optional injected anomaly at specified indices
        is_fault = i in anomaly_indices
        latency = 250.0 if is_fault else float(25.0 + rng.uniform(-1.0, 1.0))
        err_rate = 0.45 if is_fault else float(0.01 + rng.uniform(-0.002, 0.002))
        cpu = 0.92 if is_fault else float(0.35 + rng.uniform(-0.02, 0.02))
        rows.append(
            {
                "service_id": "checkoutservice",
                "window_start": start,
                "window_end": end,
                "latency_mean": latency,
                "error_rate": err_rate,
                "cpu_usage_mean": cpu,
                "missing_logs": 0,
                **({"label": int(is_fault)} if include_labels else {}),
                **({"fault_onset_time": onset_ts} if include_labels else {}),
            }
        )

    return pd.DataFrame(rows)


def test_baseline_zscore_detects_injected_spike_and_preserves_context() -> None:
    df = _make_synthetic_telemetry(n_windows=20, anomaly_indices={15, 16})
    result = detect_anomalies(
        df,
        config={
            "detector": "baseline_zscore",
            "train_fraction": 0.6,
            "detector_params": {"zscore_threshold": 3.0},
        },
    )

    assert result["status"] == "completed"
    assert result["detector_name"] == "baseline_zscore"
    assert result["evaluation"] is None
    assert result["summary"]["total_windows"] == 40
    assert result["summary"]["anomaly_count"] == 2
    assert result["summary"]["services_affected"] == ["checkoutservice"]
    assert "missing_logs" not in result["summary"]["feature_columns_used"]

    for anom in result["anomalies"]:
        assert anom["service_id"] == "checkoutservice"
        assert anom["is_anomaly"] is True
        assert anom["anomaly_score"] >= 3.0
        assert anom["feature_context"]["latency_mean"] == pytest.approx(250.0)
        assert anom["missing_features"] == []


def test_isolation_forest_detects_anomalies_without_future_leakage() -> None:
    df_a = _make_synthetic_telemetry(n_windows=30, anomaly_indices={24, 25})
    df_b = df_a.copy()
    # Inject a huge extreme outlier only in the eval slice of df_b
    eval_mask = df_b["window_start"] >= pd.Timestamp("2025-01-01T00:24:00Z")
    df_b.loc[eval_mask & (df_b["service_id"] == "checkoutservice"), "latency_mean"] = 50000.0

    cfg = {
        "detector": "isolation_forest",
        "train_fraction": 0.6,
        "detector_params": {"n_estimators": 100, "contamination": 0.05, "random_state": 42},
    }
    res_a = detect_anomalies(df_a, config=cfg)
    res_b = detect_anomalies(df_b, config=cfg)

    assert res_a["status"] == "completed"
    assert res_a["summary"]["anomaly_count"] >= 2
    affected_starts = {a["start_time"] for a in res_a["anomalies"] if a["service_id"] == "checkoutservice"}
    assert "2025-01-01T00:24:00+00:00" in affected_starts
    assert "2025-01-01T00:25:00+00:00" in affected_starts

    # Training slice scores must be identical because eval rows never enter fit().
    train_scores_a = [w["anomaly_score"] for w in res_a["window_scores"] if w["split"] == "train"]
    train_scores_b = [w["anomaly_score"] for w in res_b["window_scores"] if w["split"] == "train"]
    assert train_scores_a == pytest.approx(train_scores_b)


def test_missing_values_are_not_silently_zeroed_and_all_nan_rows_are_skipped() -> None:
    df = _make_synthetic_telemetry(n_windows=25, anomaly_indices={22})
    # Partial missingness on anomalous row 22 for checkoutservice
    mask_partial = (df["service_id"] == "checkoutservice") & (
        df["window_start"] == datetime(2025, 1, 1, 0, 22, tzinfo=timezone.utc)
    )
    df.loc[mask_partial, "cpu_usage_mean"] = np.nan

    # Full missingness on normal row 23 for frontend
    mask_full = (df["service_id"] == "frontend") & (
        df["window_start"] == datetime(2025, 1, 1, 0, 23, tzinfo=timezone.utc)
    )
    df.loc[mask_full, ["latency_mean", "error_rate", "cpu_usage_mean"]] = np.nan

    for detector in ("baseline_zscore", "isolation_forest"):
        res = detect_anomalies(
            df,
            config={
                "detector": detector,
                "train_fraction": 0.6,
                "detector_params": {"contamination": 0.05, "random_state": 42},
            },
        )
        assert res["summary"]["skipped_missing_rows"] == 1
        assert any("could not be scored" in w for w in res["warnings"])

        # Partial NaN preserved as None and listed in missing_features
        anom_22 = [
            a
            for a in res["anomalies"]
            if a["service_id"] == "checkoutservice"
            and a["start_time"] == "2025-01-01T00:22:00+00:00"
        ]
        assert len(anom_22) == 1
        assert anom_22[0]["feature_context"]["cpu_usage_mean"] is None
        assert anom_22[0]["missing_features"] == ["cpu_usage_mean"]

        # Full-NaN row must not be marked anomalous
        full_nan_ws = [
            w
            for w in res["window_scores"]
            if w["service_id"] == "frontend"
            and w["start_time"] == "2025-01-01T00:23:00+00:00"
        ]
        assert len(full_nan_ws) == 1
        assert full_nan_ws[0]["is_anomaly"] is False


def test_baseline_handles_zero_variance_training_feature() -> None:
    base = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    rows = []
    for i in range(10):
        rows.append(
            {
                "service_id": "paymentservice",
                "window_start": base + timedelta(minutes=i),
                "error_count": 8 if i == 8 else 0,
            }
        )
    df = pd.DataFrame(rows)
    res = detect_anomalies(df, config={"detector": "baseline_zscore", "train_fraction": 0.6})

    assert res["status"] == "completed"
    assert res["summary"]["anomaly_count"] == 1
    assert res["anomalies"][0]["start_time"] == "2025-01-01T00:08:00+00:00"
    assert any("Zero-variance baseline" in w for w in res["warnings"])


def test_evaluation_metrics_computed_on_eval_split_with_onset_delay() -> None:
    # 20 windows total, train_fraction=0.6 -> first 12 windows train, last 8 windows (12..19) eval.
    # Fault onset at minute 14, but anomaly signature starts at minute 15 -> delay = 60s.
    df = _make_synthetic_telemetry(
        n_windows=20,
        anomaly_indices={15, 16},
        include_labels=True,
        fault_onset_index=14,
    )
    res = detect_anomalies(
        df,
        config={
            "detector": "baseline_zscore",
            "train_fraction": 0.6,
            "detector_params": {"zscore_threshold": 3.0},
        },
    )

    ev = res["evaluation"]
    assert ev is not None
    assert ev["eval_split"] == "eval"
    assert ev["support_total"] == 16  # 8 eval windows * 2 services
    assert ev["support_positive"] == 2
    assert ev["support_negative"] == 14
    assert ev["precision"] == pytest.approx(1.0)
    assert ev["recall"] == pytest.approx(1.0)
    assert ev["f1_score"] == pytest.approx(1.0)
    assert ev["false_positive_rate"] == pytest.approx(0.0)
    assert ev["detection_delay_seconds"] == pytest.approx(60.0)


def test_evaluation_skipped_when_labels_contain_nan() -> None:
    df = _make_synthetic_telemetry(n_windows=12, anomaly_indices={10}, include_labels=True)
    df.loc[df.index[-1], "label"] = np.nan

    res = detect_anomalies(df, config={"detector": "baseline_zscore", "train_fraction": 0.6})
    assert res["evaluation"] is None
    assert any("evaluation skipped" in w for w in res["warnings"])


def test_empty_dataframe_and_error_validation() -> None:
    empty_df = pd.DataFrame(columns=["service_id", "window_start", "latency_mean"])
    res = detect_anomalies(empty_df, config={"detector": "baseline_zscore"})
    assert res["status"] == "completed"
    assert res["summary"]["total_windows"] == 0
    assert res["anomalies"] == []

    with pytest.raises(ValueError, match="Unsupported detector"):
        detect_anomalies(empty_df, config={"detector": "invalid_model"})

    with pytest.raises(ValueError, match="missing required column"):
        detect_anomalies(pd.DataFrame({"latency_mean": [1.0]}))

    bad_df = pd.DataFrame(
        {
            "service_id": ["svc-a"],
            "window_start": ["2025-01-01T00:00:00Z"],
            "not_a_number": ["abc"],
        }
    )
    with pytest.raises(ValueError, match="No numeric feature columns"):
        detect_anomalies(bad_df)


def test_baseline_relative_std_floor_prevents_low_jitter_false_positives() -> None:
    base = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    rng = np.random.default_rng(9)
    rows = []
    for i in range(14):
        # Train (0..8): ~43.7M bytes with tiny 2KB jitter.
        # Eval normal (9..11): +0.3% memory jitter (~43.83M) -> should NOT trigger.
        # Eval leak (12..13): +25% memory spike (~54.6M) -> SHOULD trigger.
        if i in {12, 13}:
            mem = 54_600_000.0
        elif i in {9, 10, 11}:
            mem = 43_830_000.0
        else:
            mem = float(43_690_000.0 + rng.uniform(-2000.0, 2000.0))
        rows.append(
            {
                "service_id": "emailservice",
                "window_start": base + timedelta(minutes=i),
                "metric_mem_mean": mem,
            }
        )

    res = detect_anomalies(
        pd.DataFrame(rows),
        config={"detector": "baseline_zscore", "train_fraction": 0.6},
    )
    flagged_times = [a["start_time"] for a in res["anomalies"]]
    assert flagged_times == [
        "2025-01-01T00:12:00+00:00",
        "2025-01-01T00:13:00+00:00",
    ]


def test_isolation_forest_per_service_scaling_detects_low_latency_service_spike() -> None:
    base = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    rng = np.random.default_rng(21)
    rows = []
    for i in range(25):
        start = base + timedelta(minutes=i)
        # checkoutservice has normal latency ~800ms
        rows.append(
            {
                "service_id": "checkoutservice",
                "window_start": start,
                "metric_latency_90_mean": float(0.80 + rng.uniform(-0.04, 0.04)),
                "metric_cpu_mean": float(0.50 + rng.uniform(-0.03, 0.03)),
            }
        )
        # emailservice has normal latency ~4.6ms, spiking to 210ms at windows 22..24
        is_fault = i >= 22
        rows.append(
            {
                "service_id": "emailservice",
                "window_start": start,
                "metric_latency_90_mean": 0.21 if is_fault else float(0.0046 + rng.uniform(-0.0002, 0.0002)),
                "metric_cpu_mean": float(0.28 + rng.uniform(-0.01, 0.01)),
            }
        )

    res_per_svc = detect_anomalies(
        pd.DataFrame(rows),
        config={
            "detector": "isolation_forest",
            "train_fraction": 0.6,
            "detector_params": {"contamination": 0.05, "random_state": 42, "per_service_scaling": True},
        },
    )
    fault_starts = {
        "2025-01-01T00:22:00+00:00",
        "2025-01-01T00:23:00+00:00",
        "2025-01-01T00:24:00+00:00",
    }
    email_fault_scores = [
        w["anomaly_score"]
        for w in res_per_svc["window_scores"]
        if w["service_id"] == "emailservice" and w["start_time"] in fault_starts
    ]
    email_normal_scores = [
        w["anomaly_score"]
        for w in res_per_svc["window_scores"]
        if w["service_id"] == "emailservice" and w["start_time"] not in fault_starts
    ]
    email_anoms = {
        a["start_time"] for a in res_per_svc["anomalies"] if a["service_id"] == "emailservice"
    }
    assert len(email_anoms & fault_starts) >= 1
    assert np.mean(email_fault_scores) > np.mean(email_normal_scores)

    # Per-service scaling isolates emailservice's 45x latency spike more strongly than global scaling
    res_global = detect_anomalies(
        pd.DataFrame(rows),
        config={
            "detector": "isolation_forest",
            "train_fraction": 0.6,
            "detector_params": {"contamination": 0.05, "random_state": 42, "per_service_scaling": False},
        },
    )
    global_fault_scores = [
        w["anomaly_score"]
        for w in res_global["window_scores"]
        if w["service_id"] == "emailservice" and w["start_time"] in fault_starts
    ]
    assert np.mean(email_fault_scores) > np.mean(global_fault_scores)
