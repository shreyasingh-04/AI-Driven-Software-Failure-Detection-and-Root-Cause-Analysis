# A Proposed AI-Driven Framework for Software Failure Detection and Root Cause Analysis

> **Current Status:** Phase 0 — Repository scaffold and architecture documentation initialized. Core pipeline modules, backend APIs, database persistence, and dashboard UI are under active staged development toward the 70% end-to-end milestone.

A modular **Telemetry-to-Diagnosis** system built by a five-member final-year Computer Engineering team. The project ingests multi-source software telemetry (metrics, logs, and distributed traces where available), validates and aligns observations across services and time windows, detects anomalous behaviour, and ranks probable root-cause components using transparent supporting evidence and explicit uncertainty reporting.

---

## Key Design Principles

1. **Anomaly Detection ≠ Root Cause Analysis:** Detecting unusual behaviour in a metric or log stream does not automatically identify the underlying cause. Detection and RCA are designed as strictly separate stages.
2. **Evidence-Based Ranking with Uncertainty:** RCA produces ranked candidate components backed by temporal, metric, log, and dependency evidence—alongside missing-signal/uncertainty notes—without claiming that correlation or graph proximity proves causation.
3. **Modular, Testable Pipeline:** Machine learning and RCA algorithms live in independent Python modules under `pipeline/`, while FastAPI handles orchestration and persistence without embedding algorithm logic inside route handlers.
4. **Reproducible Batch Prototype First:** The initial milestone focuses on a clean, verifiable batch/offline workflow before considering streaming or distributed infrastructure.

---

## System Architecture

```text
               DATA SOURCES
       Metrics | Logs | Traces (when available)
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

## Technology Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Language** | Python 3.12+ | Telemetry processing, ML, RCA, and backend API |
| **Data Manipulation** | Pandas, NumPy, PyArrow | Cleaning, alignment, and Parquet/CSV handling |
| **Machine Learning** | scikit-learn | Baseline anomaly detection and Isolation Forest |
| **Dependency Graph** | NetworkX *(optional)* | Representing service call graphs when trace data exists |
| **Backend API** | FastAPI + Pydantic | REST endpoints, request/response validation, OpenAPI docs |
| **Persistence** | SQLite + SQLAlchemy | Local storage for runs, anomalies, RCA rankings, and quality reports |
| **Frontend** | React + Vite | Interactive diagnosis dashboard |
| **Visualization** | Recharts | Time-series metrics, anomaly markers, and score summaries |
| **Testing** | pytest, httpx | Unit and API integration testing |

---

## Team Responsibilities & Git Branches

Each team member owns a dedicated module and develops on a dedicated feature branch created from `main`:

| Member | Module Ownership | Key Deliverables | Assigned Branch |
| :--- | :--- | :--- | :--- |
| **Member 1** | Dataset Collection, Loading & Validation | Dataset loader (`load_dataset`), schema checks, data dictionary, data-quality inspection | `feature/member1-data-ingestion` |
| **Member 2** | Preprocessing & Feature Engineering | Cleaning, timestamp/service alignment, missing-data reporting, log features, `preprocess_telemetry` | `feature/member2-preprocessing-features` |
| **Member 3** | Anomaly Detection | Transparent statistical baseline, Isolation Forest model, `detect_anomalies`, evaluation metrics | `feature/member3-anomaly-detection` |
| **Member 4** | Root Cause Analysis (RCA) | Evidence-based candidate ranker (`rank_root_causes`), trace/dependency graph (when available), uncertainty notes | `feature/member4-root-cause-analysis` |
| **Member 5 (Shreya)** | FastAPI, SQLite, React Dashboard & Integration | REST API, SQLite persistence, pipeline orchestration (`run_analysis`), React + Recharts UI, end-to-end integration | `feature/member5-backend-dashboard` |

---

## Dataset Strategy

- **Primary Target Dataset:** **RCAEval** (`phamquiluan/RCAEval`, MIT License) — specifically starting with a small pilot slice of **`RE2-OB` (Online Boutique)**, which includes time-series metrics, application logs, distributed traces, and fault-injection timestamps (`inject_time.txt`).
- **Secondary Candidate (Deferred):** **AnoMod** (`10.5281/zenodo.18342898`), deferred until the end-to-end pipeline is verified on RCAEval.
- **Data Sharing Policy:** Raw and processed telemetry files under `data/raw/` and `data/processed/` are git-ignored so the repository stays lightweight. See [data/README.md](data/README.md) for exact folder conventions and how Member 1 shares the pilot subset with the team.

---

## Repository Structure

```text
.
├── backend/                  # FastAPI application, Pydantic schemas, SQLite DB, pipeline orchestration
│   ├── app/
│   │   ├── api/routes/       # Thin REST route handlers
│   │   ├── core/             # Application settings & configuration
│   │   ├── db/               # SQLite connection and ORM models
│   │   ├── schemas/          # Pydantic request/response contracts
│   │   └── services/         # Pipeline orchestration layer
│   ├── tests/                # Backend API and integration tests
│   └── requirements.txt
├── pipeline/                 # Pure Python processing & algorithm modules (independent of FastAPI)
│   ├── common/               # Shared data contracts and canonical schemas
│   ├── ingestion/            # Member 1: Dataset loaders & schema validators
│   ├── preprocessing/        # Member 2: Timestamp alignment, cleaning, quality checks
│   ├── features/             # Member 2: Windowed per-service feature extraction
│   ├── anomaly_detection/    # Member 3: Baseline + Isolation Forest detectors
│   ├── rca/                  # Member 4: Evidence-based RCA ranker & dependency graph
│   └── tests/                # Module-level unit tests
├── frontend/                 # React + Vite + Recharts dashboard
│   ├── src/
│   │   ├── api/              # FastAPI client
│   │   ├── components/       # Charts, tables, status & uncertainty banners
│   │   ├── hooks/            # Data fetching hooks
│   │   ├── pages/            # Overview, Anomaly Details, Analysis History
│   │   └── utils/            # Formatting and state helpers
│   └── README.md
├── data/                     # Git-ignored raw/processed datasets + sharing instructions
│   └── README.md
├── docs/                     # Design & evaluation documentation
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
Follow the instructions in [data/README.md](data/README.md) to place the shared `RE2-OB` pilot cases into `data/raw/rcaeval/RE2-OB/<case_id>/`.

*(Backend run commands and frontend `npm run dev` setup instructions will be added here as Phase 1 and Phase 3 are implemented.)*

---

## 70% Milestone Roadmap

### Core Deliverables
- [x] Phase 0: Repository structure, `.gitignore`, documentation skeleton, and team branches
- [ ] Phase 1: FastAPI + SQLite foundation (`/api/health`, dataset/run schemas) and React shell
- [ ] Phase 2: `RE2-OB` pilot inspection, canonical schema documentation, and frozen module contracts
- [ ] Phase 3: Ingestion (`load_dataset`) and preprocessing/feature engineering (`preprocess_telemetry`)
- [ ] Phase 4: Baseline + Isolation Forest anomaly detection and evidence-based RCA ranker
- [ ] Phase 5: End-to-end orchestration, SQLite persistence, and full React + Recharts dashboard
- [ ] Phase 6: Unit, failure-mode, and end-to-end integration testing

### Out of Scope for Initial Milestone
- Real-time streaming ingestion (e.g., Kafka)
- Kubernetes deployment or distributed task queues
- Deep-learning detectors or LLM-generated explanations
- Production authentication and multi-dataset benchmarking

---

## Collaboration Guidelines

- **Protect `main`:** Do all development on your assigned feature branch and merge changes via reviewed pull requests.
- **Freeze Contracts First:** Any change to shared function signatures or JSON schemas must be updated in [docs/api-contract.md](docs/api-contract.md) and reviewed by affected module owners.
- **Keep Secrets & Raw Data Out of Git:** Never commit `.env` files, API keys, `.db` files, or files under `data/raw/` and `data/processed/`.
- **Report Honestly:** Record missing signals, unavailable ground-truth labels, and observed limitations in [docs/dataset-notes.md](docs/dataset-notes.md) and [docs/experiments.md](docs/experiments.md).

---

## Documentation Index

- [System Architecture](docs/architecture.md)
- [API & Module Contracts (Draft)](docs/api-contract.md)
- [Dataset Notes & Open Decisions](docs/dataset-notes.md)
- [Experiments Log](docs/experiments.md)
- [Data Directory & Sharing Guide](data/README.md)
