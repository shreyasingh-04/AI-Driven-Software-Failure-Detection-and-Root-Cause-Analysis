"""Integration tests for full backend pipeline orchestration and SQLite persistence."""

from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import PROJECT_ROOT, Settings, get_settings
from app.db.database import build_engine, get_db, init_db
from app.main import create_app


def _write_synthetic_case_dir(case_dir: Path, include_traces: bool = False) -> None:
    """Create a small synthetic telemetry case on disk for backend integration tests."""
    case_dir.mkdir(parents=True, exist_ok=True)

    base_ts = 1705354000
    rows = []
    for step in range(20):
        ts = base_ts + step * 60
        is_fault = step >= 15
        rows.append(
            {
                "time": ts,
                "checkoutservice_cpu": 92.0 if is_fault else 18.0 + (step % 3),
                "checkoutservice_latency-50": 480.0 if is_fault else 22.0,
                "frontend_cpu": 25.0 + (step % 2),
                "frontend_latency-50": 110.0 if is_fault else 24.0,
            }
        )
    pd.DataFrame(rows).to_parquet(case_dir / "metrics.parquet", index=False)

    log_rows = [
        {
            "timestamp": base_ts + 15 * 60,
            "container_name": "checkoutservice",
            "message": "ERROR upstream connection failed",
        },
        {
            "timestamp": base_ts + 16 * 60,
            "container_name": "checkoutservice",
            "message": "FATAL timeout waiting for downstream",
        },
    ]
    pd.DataFrame(log_rows).to_parquet(case_dir / "logs.parquet", index=False)

    if include_traces:
        trace_rows = [
            {
                "time": "00:00",
                "traceID": "t1",
                "spanID": "s1",
                "serviceName": "frontendservice",
                "methodName": "POST",
                "operationName": "checkout",
                "parentSpanID": None,
                "startTimeMillis": (base_ts + 60) * 1000,
                "startTime": (base_ts + 60) * 1000000,
                "duration": 15000,
                "statusCode": 0,
            },
            {
                "time": "00:00",
                "traceID": "t1",
                "spanID": "s2",
                "serviceName": "checkoutservice",
                "methodName": "PlaceOrder",
                "operationName": "PlaceOrder",
                "parentSpanID": "s1",
                "startTimeMillis": (base_ts + 60) * 1000,
                "startTime": (base_ts + 60) * 1000000,
                "duration": 12000,
                "statusCode": 0,
            },
        ]
        pd.DataFrame(trace_rows).to_parquet(case_dir / "traces.parquet", index=False)

    (case_dir / "inject_time.txt").write_text(str(base_ts + 15 * 60), encoding="utf-8")


@pytest.mark.parametrize("detector_name", ["baseline_zscore", "isolation_forest"])
def test_end_to_end_pipeline_persists_anomalies_rca_quality_and_timeline(
    client, tmp_path: Path, detector_name: str
):
    """Run full pipeline on a synthetic multi-signal case and verify all persisted endpoints."""
    case_dir = tmp_path / "synthetic_checkout_cpu_1"
    _write_synthetic_case_dir(case_dir, include_traces=False)

    reg_resp = client.post(
        "/api/datasets",
        json={
            "id": "synthetic_case",
            "name": "Synthetic Case",
            "source_path": str(case_dir),
        },
    )
    assert reg_resp.status_code == 201

    run_resp = client.post(
        "/api/analysis-runs",
        json={
            "dataset_id": "synthetic_case",
            "detector_name": detector_name,
            "window_seconds": 60,
        },
    )
    assert run_resp.status_code == 201
    run_data = run_resp.json()
    run_id = run_data["id"]
    assert run_data["status"] == "completed"
    assert run_data["summary"]["records_processed"] == 22
    assert run_data["summary"]["anomaly_count"] >= 1
    assert run_data["summary"]["topology_available"] is False
    assert "traces" in run_data["summary"]["unavailable_signals"]

    anom_resp = client.get(f"/api/analysis-runs/{run_id}/anomalies")
    assert anom_resp.status_code == 200
    anomalies = anom_resp.json()["anomalies"]
    assert len(anomalies) == run_data["summary"]["anomaly_count"]

    rca_resp = client.get(f"/api/analysis-runs/{run_id}/rca")
    assert rca_resp.status_code == 200
    rca_data = rca_resp.json()
    assert len(rca_data["hypotheses"]) == len(anomalies)
    first_hyp = rca_data["hypotheses"][0]
    assert first_hyp["topology_available"] is False
    assert any(
        "unavailable" in u.lower()
        for u in first_hyp["ranked_candidates"][0]["uncertainty"]
    )

    quality_resp = client.get(f"/api/analysis-runs/{run_id}/quality")
    assert quality_resp.status_code == 200
    assert "traces" in quality_resp.json()["unavailable_signals"]

    timeline_resp = client.get(f"/api/analysis-runs/{run_id}/timeline")
    assert timeline_resp.status_code == 200
    timeline_data = timeline_resp.json()
    assert len(timeline_data["points"]) > 0
    assert "checkoutservice" in timeline_data["services"]

    filtered_timeline = client.get(
        f"/api/analysis-runs/{run_id}/timeline?service_id=checkoutservice"
    )
    assert filtered_timeline.status_code == 200
    assert all(
        pt["service_id"] == "checkoutservice"
        for pt in filtered_timeline.json()["points"]
    )


def test_invalid_detector_and_missing_disk_files_handle_errors_cleanly(
    client, tmp_path: Path
):
    """Unsupported detectors and missing raw directories return 4xx without stack traces."""
    client.post(
        "/api/datasets",
        json={
            "id": "missing_files_ds",
            "name": "Missing Files Dataset",
            "source_path": str(tmp_path / "does_not_exist"),
        },
    )

    bad_det = client.post(
        "/api/analysis-runs",
        json={
            "dataset_id": "missing_files_ds",
            "detector_name": "invalid_detector",
        },
    )
    assert bad_det.status_code == 422

    missing_files = client.post(
        "/api/analysis-runs",
        json={
            "dataset_id": "missing_files_ds",
            "detector_name": "baseline_zscore",
        },
    )
    assert missing_files.status_code == 404

    runs_resp = client.get("/api/analysis-runs")
    assert runs_resp.status_code == 200
    runs = runs_resp.json()["runs"]
    assert len(runs) == 1
    assert runs[0]["status"] == "failed"
    assert runs[0]["error_message"]


def test_real_re2ob_pilot_case_end_to_end(tmp_path: Path):
    """Run real RE2-OB case through FastAPI -> pipeline -> SQLite when pilot data exists."""
    re2ob_case = (
        PROJECT_ROOT
        / "data"
        / "raw"
        / "rcaeval"
        / "RE2-OB"
        / "re2ob_checkoutservice_cpu_1"
    )
    if not re2ob_case.is_dir():
        pytest.skip("RE2-OB pilot case not downloaded under data/raw/rcaeval/RE2-OB/")

    db_path = tmp_path / "re2ob_test.db"
    test_engine = build_engine(f"sqlite:///{db_path.as_posix()}")
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine
    )
    init_db(target_engine=test_engine)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings():
        return Settings(
            database_url=f"sqlite:///{db_path.as_posix()}",
            raw_data_dir=PROJECT_ROOT / "data" / "raw",
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    try:
        with TestClient(app) as real_client:
            ds_resp = real_client.get("/api/datasets")
            assert ds_resp.status_code == 200
            ds_ids = {d["id"] for d in ds_resp.json()["datasets"]}
            assert "re2ob_checkoutservice_cpu_1" in ds_ids

            run_resp = real_client.post(
                "/api/analysis-runs",
                json={
                    "dataset_id": "re2ob_checkoutservice_cpu_1",
                    "detector_name": "baseline_zscore",
                    "window_seconds": 60,
                },
            )
            assert run_resp.status_code == 201
            run_data = run_resp.json()
            assert run_data["status"] == "completed"
            assert run_data["summary"]["records_processed"] > 0
            assert run_data["summary"]["topology_available"] is True
            assert run_data["summary"]["topology_edge_count"] > 0
            assert run_data["summary"]["ground_truth_service"] == "checkoutservice"

            run_id = run_data["id"]
            assert real_client.get(f"/api/analysis-runs/{run_id}/quality").status_code == 200
            assert real_client.get(f"/api/analysis-runs/{run_id}/timeline").status_code == 200
            assert real_client.get(f"/api/analysis-runs/{run_id}/anomalies").status_code == 200
            assert real_client.get(f"/api/analysis-runs/{run_id}/rca").status_code == 200
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()
