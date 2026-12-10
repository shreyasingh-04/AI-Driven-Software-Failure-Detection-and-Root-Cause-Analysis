"""Tests for FastAPI foundation, health check, CORS, and dataset registration."""


def test_health_check(client):
    """GET /api/health returns 200 and reports SQLite connectivity."""
    response = client.get(
        "/api/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_datasets_empty_then_register_and_conflict(client):
    """Datasets can be registered once and duplicate IDs return HTTP 409."""
    empty_resp = client.get("/api/datasets")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {"datasets": []}

    payload = {
        "id": "rcaeval_re2_ob_pilot",
        "name": "RCAEval RE2-OB Pilot",
        "description": "Pilot subset placeholder",
        "source_path": "data/raw/rcaeval/RE2-OB",
    }
    create_resp = client.post("/api/datasets", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["id"] == payload["id"]
    assert created["name"] == payload["name"]

    list_resp = client.get("/api/datasets")
    assert list_resp.status_code == 200
    assert len(list_resp.json()["datasets"]) == 1

    dup_resp = client.post("/api/datasets", json=payload)
    assert dup_resp.status_code == 409


def test_missing_dataset_and_missing_run_errors(client):
    """Requests referencing unknown datasets or run IDs return HTTP 404."""
    missing_ds_resp = client.post(
        "/api/analysis-runs",
        json={"dataset_id": "nonexistent", "detector_name": "baseline_zscore"},
    )
    assert missing_ds_resp.status_code == 404

    for suffix in ("", "/anomalies", "/rca", "/quality", "/timeline"):
        resp = client.get(f"/api/analysis-runs/run-missing{suffix}")
        assert resp.status_code == 404
