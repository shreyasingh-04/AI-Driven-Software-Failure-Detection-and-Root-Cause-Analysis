# API & Module Contracts

> **Status:** Module contracts for Anomaly Detection (Member 3) and Backend Foundation (Member 5) are defined in [`pipeline/common/contracts.py`](../pipeline/common/contracts.py) and [`pipeline/common/schemas.py`](../pipeline/common/schemas.py). Ingestion, preprocessing, and RCA schemas will be finalised once the `RE2-OB` pilot dataset is inspected.

---

## 1. Python Module Interfaces (`pipeline/`)

- **Member 1 — Loader (`pipeline/ingestion/`):**
  ```python
  def load_dataset(dataset_id: str) -> RawDatasetBundle: ...
  ```
  - Must return `dataset_id`, `tables`, and `metadata` without fabricating unavailable signals.
- **Member 2 — Preprocessor (`pipeline/preprocessing/`, `pipeline/features/`):**
  ```python
  def preprocess_telemetry(raw_data: RawDatasetBundle, config: dict) -> PreprocessedTelemetryBundle: ...
  ```
  - Must return `aligned_df`, `feature_df`, `quality_report`, and `metadata`.
- **Member 3 — Anomaly Detector (`pipeline/anomaly_detection/`):**
  ```python
  def detect_anomalies(feature_df: pd.DataFrame, config: dict | None = None) -> DetectionResult: ...
  ```
- **Member 4 — Root Cause Analysis (`pipeline/rca/`):**
  ```python
  def rank_root_causes(anomalies, telemetry, topology=None, config=None) -> RcaResult: ...
  ```
- **Member 5 — Orchestration (`backend/app/services/pipeline_service.py`):**
  ```python
  def run_analysis(dataset_id: str, config: dict) -> PipelineRunSummary: ...
  ```

---

## 2. Anomaly Detection Contract (Member 3)

Defined in [`pipeline/common/contracts.py`](../pipeline/common/contracts.py).

### Input: `feature_df` (`pandas.DataFrame`)

One row per `(service_id, window_start, window_end)`.

- **Required metadata columns:**
  - `service_id` (`str`)
  - `window_start` (`datetime` / ISO-8601 timestamp string)
  - `window_end` (`datetime` / ISO-8601 timestamp string; optional if single-timestamp observations are passed, in which case `end_time` equals `start_time`)
- **Feature columns:** Numeric per-service/per-window metrics or log counts (e.g., `latency_mean`, `request_count`, `error_rate`, `cpu_usage_mean`, `log_error_count`). Unavailable metrics must remain `NaN`/`None` rather than being fabricated as `0`.
- **Optional missingness columns:** Boolean/integer indicators prefixed with `missing_` (e.g., `missing_logs`).
- **Optional ground-truth columns (evaluation only):** `label` (or `is_anomaly`, `0`/`1` or `bool`), optional `fault_onset_time`. Never used when fitting unsupervised detectors.

### Input: `config` (`dict`)

| Key | Type | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `detector` | `str` | `"baseline_zscore"` | `"baseline_zscore"` or `"isolation_forest"` |
| `feature_columns` | `list[str] \| None` | `None` (auto-infer numeric features) | Explicit feature columns to score |
| `train_fraction` | `float \| None` | `0.6` (when splitting chronologically) | Earlier fraction used for baseline/fit; `None` fits on all rows |
| `split_timestamp` | `str \| None` | `None` | Explicit chronological cutoff timestamp (`window_start < split_timestamp` is train) |
| `detector_params` | `dict` | `{}` | Detector-specific hyperparameters (`zscore_threshold`, `min_history_windows`, `contamination`, `n_estimators`, `random_state`) |
| `label_column` | `str \| None` | `"label"` | Ground-truth column name if available |

### Output: `DetectionResult` (`dict`)

```json
{
  "detector_name": "baseline_zscore",
  "status": "completed",
  "config_used": {},
  "summary": {
    "total_windows": 120,
    "anomaly_count": 4,
    "services_affected": ["checkoutservice"],
    "feature_columns_used": ["latency_mean", "error_rate"],
    "skipped_missing_rows": 0
  },
  "anomalies": [
    {
      "anomaly_id": "anom-0001",
      "service_id": "checkoutservice",
      "start_time": "2025-01-01T00:05:00+00:00",
      "end_time": "2025-01-01T00:06:00+00:00",
      "anomaly_score": 4.25,
      "is_anomaly": true,
      "detector_name": "baseline_zscore",
      "feature_context": {"latency_mean": 420.5, "error_rate": 0.12},
      "missing_features": []
    }
  ],
  "window_scores": [],
  "evaluation": null,
  "warnings": []
}
```

- `anomalies` contains only windows where `is_anomaly` is `true`, ready for Member 4 (`rank_root_causes`) and Member 5 (`anomalies` SQLite table).
- `window_scores` preserves every scored window with `split` (`"train"`, `"eval"`, or `"all"`) and `feature_context` for dashboard timeline charts.
- `evaluation` is `null` unless valid ground-truth labels exist in the evaluation slice; no scores are ever invented.

---

## 3. FastAPI REST Endpoints (`backend/`)

### Implemented Endpoints
| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Backend and SQLite connectivity check |
| `GET` | `/api/datasets` | List registered and locally discovered `data/raw/rcaeval` datasets |
| `POST` | `/api/datasets` | Register a local dataset metadata record |
| `GET` | `/api/analysis-runs` | List stored analysis runs |
| `POST` | `/api/analysis-runs` | Execute the full pipeline (`Member 1 -> 4`) and persist results in SQLite |
| `GET` | `/api/analysis-runs/{run_id}` | Get analysis run status, configuration, and summary |
| `GET` | `/api/analysis-runs/{run_id}/anomalies` | Get persisted detected anomaly windows and feature summaries |
| `GET` | `/api/analysis-runs/{run_id}/rca` | Get persisted ranked RCA hypotheses, evidence, and uncertainty |
| `GET` | `/api/analysis-runs/{run_id}/quality` | Get persisted data-quality and missingness report |
| `GET` | `/api/analysis-runs/{run_id}/timeline` | Get per-window anomaly scores and metric context for timeline charts |
