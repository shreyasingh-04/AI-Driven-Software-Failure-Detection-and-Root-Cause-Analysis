# System Architecture

> **Status:** Scaffold stage — architecture documented from project blueprint; modules are not yet implemented.

## Pipeline Stages

1. **Data Sources:** Telemetry files (`metrics`, `logs`, `traces`, fault-injection timestamps) stored locally under `data/raw/`.
2. **Ingestion (`pipeline/ingestion/`):** Loads dataset files and checks expected files/columns without inventing missing signals.
3. **Validation & Preprocessing (`pipeline/preprocessing/`):** Parses timestamps consistently, detects duplicates and out-of-order events, aligns signals by time window and service ID, and records data-quality/missingness metadata.
4. **Feature Engineering (`pipeline/features/`):** Computes per-service, per-time-window features (latency summaries, request/error rates, CPU/memory, log counts, missing-signal indicators).
5. **Anomaly Detection (`pipeline/anomaly_detection/`):** Runs a transparent statistical baseline and `IsolationForest` (where supported), outputting anomaly scores, labels, windows, and preserved feature context.
6. **Root Cause Analysis (`pipeline/rca/`):** Evaluates anomaly windows alongside telemetry and trace-derived dependency relationships (if available) to produce ranked candidate causes, evidence contributions, and uncertainty notes.
7. **FastAPI Orchestration (`backend/`):** Exposes REST endpoints and delegates execution to `pipeline_service.py` (no ML/RCA logic in route handlers).
8. **Persistence & Dashboard (`backend/app/db/`, `frontend/`):** Persists run metadata, anomalies, RCA hypotheses, and quality reports in SQLite; displays results in React + Vite + Recharts.

## Core Design Principles

- **Separation of Anomaly Detection and RCA:** An anomaly flags unusual behavior; it is not automatically the root cause.
- **No Unfounded Causal Claims:** RCA outputs ranked hypotheses with supporting evidence and explicit uncertainty.
- **Independent Modules:** `pipeline/` contains pure Python modules callable from tests, CLI, or FastAPI.
