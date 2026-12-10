# Member 2 — Data Preprocessing & Feature Extraction

This document describes the preprocessing and feature extraction pipeline implemented in `pipeline/preprocessing/` and `pipeline/features/` for the **AI-Driven Software Failure Detection and Root Cause Analysis System**.

---

## 1. Public Entry Point & Usage

```python
from pipeline.ingestion import load_dataset
from pipeline.preprocessing import preprocess_telemetry
from pipeline.common.contracts import validate_preprocessed_bundle

raw_data = load_dataset("RE2-OB")

# Process all cases (or pass config={"case_id": "re2ob_checkoutservice_cpu_1"} for one case)
bundle = preprocess_telemetry(
    raw_data,
    config={
        "window_seconds": 60,
        "deduplicate_logs": False,
        "service_aliases": {"frontendservice": "frontend"},
    },
)
validate_preprocessed_bundle(bundle)

feature_df = bundle["feature_df"]
quality_report = bundle["quality_report"]
```

---

## 2. Accepted Input Structure

`preprocess_telemetry(raw_data, config=None)` accepts:

1. **Member 1 `load_dataset()` output** (`dict` containing `dataset_id`, `dataset_path`, `case_ids`, `cases`, `ground_truth`, `validation_summary`), where each `cases[case_id]` holds:
   - `case_id`
   - `case_path`
   - `telemetry`: `{"metrics": DataFrame, "logs": DataFrame | None, "traces": DataFrame | None}`
   - `metadata`
   - `validation`
2. **Single-case `load_case()` output** (`dict` containing `case_id`, `telemetry`, `metadata`, optional `ground_truth`).
3. **`RawDatasetBundle` contract** (`dict` containing `dataset_id`, `tables`, `metadata`).

### Configuration Options (`config`)

| Key | Type | Default | Description |
|---|---|---|---|
| `window_seconds` | `int` (or `window_size`) | `60` | Fixed UTC window width in seconds (`> 0`). |
| `case_id` | `str \| None` | `None` | Process only the specified case ID from `raw_data["cases"]`. |
| `service_aliases` | `dict[str, str] \| None` | `{"frontendservice": "frontend"}` | Mapping from raw service/container names to canonical `service_id`. |
| `replace_default_service_aliases` | `bool` | `False` | If `True`, replaces default aliases instead of extending/overriding them. |
| `deduplicate_logs` | `bool` | `False` | Drop exact duplicate log rows when `True`; retain all events when `False`. |
| `deduplicate_metrics` | `bool` | `False` | Drop exact duplicate metric rows when `True`. |
| `deduplicate_traces` | `bool` | `False` | Drop exact duplicate trace rows when `True`. |
| `log_error_keywords` | `list[str] \| str \| None` | Built-in pattern | Custom error keyword list or regex pattern. |
| `log_warning_keywords` | `list[str] \| str \| None` | Built-in pattern | Custom warning keyword list or regex pattern. |
| `metric_aggregations` | `dict[str, tuple[str, ...]] \| None` | `cpu`/`mem`: `(mean, max, min)`; others: `(mean, max)` | Custom aggregation functions per metric suffix; supported NaN-preserving reductions: `mean`, `max`, `min`, `std`, `median`. |
| `include_missing_indicators` | `bool` | `True` | Include `missing_metrics`, `missing_logs`, `missing_traces` (`int64` `0`/`1`). |

---

## 3. Output Structure (`PreprocessedTelemetryBundle`)

The returned dictionary satisfies `pipeline.common.contracts.validate_preprocessed_bundle()` and contains exactly four top-level keys:

1. `aligned_df` (`pd.DataFrame`): Window-aligned per-`(service_id, window_start, window_end)` table preserving provenance columns (`case_id`, `raw_service_names`) alongside aggregated signal values and `missing_*` flags.
2. `feature_df` (`pd.DataFrame`): Clean numeric feature table containing:
   - Required metadata columns: `service_id`, `window_start`, `window_end` (one unique row per `(service_id, window_start, window_end)`).
   - Numeric feature columns (`float64`), with missing observations preserved as `NaN`.
   - Missing-value indicator columns (`missing_metrics`, `missing_logs`, `missing_traces` as `int64` `0`/`1`).
3. `quality_report` (`DataQualityReport`): Dictionary with `missingness`, `parse_errors`, `duplicate_count`, `out_of_order_count`, `unavailable_signals`, and `notes`.
4. `metadata` (`dict[str, Any]`): Run parameters, `dataset_id`, `processed_case_ids`, `window_seconds`, `service_aliases`, `feature_columns`, `service_ids`, `duplicates_removed`, `per_case_quality`, and isolated `ground_truth`.

---

## 4. Timestamp Handling

- **Metrics (`time`):** Unix epoch seconds converted to UTC `datetime64[ns, UTC]`.
- **Logs (`timestamp`):** Unix epoch seconds converted to UTC `datetime64[ns, UTC]`.
- **Traces (`startTimeMillis`):** Unix epoch milliseconds converted to UTC `datetime64[ns, UTC]`. The `HH:MM` clock string in `traces.time` is **never** used as the primary timestamp. (If `startTimeMillis` is absent as a column, `startTime` in microseconds is used as fallback with a quality note.)
- Malformed non-null timestamps increment `parse_errors`; null or unparseable rows are excluded from window aggregation and logged in `quality_report["notes"]`.
- Out-of-order timestamp transitions (`ts.diff() < 0`) are counted in `out_of_order_count` before chronological sorting.

---

## 5. Service Name Normalization

- Default mapping: `frontendservice -> frontend`.
- Unrelated services such as `frontend-external` are **not** merged into `frontend`.
- Original service/container names are preserved in signal-level outputs (`raw_service_name`, `container_name`, `serviceName`) and in `aligned_df["raw_service_names"]`.
- Canonical `service_id` is used for cross-signal alignment and `feature_df`.

---

## 6. Window Aggregation & Cross-Signal Alignment

- Fixed UTC epoch-aligned windows (`window_start = floor(ts, window_seconds)`, `window_end = window_start + window_seconds`; default `60` seconds).
- Metrics, logs, and traces are **aggregated independently first**, then outer-joined on `(service_id, window_start, window_end)`.
- No raw many-to-many joins are performed between logs, metrics, and traces.
- No artificial service-window rows are created where no telemetry exists across any signal.
- Combining multiple cases requires disjoint `(service_id, window_start, window_end)` windows; overlapping cases raise a `ValueError` rather than merging unrelated failures into the same window.
- **Recommended per-case workflow for Member 3:** When preparing features for Member 3's chronological train/test split (`detect_anomalies()`), preprocess individual cases via:

  ```python
  bundle = preprocess_telemetry(raw_data, config={"case_id": "<case_id>"})
  ```

  Mixing multiple failure cases into a single `feature_df` timeline causes Member 3's chronological `train_fraction` split to place earlier cases (including their post-injection fault windows) into the training baseline for later cases, contaminating normal baseline statistics.

---

## 7. Feature Definitions

### Metrics Features (wide `<service>_<metric>` converted to long then aggregated)
Supported NaN-preserving aggregations are `mean`, `max`, `min`, `std`, and `median` (`sum` and `count` are intentionally excluded so all-missing windows never collapse to zero). Empty aggregation lists are rejected. Default aggregations:
- `metric_cpu_mean`, `metric_cpu_max`, `metric_cpu_min`
- `metric_mem_mean`, `metric_mem_max`, `metric_mem_min`
- `metric_diskio_mean`, `metric_diskio_max` *(where available)*
- `metric_socket_mean`, `metric_socket_max` *(where available)*
- `metric_workload_mean`, `metric_workload_max` *(where available)*
- `metric_error_mean`, `metric_error_max` *(where available)*
- `metric_latency_50_mean`, `metric_latency_50_max` *(where available)*
- `metric_latency_90_mean`, `metric_latency_90_max` *(where available)*

### Logs Features
- `log_count`: Total log events in the `(service_id, window)` bucket.
- `log_error_keyword_count`: Heuristic count of messages matching error-related keywords (`error`, `exception`, `fail`, `fatal`, `timeout`, `deadline exceeded`, etc.).
- `log_warning_keyword_count`: Heuristic count of messages matching warning-related keywords (`warn`, `warning`, `retry`, `backoff`, etc.).

> **Caveat:** Keyword counts are heuristic text matches on `message` and do **not** represent verified log severity classifications.

### Traces Features
- `trace_span_count`: Total spans emitted by `service_id` in the window (retaining root spans with null `parentSpanID`).
- `trace_duration_mean`: Mean span `duration` in raw source units.
- `trace_duration_max`: Maximum span `duration` in raw source units.
- `trace_error_status_count`: Count of spans with interpretable non-zero/error `statusCode`; remains `NaN` when all spans in the window have null/uninterpretable `statusCode`.

### Missingness Indicators
- `missing_metrics`, `missing_logs`, `missing_traces` (`int64`: `1` if no valid observations exist for that signal in the `(service_id, window)`, else `0`).

---

## 8. Missing-Value & Duplicate Handling

- **No zero-filling:** Missing metric observations, absent log windows, and absent trace windows remain `NaN` in `feature_df`.
- **Duplicate logs:** `RE2-OB` `logs.parquet` records timestamps at 1-second resolution, causing repeated identical messages within the same second. By default (`deduplicate_logs=False`), all log events are retained and `duplicate_count` is reported in `quality_report` with `metadata["duplicates_removed"] = 0`. Setting `deduplicate_logs=True` removes exact duplicate rows and reports the exact count removed.

---

## 9. Data Quality Reporting

`quality_report` reports real counts derived directly from input data:
- `missingness`:
  - `"metrics"`, `"logs"`, `"traces"`: raw missing-cell ratio weighted by total raw cells across processed case(s) (`1.0` if unavailable across all cases).
  - `"aligned_<signal>_windows"`: fraction of aligned `(service_id, window)` rows where `missing_<signal> == 1`.
  - `"feature_df_cells"`: fraction of `NaN` cells across numeric feature columns in `feature_df`.
- `parse_errors`: count of malformed timestamps, non-numeric metric cells, malformed trace durations, and uninterpretable non-null trace status codes.
- `duplicate_count`: total exact duplicate rows detected across signals.
- `out_of_order_count`: total backward timestamp transitions detected across signals.
- `unavailable_signals`: list of signals (`"metrics"`, `"logs"`, `"traces"`) unavailable across all processed cases.
- `notes`: human-readable explanations of rules, caveats, and observed quality issues.

---

## 10. Ground-Truth Separation

Ground truth (`inject_time`, `root_cause_service`, `fault_type`, `repetition`, `root_cause_text`, `label_source`) is **never** used to compute features and is **never** placed in `feature_df` or `aligned_df`. When supplied in `raw_data["ground_truth"]`, an isolated copy is stored strictly in `metadata["ground_truth"]` for downstream evaluation only (and scoped strictly to `config["case_id"]` when a single case is selected, or `None` if that case has no ground-truth entry).

---

## 11. Known Limitations & Assumptions

1. **Trace `duration` units:** `duration` is aggregated in raw source units without unit conversion (documented in `RCAEval/convert/otlp.py` as microseconds).
2. **Trace `statusCode` nulls:** Spans with `<NA>` `statusCode` (such as `frontendservice` HTTP spans in `RE2-OB`) are treated as unknown rather than assumed OK or error; `trace_error_status_count` is `NaN` when no span in a window has an interpretable status code.
3. **Log severity:** `RE2-OB` logs do not include a structured `level`/`severity` column, so keyword matching is strictly heuristic.
4. **Partial signal coverage:** Services that do not emit traces (e.g., `redis`, `cartservice`, `adservice`, `shippingservice`, `frontend-external`) or logs (`productcatalogservice` in 5 of 6 `RE2-OB` pilot cases) retain `NaN` for those signal features.
