# Data Directory & Sharing Guide

> **Important:** Raw and processed telemetry files inside `data/raw/` and `data/processed/` are **git-ignored**. Never commit large dataset archives to GitHub.

---

## Primary Dataset Target: RCAEval (`RE2-OB` Pilot Subset)

- **Source:** [phamquiluan/RCAEval](https://github.com/phamquiluan/RCAEval) (MIT License)
- **Hugging Face Parquet Mirror:** `phamquiluan/RCAEval`
- **Target First Subset:** `RE2-OB` (Online Boutique microservice system — includes metrics, logs, traces, and `inject_time.txt`)
- **Initial Pilot Goal:** Download **3–6 failure cases** across distinct fault types (e.g., CPU, memory, network delay/loss, socket) before scaling to the full 90-case `RE2-OB` suite.

*(Secondary candidate `AnoMod` is deferred until the first end-to-end milestone works on RCAEval.)*

---

## Expected Local Directory Layout

All teammates should keep raw data in the same relative path so Member 1's loader works identically on every machine:

```text
data/
├── raw/
│   └── rcaeval/
│       └── RE2-OB/
│           └── <case_id>/
│               ├── metrics.parquet (or metrics.csv)
│               ├── logs.parquet (or logs.csv)
│               ├── traces.parquet (or traces.csv)
│               └── inject_time.txt
├── processed/
│   └── <run_or_dataset_id>/
└── README.md
```

---

## How the Team Shares the Dataset (Choose One)

### Option A — Selective Download (Recommended)
Once Member 1 confirms the exact Hugging Face file patterns for the `RE2-OB` pilot cases, every teammate can pull only those cases via `huggingface_hub` into `data/raw/rcaeval/` without downloading the full ~3.4 GB Parquet repo or ~38 GB raw archive.

### Option B — Shared Zip Archive (One Person Downloads)
1. Member 1 downloads the `RE2-OB` pilot cases (or full `RE2-OB` subset) into `data/raw/rcaeval/RE2-OB/`.
2. Member 1 zips the `rcaeval/` folder and shares it via Google Drive / OneDrive.
3. Other teammates extract the zip into `data/raw/` so the path becomes `data/raw/rcaeval/RE2-OB/<case_id>/`.

*(Exact pilot case IDs, column names, and schema mappings will be documented by Member 1 & Member 2 in `docs/dataset-notes.md` once inspected.)*
