"""Unit and integration tests for Member 2 preprocessing modules."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pipeline.anomaly_detection import detect_anomalies
from pipeline.common.contracts import validate_preprocessed_bundle
from pipeline.ingestion import load_case, load_dataset
from pipeline.preprocessing import (
    DEFAULT_SERVICE_ALIASES,
    parse_unix_timestamps_to_utc,
    preprocess_logs,
    preprocess_metrics,
    preprocess_telemetry,
    preprocess_traces,
)
from pipeline.rca import rank_root_causes


REPO_ROOT = Path(__file__).resolve().parents[2]
RE2OB_DIR = REPO_ROOT / "data" / "raw" / "rcaeval" / "RE2-OB"


def _synthetic_metrics_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "time": [1700000040, 1700000050, 1700000100, 1700000110],
            "frontend_cpu": [1.0, 2.0, 3.0, np.nan],
            "frontend_mem": [100.0, 120.0, 140.0, 160.0],
            "frontend-external_workload": [10.0, 12.0, 14.0, 16.0],
            "checkoutservice_latency-50": [0.01, 0.02, 0.03, 0.04],
        }
    )


def _synthetic_logs_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": [1700000045, 1700000045, 1700000050, 1700000105],
            "container_name": ["frontend", "frontend", "checkoutservice", "frontend"],
            "message": [
                "request started",
                "request started",
                "warning: retrying downstream call",
                "failed to process order: timeout error",
            ],
        }
    )


def _synthetic_traces_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            # Deliberately misleading HH:MM clock values to prove startTimeMillis is used
            "time": ["99:99", "99:99", "00:00", "00:00"],
            "traceID": ["t1", "t1", "t2", "t3"],
            "spanID": ["s1", "s2", "s3", "s4"],
            "serviceName": [
                "frontendservice",
                "checkoutservice",
                "frontendservice",
                "checkoutservice",
            ],
            "methodName": [None, "PlaceOrder", None, "PlaceOrder"],
            "operationName": ["frontend", "PlaceOrder", "frontend", "PlaceOrder"],
            "parentSpanID": [None, "s1", None, "s3"],
            "startTimeMillis": [
                1700000041200,  # 2023-11-14T22:14:01.200Z -> window 22:14:00
                1700000045500,  # 2023-11-14T22:14:05.500Z -> window 22:14:00
                1700000102000,  # 2023-11-14T22:15:02.000Z -> window 22:15:00
                1700000103000,  # 2023-11-14T22:15:03.000Z -> window 22:15:00
            ],
            "startTime": [
                1700000041200000,
                1700000045500000,
                1700000102000000,
                1700000103000000,
            ],
            "duration": [500, 1200, 700, 2500],
            "statusCode": [None, 0, None, 14],
        }
    )


def _make_loader_bundle(
    *,
    case_id: str = "re2ob_checkoutservice_cpu_99",
    metrics_df: pd.DataFrame | None = None,
    logs_df: pd.DataFrame | None = None,
    traces_df: pd.DataFrame | None = None,
    include_logs: bool = True,
    include_traces: bool = True,
) -> dict:
    return {
        "dataset_id": "SYNTHETIC-TEST",
        "dataset_path": "/tmp/synthetic",
        "case_ids": [case_id],
        "cases": {
            case_id: {
                "case_id": case_id,
                "case_path": f"/tmp/synthetic/{case_id}",
                "telemetry": {
                    "metrics": metrics_df if metrics_df is not None else _synthetic_metrics_df(),
                    "logs": (logs_df if logs_df is not None else _synthetic_logs_df()) if include_logs else None,
                    "traces": (traces_df if traces_df is not None else _synthetic_traces_df()) if include_traces else None,
                },
                "metadata": {"case_id": case_id},
                "validation": {"is_valid": True},
            }
        },
        "ground_truth": {
            case_id: {
                "inject_time": 1700000080,
                "root_cause_service": "checkoutservice",
                "fault_type": "cpu",
                "repetition": 99,
                "root_cause_text": "synthetic root cause text",
                "label_source": "inject_time.txt + directory_name",
            }
        },
        "validation_summary": {"is_valid": True},
    }


def test_metrics_timestamp_conversion_wide_to_long_and_missing_preservation() -> None:
    df = pd.DataFrame(
        {
            "time": [1700000040, 1700000050, 1700000100, "bad_ts"],
            "frontend_cpu": [1.0, np.nan, np.nan, 5.0],
            "frontend_custom-metric": [10.0, 20.0, "bad_num", 40.0],
            "noseparator": [1.0, 2.0, 3.0, 4.0],
        }
    )

    res = preprocess_metrics(df, config={"window_seconds": 60}, alias_map=DEFAULT_SERVICE_ALIASES)

    assert res.available is True
    assert res.parse_errors == 2  # 1 bad_ts + 1 bad_num
    assert res.unparsed_columns == ["noseparator"]
    assert set(res.long_df.columns) >= {
        "timestamp",
        "window_start",
        "window_end",
        "raw_service_name",
        "service_id",
        "metric_name",
        "metric_value",
    }
    assert res.long_df["timestamp"].dt.tz is not None
    assert str(res.long_df["timestamp"].dt.tz) == "UTC"
    assert pd.Timestamp(res.long_df["timestamp"].iloc[0]) == pd.Timestamp(1700000040, unit="s", tz="UTC")
    assert set(res.long_df["metric_name"].unique()) == {"cpu", "custom-metric"}

    # In the second window (1700000100 -> 2023-11-14 22:15:00Z), frontend_cpu is NaN -> must stay NaN, NOT 0
    win2 = res.aggregated_df.sort_values("window_start").iloc[1]
    assert np.isnan(win2["metric_cpu_mean"])
    assert np.isnan(win2["metric_cpu_max"])
    assert np.isnan(win2["metric_cpu_min"])
    assert np.isnan(win2["metric_custom_metric_mean"])


def test_logs_timestamp_aggregation_and_duplicate_handling() -> None:
    logs_df = _synthetic_logs_df()

    # Default behavior: retain duplicate rows (e.g. multiple events in same 1-second bucket)
    res_keep = preprocess_logs(logs_df, config={"window_seconds": 60}, alias_map=DEFAULT_SERVICE_ALIASES)
    assert res_keep.available is True
    assert res_keep.duplicate_count == 1
    assert res_keep.duplicates_removed == 0
    assert str(res_keep.cleaned_df["timestamp"].dt.tz) == "UTC"

    fe_win1 = res_keep.aggregated_df[
        (res_keep.aggregated_df["service_id"] == "frontend")
        & (res_keep.aggregated_df["window_start"] == pd.Timestamp(1700000040, unit="s", tz="UTC"))
    ]
    assert len(fe_win1) == 1
    assert fe_win1["log_count"].iloc[0] == 2.0

    # Configurable deduplication: removes exact duplicates and reports count
    res_dedup = preprocess_logs(
        logs_df,
        config={"window_seconds": 60, "deduplicate_logs": True},
        alias_map=DEFAULT_SERVICE_ALIASES,
    )
    assert res_dedup.duplicate_count == 1
    assert res_dedup.duplicates_removed == 1
    fe_win1_dedup = res_dedup.aggregated_df[
        (res_dedup.aggregated_df["service_id"] == "frontend")
        & (res_dedup.aggregated_df["window_start"] == pd.Timestamp(1700000040, unit="s", tz="UTC"))
    ]
    assert fe_win1_dedup["log_count"].iloc[0] == 1.0

    # Keyword counts on warning/error messages + explicit severity caveat in notes
    co_win1 = res_keep.aggregated_df[res_keep.aggregated_df["service_id"] == "checkoutservice"]
    assert co_win1["log_warning_keyword_count"].iloc[0] == 1.0
    assert co_win1["log_error_keyword_count"].iloc[0] == 0.0

    fe_win2 = res_keep.aggregated_df[
        (res_keep.aggregated_df["service_id"] == "frontend")
        & (res_keep.aggregated_df["window_start"] == pd.Timestamp(1700000100, unit="s", tz="UTC"))
    ]
    assert fe_win2["log_error_keyword_count"].iloc[0] == 1.0
    assert any("do not represent verified log severity" in n for n in res_keep.notes)


def test_traces_uses_start_time_millis_and_handles_nulls_safely() -> None:
    traces_df = _synthetic_traces_df()
    res = preprocess_traces(traces_df, config={"window_seconds": 60}, alias_map=DEFAULT_SERVICE_ALIASES)

    assert res.available is True
    assert len(res.cleaned_df) == 4  # Root spans with null parentSpanID retained
    assert res.cleaned_df["parentSpanID"].isna().sum() == 2
    assert res.cleaned_df["methodName"].isna().sum() == 2

    # Verify startTimeMillis (not HH:MM 'time') determines UTC window
    expected_w1 = pd.Timestamp("2023-11-14T22:14:00Z")
    expected_w2 = pd.Timestamp("2023-11-14T22:15:00Z")
    assert set(res.aggregated_df["window_start"].unique()) == {expected_w1, expected_w2}

    # frontendservice normalized to frontend; all statusCode are null -> error count must remain NaN
    fe_rows = res.aggregated_df[res.aggregated_df["service_id"] == "frontend"]
    assert len(fe_rows) == 2
    assert fe_rows["trace_error_status_count"].isna().all()
    assert fe_rows["trace_duration_mean"].tolist() == pytest.approx([500.0, 700.0])

    # checkoutservice has statusCode=0 in w1 (0 errors) and statusCode=14 in w2 (1 error)
    co_w1 = res.aggregated_df[
        (res.aggregated_df["service_id"] == "checkoutservice")
        & (res.aggregated_df["window_start"] == expected_w1)
    ]
    co_w2 = res.aggregated_df[
        (res.aggregated_df["service_id"] == "checkoutservice")
        & (res.aggregated_df["window_start"] == expected_w2)
    ]
    assert co_w1["trace_error_status_count"].iloc[0] == 0.0
    assert co_w2["trace_error_status_count"].iloc[0] == 1.0
    assert any("raw source units" in n for n in res.notes)


def test_service_alias_normalization_and_override() -> None:
    bundle = _make_loader_bundle()

    default_res = preprocess_telemetry(bundle)
    services_default = default_res["metadata"]["service_ids"]
    assert "frontend" in services_default
    assert "frontendservice" not in services_default
    assert "frontend-external" in services_default  # Unrelated service must not be merged

    # Override alias mapping via config
    override_res = preprocess_telemetry(
        bundle,
        config={"service_aliases": {"frontendservice": "edge-gateway"}},
    )
    services_override = override_res["metadata"]["service_ids"]
    assert "edge-gateway" in services_override
    assert "frontend" in services_override

    # Preserves original service names in aligned_df provenance column
    raw_names = set()
    for val in default_res["aligned_df"]["raw_service_names"].dropna():
        raw_names.update(val.split(","))
    assert "frontendservice" in raw_names
    assert "frontend" in raw_names


def test_configurable_window_size_and_alignment_no_artificial_windows() -> None:
    # Two disjoint timestamps separated by 120s (no telemetry in middle window)
    metrics_df = pd.DataFrame(
        {
            "time": [1700000040, 1700000160],
            "frontend_cpu": [1.0, 2.0],
        }
    )
    logs_df = pd.DataFrame(
        {
            "timestamp": [1700000045],
            "container_name": ["checkoutservice"],
            "message": ["hello"],
        }
    )
    bundle = _make_loader_bundle(metrics_df=metrics_df, logs_df=logs_df, include_traces=False)

    res_30 = preprocess_telemetry(bundle, config={"window_seconds": 30})
    fdf_30 = res_30["feature_df"]
    assert res_30["metadata"]["window_seconds"] == 30
    assert (fdf_30["window_end"] - fdf_30["window_start"] == pd.to_timedelta(30, unit="s")).all()
    # Only observed (service, window) combinations exist: 2 for frontend, 1 for checkoutservice
    assert len(fdf_30) == 3

    res_120 = preprocess_telemetry(bundle, config={"window_seconds": 120})
    assert res_120["metadata"]["window_seconds"] == 120
    assert (res_120["feature_df"]["window_end"] - res_120["feature_df"]["window_start"] == pd.to_timedelta(120, unit="s")).all()


def test_missing_telemetry_signals_and_quality_report() -> None:
    # Out-of-order metrics + missing logs + missing traces
    metrics_df = pd.DataFrame(
        {
            "time": [1700000100, 1700000040],
            "frontend_cpu": [2.0, 1.0],
        }
    )
    bundle = _make_loader_bundle(
        metrics_df=metrics_df,
        include_logs=False,
        include_traces=False,
    )

    result = preprocess_telemetry(bundle)
    validate_preprocessed_bundle(result)

    qr = result["quality_report"]
    assert qr["unavailable_signals"] == ["logs", "traces"]
    assert qr["out_of_order_count"] == 1
    assert qr["parse_errors"] == 0
    assert qr["missingness"]["logs"] == 1.0
    assert qr["missingness"]["traces"] == 1.0
    assert qr["missingness"]["metrics"] == 0.0

    fdf = result["feature_df"]
    assert (fdf["missing_logs"] == 1).all()
    assert (fdf["missing_traces"] == 1).all()
    assert (fdf["missing_metrics"] == 0).all()


def test_ground_truth_isolation_and_contract_validation() -> None:
    bundle_a = _make_loader_bundle()
    bundle_b = _make_loader_bundle()
    bundle_b["ground_truth"]["re2ob_checkoutservice_cpu_99"]["root_cause_service"] = "redis"
    bundle_b["ground_truth"]["re2ob_checkoutservice_cpu_99"]["fault_type"] = "socket"
    bundle_b["ground_truth"]["re2ob_checkoutservice_cpu_99"]["inject_time"] = 1700000050

    res_a = preprocess_telemetry(bundle_a)
    res_b = preprocess_telemetry(bundle_b)
    validate_preprocessed_bundle(res_a)
    validate_preprocessed_bundle(res_b)

    gt_forbidden = {
        "inject_time",
        "root_cause_service",
        "fault_type",
        "repetition",
        "root_cause_text",
        "label_source",
        "label",
        "is_anomaly",
        "fault_onset_time",
    }
    assert gt_forbidden.isdisjoint(set(res_a["feature_df"].columns))
    assert gt_forbidden.isdisjoint(set(res_a["aligned_df"].columns))
    pd.testing.assert_frame_equal(res_a["feature_df"], res_b["feature_df"])
    assert res_a["metadata"]["ground_truth_isolated"] is True
    assert res_a["metadata"]["ground_truth"]["re2ob_checkoutservice_cpu_99"]["root_cause_service"] == "checkoutservice"


def test_compatibility_with_member1_loader_and_invalid_inputs(tmp_path: Path) -> None:
    case_dir = tmp_path / "re2ob_checkoutservice_cpu_77"
    case_dir.mkdir(parents=True)
    _synthetic_metrics_df().to_parquet(case_dir / "metrics.parquet", index=False)
    _synthetic_logs_df().to_parquet(case_dir / "logs.parquet", index=False)
    _synthetic_traces_df().to_parquet(case_dir / "traces.parquet", index=False)
    (case_dir / "inject_time.txt").write_text("1700000080", encoding="utf-8")

    raw_loaded = load_dataset(str(case_dir))
    preprocessed = preprocess_telemetry(raw_loaded)
    validate_preprocessed_bundle(preprocessed)

    fdf = preprocessed["feature_df"]
    assert not fdf.duplicated(subset=["service_id", "window_start", "window_end"]).any()

    # Invalid input checks
    with pytest.raises(TypeError):
        preprocess_telemetry(None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unrecognized"):
        preprocess_telemetry({"foo": "bar"})
    with pytest.raises(ValueError, match="non-empty"):
        preprocess_telemetry({"cases": {}})
    with pytest.raises(ValueError, match="not found"):
        preprocess_telemetry(raw_loaded, config={"case_id": "missing_case"})
    with pytest.raises(ValueError, match="positive"):
        preprocess_telemetry(raw_loaded, config={"window_seconds": 0})
    with pytest.raises(ValueError, match="missing required timestamp column"):
        preprocess_metrics(pd.DataFrame({"frontend_cpu": [1.0]}))


@pytest.mark.skipif(not RE2OB_DIR.is_dir(), reason="Local RE2-OB dataset not downloaded.")
def test_re2ob_real_dataset_end_to_end_integration() -> None:
    raw = load_dataset("RE2-OB")
    bundle = preprocess_telemetry(raw)
    validate_preprocessed_bundle(bundle)

    fdf = bundle["feature_df"]
    qr = bundle["quality_report"]

    assert not fdf.empty
    assert not fdf.duplicated(subset=["service_id", "window_start", "window_end"]).any()
    assert qr["parse_errors"] == 0
    assert qr["duplicate_count"] > 0  # RE2-OB logs contain repeated events within 1s buckets
    assert bundle["metadata"]["duplicates_removed"] == 0
    assert "frontend" in bundle["metadata"]["service_ids"]
    assert "frontendservice" not in bundle["metadata"]["service_ids"]
    assert "frontend-external" in bundle["metadata"]["service_ids"]

    # Ground truth stays completely out of feature_df
    for gt_col in ("inject_time", "root_cause_service", "fault_type", "label", "is_anomaly"):
        assert gt_col not in fdf.columns

    # Verify Member 3 -> Member 4 compatibility on a single RE2-OB case
    single_case = preprocess_telemetry(
        raw, config={"case_id": "re2ob_productcatalogservice_loss_1"}
    )
    validate_preprocessed_bundle(single_case)
    det_res = detect_anomalies(single_case["feature_df"])
    assert det_res["status"] == "completed"
    rca_res = rank_root_causes(det_res, single_case)
    assert rca_res["summary"]["hypotheses_generated"] == det_res["summary"]["anomaly_count"]



def test_raw_dataset_bundle_with_metadata_none_and_load_case_input(tmp_path: Path) -> None:
    # 1. RawDatasetBundle with explicit metadata=None must not raise AttributeError
    raw_bundle = {
        "dataset_id": "SYNTHETIC-RAW-NONE-META",
        "tables": {
            "metrics": _synthetic_metrics_df(),
            "logs": None,
            "traces": None,
        },
        "metadata": None,
    }
    res_raw = preprocess_telemetry(raw_bundle)
    validate_preprocessed_bundle(res_raw)
    assert res_raw["metadata"]["dataset_id"] == "SYNTHETIC-RAW-NONE-META"
    assert res_raw["metadata"]["processed_case_ids"] == ["SYNTHETIC-RAW-NONE-META"]

    # 2. Single-case load_case() output dict
    case_dir = tmp_path / "re2ob_checkoutservice_cpu_88"
    case_dir.mkdir(parents=True)
    _synthetic_metrics_df().to_parquet(case_dir / "metrics.parquet", index=False)
    _synthetic_logs_df().to_parquet(case_dir / "logs.parquet", index=False)
    (case_dir / "inject_time.txt").write_text("1700000080", encoding="utf-8")

    single_case = load_case(case_dir)
    res_single = preprocess_telemetry(single_case)
    validate_preprocessed_bundle(res_single)
    assert res_single["metadata"]["processed_case_ids"] == ["re2ob_checkoutservice_cpu_88"]
    assert res_single["metadata"]["ground_truth"]["root_cause_service"] == "checkoutservice"
    assert "root_cause_service" not in res_single["feature_df"].columns


def test_multi_case_selection_overlap_error_and_ground_truth_scoping() -> None:
    m1 = pd.DataFrame({"time": [1700000040], "frontend_cpu": [1.0]})
    m2 = pd.DataFrame({"time": [1700000040], "frontend_cpu": [2.0]})
    m3 = pd.DataFrame({"time": [1700000220], "frontend_cpu": [3.0]})

    multi_bundle = {
        "dataset_id": "SYNTHETIC-MULTI",
        "case_ids": ["case_1", "case_2", "case_3"],
        "cases": {
            "case_1": {"case_id": "case_1", "telemetry": {"metrics": m1, "logs": None, "traces": None}},
            "case_2": {"case_id": "case_2", "telemetry": {"metrics": m2, "logs": None, "traces": None}},
            "case_3": {"case_id": "case_3", "telemetry": {"metrics": m3, "logs": None, "traces": None}},
        },
        "ground_truth": {
            "case_1": {"root_cause_service": "frontend", "fault_type": "cpu"},
            "case_2": {"root_cause_service": "redis", "fault_type": "socket"},
            # case_3 intentionally has no ground-truth entry
        },
    }

    # Overlapping windows across case_1 and case_2 raise ValueError when processed together
    with pytest.raises(ValueError, match="Overlapping"):
        preprocess_telemetry(multi_bundle)

    # Selecting case_1 scopes metadata['ground_truth'] strictly to case_1
    res_c1 = preprocess_telemetry(multi_bundle, config={"case_id": "case_1"})
    validate_preprocessed_bundle(res_c1)
    assert res_c1["metadata"]["processed_case_ids"] == ["case_1"]
    assert res_c1["metadata"]["ground_truth"] == {
        "case_1": {"root_cause_service": "frontend", "fault_type": "cpu"}
    }
    assert "case_2" not in res_c1["metadata"]["ground_truth"]

    # Selecting case_3 (which has no ground-truth entry) returns None rather than exposing case_1/case_2
    res_c3 = preprocess_telemetry(multi_bundle, config={"case_id": "case_3"})
    assert res_c3["metadata"]["ground_truth"] is None

    # Disjoint cases processed together retain all cases' ground truth
    disjoint_bundle = {
        "dataset_id": "SYNTHETIC-DISJOINT",
        "case_ids": ["case_1", "case_3"],
        "cases": {
            "case_1": multi_bundle["cases"]["case_1"],
            "case_3": multi_bundle["cases"]["case_3"],
        },
        "ground_truth": multi_bundle["ground_truth"],
    }
    res_all = preprocess_telemetry(disjoint_bundle)
    assert set(res_all["metadata"]["processed_case_ids"]) == {"case_1", "case_3"}
    assert set(res_all["metadata"]["ground_truth"].keys()) == {"case_1", "case_2"}
    assert "root_cause_service" not in res_all["feature_df"].columns
    assert "root_cause_service" not in res_all["aligned_df"].columns


def test_metric_aggregations_empty_unsupported_all_nan_and_custom() -> None:
    df = pd.DataFrame(
        {
            "time": [1700000040, 1700000050, 1700000100],
            "frontend_cpu": [1.0, 3.0, np.nan],
        }
    )

    with pytest.raises(ValueError, match="at least one supported aggregation"):
        preprocess_metrics(df, config={"metric_aggregations": {"cpu": ()}})

    for bad_agg in ("sum", "count", "unknown_agg"):
        with pytest.raises(ValueError, match="Unsupported metric aggregation"):
            preprocess_metrics(df, config={"metric_aggregations": {"cpu": (bad_agg,)}})

    # Custom valid NaN-preserving aggregations (median, std) + all-NaN window preservation
    res = preprocess_metrics(
        df,
        config={"metric_aggregations": {"cpu": ("median", "std")}},
    )
    agg = res.aggregated_df.sort_values("window_start").reset_index(drop=True)
    assert agg.loc[0, "metric_cpu_median"] == pytest.approx(2.0)
    assert agg.loc[0, "metric_cpu_std"] == pytest.approx(np.std([1.0, 3.0], ddof=1))
    assert np.isnan(agg.loc[1, "metric_cpu_median"])
    assert np.isnan(agg.loc[1, "metric_cpu_std"])

    # All-NaN metric table across entire dataset preserves NaN and marks missing_metrics=1
    all_nan_bundle = _make_loader_bundle(
        metrics_df=pd.DataFrame({"time": [1700000040, 1700000050], "frontend_cpu": [np.nan, np.nan]}),
        include_logs=False,
        include_traces=False,
    )
    res_nan = preprocess_telemetry(all_nan_bundle)
    assert np.isnan(res_nan["feature_df"]["metric_cpu_mean"].iloc[0])
    assert res_nan["feature_df"]["missing_metrics"].iloc[0] == 1


def test_boolean_and_malformed_timestamps_rejected_as_parse_errors() -> None:
    # Pure boolean Series
    bool_ts = pd.Series([True, False, True])
    parsed_b, err_b, null_b, ooo_b = parse_unix_timestamps_to_utc(bool_ts, unit="s")
    assert parsed_b.isna().all()
    assert err_b == 3
    assert null_b == 0
    assert ooo_b == 0

    # Mixed object Series containing Python bools + valid timestamp + malformed string
    mixed_ts = pd.Series([1700000040, True, False, "not_a_ts", None], dtype=object)
    parsed_m, err_m, null_m, _ = parse_unix_timestamps_to_utc(mixed_ts, unit="s")
    assert parsed_m.iloc[0] == pd.Timestamp(1700000040, unit="s", tz="UTC")
    assert parsed_m.iloc[1:].isna().all()
    assert err_m == 3  # True, False, "not_a_ts"
    assert null_m == 1

    # Verify via preprocess_metrics as well
    res_m = preprocess_metrics(
        pd.DataFrame(
            {
                "time": pd.Series([True, False, 1700000040], dtype=object),
                "frontend_cpu": [1.0, 2.0, 3.0],
            }
        )
    )
    assert res_m.parse_errors == 2
    assert len(res_m.aggregated_df) == 1
    assert res_m.aggregated_df["metric_cpu_mean"].iloc[0] == pytest.approx(3.0)


def test_traces_start_time_fallback_invalid_status_and_dedup_auditing() -> None:
    # 1. Missing startTimeMillis falls back to startTime (microseconds) without mislabeling
    fallback_traces = pd.DataFrame(
        {
            "time": ["00:00", "00:00"],
            "traceID": ["t1", "t2"],
            "spanID": ["s1", "s2"],
            "serviceName": ["frontendservice", "checkoutservice"],
            "startTime": [1700000041200000, 1700000102000000],
            "duration": [500, "bad_dur"],
            "statusCode": ["OK", "ERROR"],
        }
    )
    res_fb = preprocess_traces(fallback_traces, alias_map=DEFAULT_SERVICE_ALIASES)
    assert res_fb.available is True
    assert res_fb.parse_errors == 1  # bad_dur
    assert res_fb.cleaned_df["startTimeMillis"].isna().all()
    assert res_fb.cleaned_df["startTime"].notna().all()
    assert any("falling back to 'startTime' (microseconds)" in n for n in res_fb.notes)

    expected_w1 = pd.Timestamp("2023-11-14T22:14:00Z")
    expected_w2 = pd.Timestamp("2023-11-14T22:15:00Z")
    fe_row = res_fb.aggregated_df[res_fb.aggregated_df["service_id"] == "frontend"].iloc[0]
    co_row = res_fb.aggregated_df[res_fb.aggregated_df["service_id"] == "checkoutservice"].iloc[0]
    assert fe_row["window_start"] == expected_w1
    assert fe_row["trace_error_status_count"] == 0.0
    assert co_row["window_start"] == expected_w2
    assert co_row["trace_error_status_count"] == 1.0
    assert np.isnan(co_row["trace_duration_mean"])

    # 2. Missing both startTimeMillis and startTime raises ValueError
    with pytest.raises(ValueError, match="startTimeMillis"):
        preprocess_traces(fallback_traces.drop(columns=["startTime"]))

    # 3. Infinite / bool / uninterpretable statusCodes must NOT become valid error statuses
    invalid_status_traces = pd.DataFrame(
        {
            "traceID": ["t1", "t2", "t3", "t4"],
            "spanID": ["s1", "s2", "s3", "s4"],
            "serviceName": ["svc-a", "svc-a", "svc-b", "svc-b"],
            "startTimeMillis": [1700000045000, 1700000044000, 1700000046000, 1700000046000],
            "duration": [100, 200, 300, 300],
            "statusCode": pd.Series([np.inf, -np.inf, True, "BOGUS"], dtype=object),
        }
    )
    # Duplicate row on svc-b + out-of-order timestamp on svc-a
    res_inv = preprocess_traces(
        invalid_status_traces,
        config={"deduplicate_traces": True},
    )
    assert res_inv.out_of_order_count == 1
    assert res_inv.duplicate_count == 0
    assert res_inv.parse_errors == 4
    # No span had an interpretable statusCode -> trace_error_status_count must remain NaN
    assert res_inv.aggregated_df["trace_error_status_count"].isna().all()


def test_duplicate_handling_preserves_malformed_and_ooo_audit_counts() -> None:
    # Duplicate malformed and out-of-order rows in logs must still be counted in parse_errors / out_of_order_count
    logs_df = pd.DataFrame(
        {
            "timestamp": [1700000100, 1700000040, 1700000040, "bad_ts", "bad_ts"],
            "container_name": ["svc-a", "svc-a", "svc-a", "svc-a", "svc-a"],
            "message": ["m1", "m2", "m2", "m3", "m3"],
        }
    )
    res_logs = preprocess_logs(logs_df, config={"deduplicate_logs": True})
    assert res_logs.duplicate_count == 2
    assert res_logs.duplicates_removed == 2
    assert res_logs.parse_errors == 2  # both bad_ts rows audited before deduplication
    assert res_logs.out_of_order_count == 1  # 1700000100 -> 1700000040 audited before deduplication

    # Deduplicating metrics and traces
    dup_metrics = pd.DataFrame(
        {
            "time": [1700000100, 1700000040, 1700000040],
            "frontend_cpu": [2.0, 1.0, 1.0],
        }
    )
    res_m = preprocess_metrics(dup_metrics, config={"deduplicate_metrics": True})
    assert res_m.duplicate_count == 1
    assert res_m.duplicates_removed == 1
    assert res_m.out_of_order_count == 1


def test_custom_aliases_replace_defaults_partial_signals_and_metric_collision() -> None:
    # 1. replace_default_service_aliases=True keeps frontendservice unmapped unless explicitly supplied
    bundle = _make_loader_bundle()
    res_no_default = preprocess_telemetry(
        bundle,
        config={"replace_default_service_aliases": True},
    )
    assert "frontendservice" in res_no_default["metadata"]["service_ids"]
    assert "frontend" in res_no_default["metadata"]["service_ids"]

    # 2. Custom alias merging two metric prefixes into one canonical service + metric-name collision
    collision_metrics = pd.DataFrame(
        {
            "time": [1700000040, 1700000050],
            "frontend_cpu-1": [1.0, 3.0],
            "frontend-v2_cpu_1": [5.0, 7.0],
        }
    )
    res_coll = preprocess_metrics(
        collision_metrics,
        alias_map={"frontend-v2": "frontend"},
    )
    assert list(res_coll.aggregated_df["service_id"].unique()) == ["frontend"]
    # Both cpu-1 and cpu_1 must survive without silently overwriting each other
    assert "metric_cpu_1_mean" in res_coll.aggregated_df.columns
    assert "metric_cpu_1_2_mean" in res_coll.aggregated_df.columns
    assert any("collision" in n for n in res_coll.notes)

    # 3. Partial signal unavailability across multiple cases & cell-weighted raw missingness
    c1_metrics = pd.DataFrame({"time": [1700000040], "frontend_cpu": [1.0]})
    c1_logs = pd.DataFrame(
        {"timestamp": [1700000045], "container_name": ["frontend"], "message": ["ok"]}
    )
    c2_metrics = pd.DataFrame(
        {"time": [1700000160, 1700000161], "frontend_cpu": [np.nan, 2.0]}
    )
    partial_bundle = {
        "dataset_id": "SYNTHETIC-PARTIAL",
        "case_ids": ["c1", "c2"],
        "cases": {
            "c1": {"case_id": "c1", "telemetry": {"metrics": c1_metrics, "logs": c1_logs, "traces": None}},
            "c2": {"case_id": "c2", "telemetry": {"metrics": c2_metrics, "logs": None, "traces": None}},
        },
    }
    res_partial = preprocess_telemetry(partial_bundle)
    qr = res_partial["quality_report"]
    # c1 metrics: 0/2 NaNs; c2 metrics: 1/4 NaNs -> weighted raw missingness = 1/6
    assert qr["missingness"]["metrics"] == pytest.approx(1.0 / 6.0, abs=1e-6)
    assert qr["unavailable_signals"] == ["traces"]
    assert any("Signal 'logs' was available in 1/2 processed case(s)." in n for n in qr["notes"])
