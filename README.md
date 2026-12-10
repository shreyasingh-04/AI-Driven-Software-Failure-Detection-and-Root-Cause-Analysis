# Software Failure Detection and Root Cause Analysis

## Overview

Modern software applications generate large volumes of operational data through application logs, performance metrics, and distributed traces. Analysing this information manually can be difficult, particularly in distributed environments where a failure in one component may affect the behaviour of several other services.

**Software Failure Detection and Root Cause Analysis** is a proposed AI-driven framework designed to analyse software telemetry, identify abnormal system behaviour, and determine the components that are most likely responsible for detected failures.

The system follows a modular approach that combines data preprocessing, anomaly detection, and evidence-based root cause analysis. It moves beyond simply identifying unusual behaviour by examining supporting information across available telemetry sources and ranking possible causes.

The framework also accounts for incomplete, inconsistent, noisy, and time-delayed monitoring data. Its diagnostic outputs include supporting evidence, data-quality information, and explicit uncertainty to make the analysis transparent and interpretable.

---

## Table of Contents

- [Problem Statement](#problem-statement)
- [Objectives](#objectives)
- [Proposed System Architecture](#proposed-system-architecture)
- [System Modules](#system-modules)
- [Technology Stack](#technology-stack)
- [Proposed Dataset Sources](#proposed-dataset-sources)
- [Evaluation Methodology](#evaluation-methodology)
- [Repository Structure](#repository-structure)
- [Development Workflow & Team Branches](#development-workflow--team-branches)
- [Getting Started](#getting-started)
- [Current Development Status](#current-development-status)
- [Limitations and Future Scope](#limitations-and-future-scope)
- [Project Goal](#project-goal)

---

## Problem Statement

Traditional monitoring systems can identify unusual system activity, such as increased response times, rising error rates, abnormal resource utilisation, and application errors. However, identifying an anomaly does not necessarily explain why it occurred.

In distributed software systems, the component exhibiting abnormal behaviour may not be the component where the original fault occurred. Dependencies between services, differences in timestamps, incomplete telemetry, and changing workloads make root cause identification challenging.

This project addresses the problem of connecting anomaly detection with systematic root cause analysis using synchronised operational data.

---

## Objectives

- Analyse software logs, performance metrics, and distributed traces where available.
- Develop preprocessing techniques to validate, clean, and synchronise heterogeneous telemetry.
- Extract meaningful features from operational data for anomaly detection.
- Identify unusual system behaviour using baseline and machine learning-based detection methods.
- Analyse temporal and inter-service relationships to identify potentially responsible components.
- Rank root cause hypotheses using available evidence rather than relying on anomaly scores alone.
- Represent uncertainty, missing information, and data-quality limitations in diagnostic outputs.
- Provide a centralised dashboard for viewing detected anomalies and their supporting diagnostic information.
- Establish a repeatable evaluation methodology for measuring detection and localisation performance.

---

## Proposed System Architecture

The framework follows a modular telemetry-to-diagnosis pipeline.

```text
       Software Telemetry
    ┌─────────────────────────┐
    │ Application Logs        │
    │ Performance Metrics     │
    │ Distributed Traces      │
    └────────────┬────────────┘
                 │
                 ▼
    ┌─────────────────────────┐
    │ Data Ingestion          │
    │ Validation and Loading  │
    └────────────┬────────────┘
                 │
                 ▼
    ┌─────────────────────────┐
    │ Preprocessing           │
    │ Parsing and Alignment   │
    │ Feature Engineering     │
    └────────────┬────────────┘
                 │
                 ▼
    ┌─────────────────────────┐
    │ Anomaly Detection       │
    │ Baseline and ML Models  │
    └────────────┬────────────┘
                 │
                 ▼
    ┌─────────────────────────┐
    │ Root Cause Analysis     │
    │ Evidence-Based Ranking  │
    └────────────┬────────────┘
                 │
                 ▼
    ┌─────────────────────────┐
    │ FastAPI Backend         │
    │ Orchestration and APIs  │
    └────────────┬────────────┘
                 │
          ┌──────┴──────┐
          ▼             ▼
    ┌───────────┐  ┌────────────┐
    │ SQLite    │  │ React      │
    │ Storage   │  │ Dashboard  │
    └───────────┘  └────────────┘
```

*This architecture represents the proposed system workflow. Individual components are being developed and integrated in stages.*

---

## System Modules

### 1. Data Ingestion and Validation

Responsible for loading telemetry data from the selected dataset or supported data sources.

Expected input categories include:

- **Application logs:** Error messages, event records, timestamps, and service identifiers.
- **Performance metrics:** Response time, latency, error rates, CPU utilisation, and memory utilisation.
- **Distributed traces:** Request paths and service interaction information, where available.

The ingestion module validates input formats, inspects available fields, identifies missing information, and preserves dataset metadata without fabricating unavailable signals.

### 2. Data Preprocessing and Feature Engineering

Raw telemetry may contain inconsistent timestamps, duplicate records, missing values, and noisy observations.

The preprocessing module:

- Validates data schemas and field types.
- Parses and standardises timestamps.
- Identifies duplicate, out-of-order, and invalid records.
- Aligns observations using timestamps and service identifiers where possible.
- Handles missing values without silently treating unavailable telemetry as normal behaviour.
- Extracts per-service, per-window features from logs and performance metrics.
- Generates a structured, analysis-ready table for downstream detection.

Data-quality metadata is retained so input limitations are surfaced during diagnosis.

### 3. Anomaly Detection

Identifies observations or time intervals that deviate from expected system behaviour.

The proposed approach includes:

- Establishing a transparent statistical or threshold-based baseline.
- Evaluating `IsolationForest` and related machine learning detection methods where the data supports them.
- Generating anomaly labels and scores alongside preserved feature context.
- Recording timestamps, time windows, service identifiers, and detector metadata.

Detection methods are evaluated using documented data splits to prevent time-series data leakage.

### 4. Root Cause Analysis

Anomaly detection identifies unusual behaviour, whereas Root Cause Analysis (RCA) investigates which components may have contributed to that behaviour.

For each detected anomalous interval, the RCA module examines available evidence, including:

- Temporal proximity between events and anomalies.
- Co-occurring application log errors.
- Changes in performance metrics across services.
- Service dependencies and relationships (represented with NetworkX where trace or topology data exists).
- Distributed trace paths, where available.

The module ranks candidate components based on normalized evidence contributions and returns ranked hypotheses with supporting evidence, uncertainty notes, and missing-signal warnings. A ranked candidate represents a diagnostic hypothesis and does not independently establish causation.

### 5. Backend and Data Persistence

The backend connects the analytical modules and exposes REST APIs for the frontend.

FastAPI coordinates the analysis workflow (`backend/app/services/`), while SQLite (`backend/app/db/`) stores:

- Dataset and analysis metadata.
- Analysis execution status and timestamps.
- Detected anomalies and feature summaries.
- Root cause candidates, supporting evidence, and uncertainty.
- Data-quality summaries.

Route handlers remain thin and decoupled from analytical algorithm implementations inside `pipeline/`.

### 6. Diagnostic Dashboard

The frontend (`frontend/`) provides a centralised interface for exploring analysis results:

- **System Overview:** Summary of analysis runs, processed records, and detected anomalies.
- **Anomaly Timeline:** Interactive Recharts visualisation of metrics and anomalous intervals.
- **Anomaly Details:** Timestamps, affected services, scores, related logs (where available), and feature context.
- **Root Cause Analysis:** Ranked candidate components with scores, supporting evidence, and uncertainty indicators.
- **Data Quality Information:** Missing telemetry, parsing issues, and input limitations.
- **Analysis History:** Previously executed analysis runs and their results.

---

## Technology Stack

The following technologies are planned for the implementation:

| Technology | Purpose |
|---|---|
| Python 3.12+ | Core processing, analytical modules, and backend |
| Pandas & NumPy | Telemetry manipulation, alignment, and preprocessing |
| PyArrow | Parquet and tabular dataset reading |
| Scikit-learn | Machine learning and anomaly detection (`IsolationForest`) |
| NetworkX *(optional)* | Dependency graph representation when trace/topology data is available |
| FastAPI & Pydantic | REST APIs, request/response validation, and OpenAPI documentation |
| SQLite & SQLAlchemy | Local relational persistence |
| React & Vite | Frontend dashboard application |
| Recharts | Time-series and summary data visualisations |
| pytest & httpx | Unit, module contract, and API integration testing |

---

## Proposed Dataset Sources

The project investigates publicly available datasets containing software telemetry and failure information:

- **RCAEval:** A benchmark for evaluating root cause analysis in microservice environments using multi-source telemetry (`metrics`, `logs`, `traces`, and fault-injection onset timestamps). Selected as the primary target dataset, starting with a small pilot subset of `RE2-OB` (Online Boutique).
- **AnoMod:** A multimodal microservice dataset spanning logs, metrics, traces, API responses, and code coverage reports, considered as a secondary dataset for later evaluation.

The actual signals and labels available in the selected dataset determine which analytical and evaluation methods can be validly applied. Large raw and processed datasets are kept outside Git; see [data/README.md](data/README.md) for local layout and team sharing instructions.

---

## Evaluation Methodology

The framework will be evaluated using documented datasets, consistent experimental procedures, and suitable performance metrics.

### Anomaly Detection

- **Precision:** Proportion of detected anomalies that are actual anomalies.
- **Recall:** Proportion of actual anomalies successfully detected.
- **F1-Score:** Harmonic mean of precision and recall.
- **False Positive Rate:** Proportion of normal observations incorrectly identified as anomalous.
- **Detection Delay:** Time taken to identify an anomaly after its onset, when onset information is available.

### Root Cause Analysis

Where reliable ground-truth root cause labels are available:

- **Top-1 Accuracy:** Whether the correct root cause is ranked first.
- **Top-3 Accuracy:** Whether the correct root cause appears among the three highest-ranked candidates.

Evaluations will also document dataset composition, available signals, fault types, label granularity, preprocessing decisions, and known limitations. Performance results will be reported only after experiments have been executed.

---

## Repository Structure

The repository is organised into independent modules to support parallel development and clean integration:

```text
.
├── backend/
│   ├── app/
│   │   ├── api/routes/       # Thin FastAPI route handlers
│   │   ├── core/             # Configuration & application settings
│   │   ├── db/               # SQLite connection & SQLAlchemy models
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── services/         # Pipeline orchestration layer
│   │   └── main.py           # FastAPI entry point (planned)
│   ├── tests/                # Backend API & integration tests
│   └── requirements.txt
│
├── pipeline/
│   ├── common/               # Shared module contracts & canonical schemas
│   ├── ingestion/            # Dataset loading & schema validation
│   ├── preprocessing/        # Cleaning, timestamp alignment, quality checks
│   ├── features/             # Per-service, per-window feature extraction
│   ├── anomaly_detection/    # Baseline & ML anomaly detectors
│   ├── rca/                  # Evidence-based RCA ranker & dependency graph
│   └── tests/                # Pipeline unit tests
│
├── frontend/
│   ├── src/
│   │   ├── api/              # FastAPI REST client
│   │   ├── components/       # Charts, tables, status & uncertainty views
│   │   ├── hooks/            # Data fetching hooks
│   │   ├── pages/            # Dashboard pages
│   │   └── utils/            # Formatting & helper utilities
│   └── README.md
│
├── data/
│   ├── raw/                  # Git-ignored raw dataset files
│   ├── processed/            # Git-ignored processed feature outputs
│   └── README.md             # Dataset layout & sharing guide
│
├── docs/
│   ├── architecture.md       # System architecture notes
│   ├── api-contract.md       # REST & Python module interface contracts
│   ├── dataset-notes.md      # Dataset schema & validation findings
│   └── experiments.md        # Recorded experimental runs & metrics
│
├── .gitignore
└── README.md
```

---

## Development Workflow & Team Branches

Development is divided into sequential and parallel stages across dedicated feature branches branched from `main`:

| Stage / Module | Responsibility | Branch |
|---|---|---|
| **1. Data Ingestion & Validation** | Dataset collection, loading, schema checks, and data dictionary | `feature/member1-data-ingestion` |
| **2. Preprocessing & Feature Engineering** | Cleaning, timestamp/service alignment, missing-data handling, and feature extraction | `feature/member2-preprocessing-features` |
| **3. Anomaly Detection** | Statistical baseline, Isolation Forest experiments, and detection evaluation | `feature/member3-anomaly-detection` |
| **4. Root Cause Analysis** | Dependency graph (where supported), evidence-based ranking, and uncertainty reporting | `feature/member4-root-cause-analysis` |
| **5. Backend, Dashboard & Integration** | FastAPI REST APIs, SQLite persistence, React + Recharts UI, and end-to-end integration | `feature/member5-backend-dashboard` |

### Workflow Stages

1. **Dataset Preparation:** Select the initial dataset subset, inspect its schema, and validate available telemetry.
2. **Contract Alignment:** Freeze module input/output contracts in [docs/api-contract.md](docs/api-contract.md).
3. **Preprocessing:** Implement data cleaning, timestamp alignment, and feature extraction.
4. **Anomaly Detection:** Establish a transparent baseline and evaluate ML-based detection methods.
5. **Root Cause Analysis:** Implement evidence-based candidate ranking using available telemetry and dependency context.
6. **Backend & Persistence:** Build REST APIs, pipeline orchestration, and SQLite storage.
7. **Frontend Dashboard:** Build the React + Recharts dashboard and connect it to FastAPI.
8. **Integration & Evaluation:** Connect all modules, run end-to-end tests (including failure/missing-data cases), and document results.

### Collaboration Rules

- Keep `main` clean; commit work on the assigned feature branch and merge through reviewed pull requests.
- Never commit raw datasets (`data/raw/`), processed outputs (`data/processed/`), SQLite database files (`.db`), or `.env` secrets.
- Update [docs/api-contract.md](docs/api-contract.md) before modifying shared module interfaces or API response schemas.

---

## Getting Started

### Prerequisites

- **Python 3.12+**
- **Node.js 20+** and **npm**
- **Git**

### 1. Clone the Repository & Switch to a Feature Branch

```bash
git clone https://github.com/shreyasingh-04/AI-Driven-Software-Failure-Detection-and-Root-Cause-Analysis.git
cd AI-Driven-Software-Failure-Detection-and-Root-Cause-Analysis

# Example: switch to a module branch
git checkout feature/member1-data-ingestion
```

### 2. Create a Python Virtual Environment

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

### 3. Start the Backend Server (FastAPI)

From `backend/` (with `.venv` activated):

```powershell
cd backend
uvicorn app.main:app --reload --port 8000
```

- Health check: `http://127.0.0.1:8000/api/health`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

Run backend tests from `backend/`:

```powershell
pytest
```

### 4. Start the Frontend Dashboard (React + Vite)

From `frontend/`:

```powershell
cd frontend
npm install
npm run dev
```

The Vite dev server runs at `http://localhost:5173` and proxies `/api` requests to the FastAPI backend (`http://127.0.0.1:8000`).

### 5. Prepare Local Dataset Files

Follow [data/README.md](data/README.md) to download or extract the `RE2-OB` pilot cases into `data/raw/rcaeval/RE2-OB/`.

---

## Current Development Status

The core end-to-end prototype is implemented across all five team modules:

- **Ingestion & Validation (`pipeline/ingestion/`):** Loads and validates local `RCAEval` `RE2-OB` cases with ground-truth isolation.
- **Preprocessing & Features (`pipeline/preprocessing/`, `pipeline/features/`):** Aligns metrics, logs, and traces into UTC time windows, builds feature tables, and generates data-quality reports.
- **Anomaly Detection (`pipeline/anomaly_detection/`):** Implements `baseline_zscore` and `isolation_forest` with chronological train/eval splitting.
- **Root Cause Analysis (`pipeline/rca/`):** Ranks candidate services using normalized metric, temporal, log, and optional trace-derived NetworkX topology evidence with explicit uncertainty.
- **Backend, Persistence & Dashboard (`backend/`, `frontend/`):** FastAPI orchestration (`pipeline_service.py`), SQLite persistence (`datasets`, `analysis_runs`, `anomalies`, `rca_candidates`, `data_quality_reports`, `window_scores`), and interactive React + Vite + Recharts dashboard.

Initial measured pilot runs on the 6 `RE2-OB` cases are recorded in [docs/experiments.md](docs/experiments.md).

---

## Limitations and Future Scope

The effectiveness of the framework depends on the quality, completeness, and synchronisation of the available telemetry.

Potential limitations include:

- Missing or delayed monitoring information.
- Inconsistent timestamps and service identifiers across telemetry sources.
- False positives and missed anomalies.
- Limited availability of verified root cause labels.
- Difficulty distinguishing correlation from actual causation.
- Behavioural differences across software systems and workloads.

Future enhancements may include:

- Real-time telemetry ingestion and continuous monitoring.
- Advanced multivariate and sequence-based anomaly detection.
- More sophisticated causal inference techniques.
- Improved cross-signal analysis and adaptive evidence weighting.
- Support for additional datasets and software environments.
- More detailed and interpretable diagnostic explanations.

---

## Project Goal

The primary goal is to develop a reproducible, modular system that connects software telemetry analysis with evidence-based root cause diagnosis.

By combining anomaly detection, temporal analysis, service-level relationships, and transparent cause ranking, the framework aims to make software failure investigation structured and understandable—providing clear evidence about **where abnormal behaviour occurred, which components may be responsible, and why those components were ranked as potential causes.**

---

## Documentation Index

- [System Architecture](docs/architecture.md)
- [API & Module Contracts (Draft)](docs/api-contract.md)
- [Dataset Notes & Open Decisions](docs/dataset-notes.md)
- [Experiments Log](docs/experiments.md)
- [Data Directory & Sharing Guide](data/README.md)
