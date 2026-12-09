# Frontend Dashboard (React + Vite + Recharts)

## Overview

Application shell wired to the FastAPI backend (`/api/health`, `/api/datasets`, `/api/analysis-runs`). Full Recharts anomaly timelines, anomaly detail views, RCA hypothesis rankings, and data-quality warnings will be connected once the `pipeline/` modules are integrated.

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
