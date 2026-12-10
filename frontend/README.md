# Frontend Dashboard (React + Vite + Recharts)

## Overview

Interactive telemetry-to-diagnosis dashboard connected to FastAPI (`/api/health`, `/api/datasets`, `/api/analysis-runs`, `/anomalies`, `/rca`, `/quality`, `/timeline`).

Includes:
- **System Connectivity & Run Controls:** Select a discovered `RE2-OB` case or custom dataset, detector (`baseline_zscore` or `isolation_forest`), and window size (`30s`, `60s`, `120s`).
- **Overview:** Processed records, analyzed windows, anomaly count, affected services, trace dependency status, and data-quality warnings.
- **Anomaly Timeline (Recharts):** Service-filterable anomaly score and telemetry metric charts with fault-onset marker and anomaly table.
- **Anomaly Details & Root Cause Analysis:** Feature values, missing-feature notes, ranked RCA candidates, score breakdown, supporting evidence, uncertainty notes, and causal disclaimer.
- **Data Quality & Analysis History:** Missingness table, parse/duplicate/out-of-order counts, preprocessing notes, and clickable run history from SQLite.

## Local Setup & Development

From `frontend/`:

```powershell
npm install
npm run dev
```

The Vite dev server runs at `http://localhost:5173` and proxies `/api/*` requests to `http://127.0.0.1:8000` (configured in `vite.config.js`).

## Production Build Check

```powershell
npm run build
```
