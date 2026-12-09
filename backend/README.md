# Backend Service (FastAPI + SQLite)

## Overview

- `app/core/config.py`: Application settings, SQLite path, and CORS origins (`http://localhost:5173`).
- `app/db/database.py` & `app/db/models.py`: SQLite engine/session setup and initial ORM models (`datasets`, `analysis_runs`).
- `app/schemas/`: Pydantic request and response models.
- `app/services/`: Service layer for health checks, dataset metadata, and analysis run persistence.
- `app/api/routes/`: Thin FastAPI endpoints (`/api/health`, `/api/datasets`, `/api/analysis-runs`).

## How to Run Locally

From the repository root (with `.venv` activated and `backend/requirements.txt` installed):

```powershell
cd backend
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs will be available at `http://127.0.0.1:8000/docs`.

## Running Tests

From `backend/`:

```powershell
pytest
```
