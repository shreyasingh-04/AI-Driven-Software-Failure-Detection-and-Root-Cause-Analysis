# API & Module Contracts (Draft)

> **Status:** Draft contracts from the project blueprint. Final field names and types will be frozen jointly by Members 1–5 after inspecting the `RE2-OB` pilot dataset.

---

## 1. Python Module Interfaces (`pipeline/`)

- **Member 1 — Loader (`pipeline/ingestion/`):**
  ```python
  def load_dataset(dataset_id: str) -> dict: ...
  ```
- **Member 2 — Preprocessor (`pipeline/preprocessing/`, `pipeline/features/`):**
  ```python
  def preprocess_telemetry(raw_data: dict, config: dict) -> dict: ...
  ```
- **Member 3 — Anomaly Detector (`pipeline/anomaly_detection/`):**
  ```python
  def detect_anomalies(feature_df, config: dict) -> dict: ...
  ```
- **Member 4 — Root Cause Analysis (`pipeline/rca/`):**
  ```python
  def rank_root_causes(anomalies, telemetry, topology=None, config=None) -> dict: ...
  ```
- **Member 5 — Orchestration (`backend/app/services/pipeline_service.py`):**
  ```python
  def run_analysis(dataset_id: str, config: dict) -> dict: ...
  ```

---

## 2. Planned FastAPI Endpoints (`backend/`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Backend health check |
| `GET` | `/api/datasets` | List available local datasets |
| `POST` | `/api/analysis-runs` | Start an analysis run |
| `GET` | `/api/analysis-runs` | List past analysis runs |
| `GET` | `/api/analysis-runs/{run_id}` | Get run status and summary |
| `GET` | `/api/analysis-runs/{run_id}/anomalies` | Get detected anomalies |
| `GET` | `/api/analysis-runs/{run_id}/rca` | Get ranked RCA hypotheses and uncertainty |
| `GET` | `/api/analysis-runs/{run_id}/quality` | Get data-quality and missingness report |
