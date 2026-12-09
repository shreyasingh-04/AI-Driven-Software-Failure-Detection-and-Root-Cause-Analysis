# A Proposed AI-Driven Framework for Software Failure Detection and Root Cause Analysis

> **Repository Status:** Initial repository structure, team branch setup, and architecture documentation are in place. Pipeline modules, backend APIs, database persistence, and dashboard UI are under active development.

A modular **Telemetry-to-Diagnosis** platform built as a five-member final-year Computer Engineering project. The system ingests multi-source software telemetry—metrics, application logs, and distributed traces where available—validates and aligns observations across services and time windows, detects anomalous behaviour, and ranks probable root-cause components using supporting evidence and explicit uncertainty reporting.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Core Design Principles](#core-design-principles)
- [System Architecture](#system-architecture)
- [Pipeline & Application Modules](#pipeline--application-modules)
- [Technology Stack](#technology-stack)
- [Team Ownership & Git Branches](#team-ownership--git-branches)
- [Dataset Strategy](#dataset-strategy)
- [Planned API & Database Design](#planned-api--database-design)
- [Repository Structure](#repository-structure)
- [Getting Started](#getting-started)
- [Project Roadmap](#project-roadmap)
- [Collaboration Guidelines](#collaboration-guidelines)
- [Documentation Index](#documentation-index)

---

## Project Overview

Modern microservice and distributed software systems emit high-volume operational signals across multiple modalities:
- **Performance & Resource Metrics:** Latency, request throughput, error rates, CPU, memory, disk, and network indicators.
- **Application Logs:** Timestamped log messages, error events, and severity levels.
- **Distributed Traces & Topology:** Request paths, span durations, status codes, and service dependency relationships (when available).

Manually correlating these signals during an incident is slow and error-prone. This project implements an end-to-end, modular pipeline that:
1. Loads and validates raw telemetry while surfacing missingness and parsing errors.
2. Cleans and aligns signals by timestamp and service/component identifier into analysis-ready time-window features.
3. Detects unusual system behaviour using both a transparent statistical baseline and `IsolationForest`.
4. Ranks candidate root-cause services in a separate RCA stage using temporal proximity, metric deviations, log evidence, and service dependency context.
5. Persists analysis runs, anomalies, RCA hypotheses, and data-quality reports in SQLite via FastAPI.
6. Visualizes timelines, service breakdowns, evidence, uncertainty, and run history in a React + Vite + Recharts dashboard.

---

## Core Design Principles

1. **Anomaly Detection ≠ Root Cause Analysis:** An anomaly flags unusual behaviour in a metric or service window; it does not automatically identify the root cause. Detection and RCA are strictly decoupled stages.
2. **Evidence-Based Ranking with Explicit Uncertainty:** RCA returns ranked candidate hypotheses with score breakdowns, supporting evidence, and missing-signal caveats—never claiming that correlation, temporal proximity, or graph proximity proves causation.
3. **Independent, Testable Python Modules:** All ingestion, preprocessing, feature engineering, anomaly detection, and RCA logic live inside `pipeline/` as standalone Python modules. FastAPI acts strictly as an orchestration and persistence layer.
4. **Honest Telemetry & Evaluation Reporting:** Missing telemetry modalities, parsing failures, and unavailable ground-truth labels are recorded and surfaced in the UI rather than silently imputed as normal or zero.

---

## System Architecture

```text
                       DATA SOURCES
          Metrics  |  Logs  |  Traces (when available)
                             │
                             ▼
                1. DATA INGESTION (Member 1)
             Load raw files & validate schema
                             │
                             ▼
          2. VALIDATION & PREPROCESSING (Member 2)
      Timestamps | duplicates | missingness | signal alignment
                             │
                             ▼
             3. FEATURE ENGINEERING (Member 2)
        Per-service / per-time-window feature table
                             │
                             ▼
              4. ANOMALY DETECTION (Member 3)
          Transparent baseline + Isolation Forest
                             │
                      anomaly windows
                             │
                             ▼
             5. ROOT CAUSE ANALYSIS (Member 4)
       Temporal + metric/log + trace/dependency evidence
                             │
          ranked hypotheses + evidence + uncertainty
                             │
                             ▼
               6. FASTAPI ORCHESTRATION (Member 5)
                    /                \
                   ▼                  ▼
                SQLITE          REACT DASHBOARD
           Persist runs,        Overview, timeline,
           anomalies & RCA      evidence & history
```

---

## Pipeline & Application Modules

### 1. Data Ingestion & Validation (`pipeline/ingestion/`) — Member 1
- Loads local dataset cases into standardized raw tables and metadata via `load_dataset(dataset_id)`.
- Validates required files, column presence, and data types without fabricating unavailable telemetry.
- Produces dataset dictionaries and initial data-quality checks.

### 2. Preprocessing & Feature Engineering (`pipeline/preprocessing/`, `pipeline/features/`) — Member 2
- Parses timestamps consistently, detects duplicate and out-of-order events, and records missingness.
- Aligns metrics, logs, and traces by service identifier and configurable time window.
- Extracts per-service, per-window features (latency mean/median/max/std, request & error counts, safe error rates, CPU/memory summaries, log severity/error counts, and missing-signal indicators) via `preprocess_telemetry(raw_data, config)`.

### 3. Anomaly Detection (`pipeline/anomaly_detection/`) — Member 3
- **Stage 1 (Baseline):** Transparent statistical / rolling-window threshold detector with documented assumptions.
- **Stage 2 (ML Model):** `scikit-learn` `IsolationForest` trained cleanly to avoid time-series data leakage.
- Outputs anomaly labels, scores, intervals, service IDs, detector metadata, and preserved feature context via `detect_anomalies(feature_df, config)`.
- Evaluates detection with **Precision**, **Recall**, **F1-score**, **False-Positive Rate**, and **Detection Delay** where valid ground-truth labels and fault-onset timestamps exist.

### 4. Root Cause Analysis (`pipeline/rca/`) — Member 4
- Operates on detected anomaly windows, aligned telemetry, and trace-derived service dependency graphs (using `NetworkX` when trace/topology data is available) via `rank_root_causes(anomalies, telemetry, topology, config)`.
- Scores and ranks candidate services using normalized temporal, metric, log, and dependency evidence.
- Outputs ranked hypotheses with score explanations, uncertainty notes, and explicit disclaimers that rankings are hypotheses rather than causal proof.
- Evaluates **Top-1** and **Top-3** localization accuracy where validated root-cause labels exist, plus qualitative case studies.

### 5. Backend, Persistence & Dashboard (`backend/`, `frontend/`) — Member 5 (Shreya)
- **FastAPI Backend (`backend/`):** Validates inputs with Pydantic, orchestrates `load_dataset -> preprocess_telemetry -> detect_anomalies -> rank_root_causes` inside `pipeline_service.py`, and handles errors without leaking stack traces.
- **SQLite Persistence (`backend/app/db/`):** Stores dataset metadata, analysis runs, detected anomalies, RCA candidates, and data-quality reports while keeping raw telemetry files on disk.
- **React + Vite + Recharts Dashboard (`frontend/`):**
  - **Overview:** Selected dataset, run status, processed record counts, anomaly summary, affected services, and quality warnings.
  - **Anomaly Timeline:** Interactive Recharts time-series charts with anomaly intervals, service/time filters, and anomaly scores.
  - **Anomaly Details:** Interval context, metric shifts, related logs (when present), and missing-data indicators.
  - **Root Cause Analysis:** Ranked candidate services, scores, supporting evidence, uncertainty notes, and causal disclaimer.
  - **Analysis History:** Past runs with detector configuration, timestamps, status, and drill-down inspection.

---

## Technology Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Language** | Python 3.12+ | Telemetry processing, ML, RCA, and backend API |
| **Data Manipulation** | Pandas, NumPy, PyArrow | Cleaning, alignment, and Parquet/CSV handling |
| **Machine Learning** | scikit-learn | Baseline anomaly detection and Isolation Forest |
| **Dependency Graph** | NetworkX *(optional)* | Representing service call graphs when trace data exists |
| **Backend API** | FastAPI + Pydantic | REST endpoints, request/response validation, OpenAPI/Swagger UI |
| **Database** | SQLite + SQLAlchemy | Local persistence for runs, anomalies, RCA results, and quality reports |
| **Frontend** | React + Vite | Interactive web dashboard |
| **Visualization** | Recharts | Time-series charts, anomaly markers, and summary visuals |
| **Testing** | pytest, httpx | Unit, contract, and end-to-end API integration tests |

---

## Team Ownership & Git Branches

Each member owns a module and works on a dedicated feature branch branched from `main`:

| Member | Ownership | Primary Deliverables | Assigned Branch |
| :--- | :--- | :--- | :--- |
| **Member 1** | Dataset Collection, Loading & Validation | Dataset loader, schema checks, data dictionary, data-quality report | `feature/member1-data-ingestion` |
| **Member 2** | Preprocessing & Feature Engineering | Cleaning, timestamp/service alignment, missing-data handling, log & window features | `feature/member2-preprocessing-features` |
| **Member 3** | Anomaly Detection | Transparent statistical baseline, Isolation Forest, evaluation metrics | `feature/member3-anomaly-detection` |
| **Member 4** | Root Cause Analysis (RCA) | Dependency representation (where available), evidence-based ranker, uncertainty reporting | `feature/member4-root-cause-analysis` |
| **Member 5 (Shreya)** | FastAPI, SQLite, React Dashboard & Integration | REST API, SQLite persistence, pipeline orchestration, React + Recharts UI, integration | `feature/member5-backend-dashboard` |

---

## Dataset Strategy

- **Primary Dataset Target:** **RCAEval** (`phamquiluan/RCAEval`, MIT License) — starting with **`RE2-OB` (Online Boutique)**, which provides multi-source telemetry (`metrics`, `logs`, `traces`) and fault-injection onset timestamps (`inject_time.txt`) across multiple fault types (CPU, memory, disk, network delay/loss, socket).
- **Secondary Dataset Candidate:** **AnoMod** (`10.5281/zenodo.18342898`), evaluated for later multi-dataset validation after the primary pipeline is complete.
- **Storage & Sharing:** Large raw and processed datasets under `data/raw/` and `data/processed/` are git-ignored. Refer to [data/README.md](data/README.md) for local folder layout and team dataset sharing instructions.

---

## Planned API & Database Design

### REST Endpoints (Planned)
- `GET /api/health` — Backend health check
- `GET /api/datasets` — List available local datasets
- `POST /api/analysis-runs` — Trigger an analysis run (e.g., dataset ID, detector, window size)
- `GET /api/analysis-runs` — List analysis runs
- `GET /api/analysis-runs/{run_id}` — Run status and summary
- `GET /api/analysis-runs/{run_id}/anomalies` — Detected anomaly windows and feature summaries
- `GET /api/analysis-runs/{run_id}/rca` — Ranked RCA candidates, evidence, and uncertainty
- `GET /api/analysis-runs/{run_id}/quality` — Data-quality and missingness report

### SQLite Tables (Planned)
- `datasets` — Dataset metadata and local source path
- `analysis_runs` — Run configuration, detector name, status, timestamps, and error message
- `anomalies` — Detected intervals, service ID, score, detector name, and feature context
- `rca_candidates` — Ranked candidate causes, scores, evidence lists, and uncertainty notes
- `data_quality_reports` — Missingness summary, parse errors, duplicate counts, and notes

---

## Repository Structure

```text
.
├── backend/                  # FastAPI application, Pydantic schemas, SQLite DB, orchestration service
│   ├── app/
│   │   ├── api/routes/       # Thin REST route handlers
│   │   ├── core/             # Configuration & environment settings
│   │   ├── db/               # SQLite engine & SQLAlchemy models
│   │   ├── schemas/          # Pydantic request/response contracts
│   │   └── services/         # Pipeline orchestration service
│   ├── tests/                # Backend API and integration tests
│   └── requirements.txt
├── pipeline/                 # Standalone Python processing, ML, and RCA modules
│   ├── common/               # Shared data contracts and canonical schemas
│   ├── ingestion/            # Member 1: Dataset loaders & schema validators
│   ├── preprocessing/        # Member 2: Timestamp alignment, cleaning, quality checks
│   ├── features/             # Member 2: Windowed per-service feature extraction
│   ├── anomaly_detection/    # Member 3: Baseline + Isolation Forest detectors
│   ├── rca/                  # Member 4: Evidence-based RCA ranker & dependency graph
│   └── tests/                # Module unit tests
├── frontend/                 # React + Vite + Recharts dashboard
│   ├── src/
│   │   ├── api/              # FastAPI HTTP client
│   │   ├── components/       # Charts, tables, status & uncertainty banners
│   │   ├── hooks/            # Data fetching & state hooks
│   │   ├── pages/            # Overview, Anomaly Details, Analysis History
│   │   └── utils/            # Formatting and helper utilities
│   └── README.md
├── data/                     # Git-ignored raw/processed datasets + sharing instructions
│   └── README.md
├── docs/                     # Architecture, contracts, dataset notes, and experiment logs
│   ├── architecture.md
│   ├── api-contract.md
│   ├── dataset-notes.md
│   └── experiments.md
├── .gitignore
└── README.md
```

---

## Getting Started

### Prerequisites
- **Python 3.12+**
- **Node.js 20+** and **npm**
- **Git**

### 1. Clone the Repository & Switch to Your Branch

```bash
git clone https://github.com/shreyasingh-04/AI-Driven-Software-Failure-Detection-and-Root-Cause-Analysis.git
cd AI-Driven-Software-Failure-Detection-and-Root-Cause-Analysis

# Check out your assigned branch (example for Member 1)
git checkout feature/member1-data-ingestion
```

### 2. Set Up the Python Environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

### 3. Prepare Local Dataset Files
Follow [data/README.md](data/README.md) to download or extract the shared `RE2-OB` dataset into `data/raw/rcaeval/RE2-OB/<case_id>/`.

*(Backend startup commands and frontend `npm install` / `npm run dev` instructions will be added here as the backend and dashboard modules are implemented.)*

---

## Project Roadmap

- [x] **Repository & Branch Setup:** Directory layout, `.gitignore`, documentation skeleton, and team branches
- [ ] **Backend & UI Foundation:** FastAPI + SQLite setup (`/api/health`), Pydantic schemas, and React shell
- [ ] **Dataset Inspection & Contracts:** Inspect `RE2-OB` pilot cases, document schemas, and freeze module interfaces
- [ ] **Ingestion & Preprocessing Pipeline:** Schema validation, timestamp/service alignment, quality reporting, and feature extraction
- [ ] **Anomaly Detection:** Statistical baseline, `IsolationForest`, and leakage-safe evaluation
- [ ] **Root Cause Analysis:** Trace/dependency representation (where available) and evidence-based ranking with uncertainty
- [ ] **End-to-End Integration & Dashboard:** Full pipeline orchestration, SQLite persistence, and interactive Recharts dashboard
- [ ] **Evaluation, Testing & Generalization:** Comprehensive integration/failure tests, documented benchmark results, and multi-dataset exploration (e.g., additional RCAEval suites / AnoMod)

---

## Collaboration Guidelines

- **Protect `main`:** Commit work on your assigned feature branch and merge via reviewed pull requests.
- **Keep Contracts Aligned:** Update [docs/api-contract.md](docs/api-contract.md) and notify affected module owners before modifying shared input/output fields.
- **Never Commit Raw Data or Secrets:** Keep `.env`, `.db` files, and everything under `data/raw/` and `data/processed/` out of Git.
- **Document Limitations & Results Accurately:** Record missing signals, label granularity, and measured metrics in [docs/dataset-notes.md](docs/dataset-notes.md) and [docs/experiments.md](docs/experiments.md).

---

## Documentation Index

- [System Architecture](docs/architecture.md)
- [API & Module Contracts (Draft)](docs/api-contract.md)
- [Dataset Notes & Open Decisions](docs/dataset-notes.md)
- [Experiments Log](docs/experiments.md)
- [Data Directory & Sharing Guide](data/README.md)
