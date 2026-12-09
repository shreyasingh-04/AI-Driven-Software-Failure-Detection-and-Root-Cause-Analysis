# API & Module Contracts

> **Status:** Python interface contracts are defined in `pipeline/common/schemas.py` and `pipeline/common/contracts.py`. Exact dataset-specific feature columns will be finalised once Member 1 and Member 2 inspect the `RE2-OB` pilot data.

---

## 1. Python Module Interfaces (`pipeline/`)

All interfaces and typed dictionaries live in [pipeline/common/schemas.py](../pipeline/common/schemas.py) and [pipeline/common/contracts.py](../pipeline/common/contracts.py).

- **Member 1 — Loader (`pipeline/ingestion/`):**
  `load_dataset(dataset_id: str) -> RawDatasetBundle`
  - Returns `dataset_id`, `tables` (mapping available signal names to DataFrames), and `metadata` (`available_signals`, `unavailable_signals`, optional `inject_time`, `ground_truth_service`, `fault_type`, `notes`).
  - Must not silently invent unavailable signals.
- **Member 2 — Preprocessor (`pipeline/preprocessing/`, `pipeline/features/`):**
  `preprocess_telemetry(raw_data: RawDatasetBundle, config: dict) -> PreprocessedTelemetryBundle`
  - Returns `aligned_df`, `feature_df`, `quality_report` (`missingness`, `parse_errors`, `duplicate_count`, `out_of_order_count`, `unavailable_signals`, `notes`), and `metadata`.
- **Member 3 — Anomaly Detector (`pipeline/anomaly_detection/`):**
  `detect_anomalies(feature_df: pd.DataFrame, config: dict) -> DetectionResult`
  - Returns `detector_name`, `anomalies` (list of `AnomalyEvent`), `scored_df`, `summary`, and optional `evaluation`.
- **Member 4 — Root Cause Analysis (`pipeline/rca/`):**
  `rank_root_causes(anomalies: list[AnomalyEvent], telemetry: Any, topology: Any = None, config: dict | None = None) -> RcaResult`
  - Returns `hypotheses` (each with `anomaly_id`, `ranked_candidates`, `diagnosis_note`, `topology_available`) and `summary`.
  - Ranked candidates must include `service_id`, `rank` (`>= 1`), `score`, `evidence`, `uncertainty`, and `score_breakdown`.
- **Member 5 — Orchestration (`backend/app/services/pipeline_service.py`):**
  `run_analysis(dataset_id: str, config: dict) -> PipelineRunSummary`
  - Executes `load_dataset -> preprocess_telemetry -> detect_anomalies -> rank_root_causes` and persists outputs in SQLite.

---

## 2. REST API Endpoints (`backend/`)

### Implemented in Backend Foundation
| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Backend and SQLite connectivity check |
| `GET` | `/api/datasets` | List registered local datasets |
| `POST` | `/api/datasets` | Register a local dataset metadata record |
| `GET` | `/api/analysis-runs` | List stored analysis runs |
| `GET` | `/api/analysis-runs/{run_id}` | Get analysis run status and metadata |
| `POST` | `/api/analysis-runs` | Create a `"pending"` analysis run record |

### Planned for Full Pipeline Integration
| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/analysis-runs/{run_id}/anomalies` | Detected anomaly windows and feature summaries |
| `GET` | `/api/analysis-runs/{run_id}/rca` | Ranked RCA hypotheses, evidence, and uncertainty |
| `GET` | `/api/analysis-runs/{run_id}/quality` | Data-quality and missingness report |
