"""Unit and Member 3->4 integration tests for Member 4 RCA using synthetic fixtures."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from pipeline.anomaly_detection import detect_anomalies
from pipeline.rca import rank_root_causes


def _make_propagation_telemetry(include_logs: bool = True) -> pd.DataFrame:
    """Create synthetic multi-service propagation data for RCA testing.

    Fault scenario:
        - Minutes 0..9: healthy baseline across frontend, checkoutservice, db.
        - Minute 10: db latency spikes and log errors elevate (earliest onset).
        - Minute 11: checkoutservice and frontend experience downstream latency/error spikes.
    """
    base = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)
    rng = np.random.default_rng(7)
    rows: list[dict] = []

    for i in range(14):
        start = base + timedelta(minutes=i)
        end = start + timedelta(minutes=1)

        db_fault = i in {10, 11}
        checkout_fault = i == 11
        frontend_fault = i == 11

        for svc, is_fault, lat_base in (
            ("db", db_fault, 12.0),
            ("checkoutservice", checkout_fault, 25.0),
            ("frontend", frontend_fault, 30.0),
        ):
            row = {
                "service_id": svc,
                "window_start": start,
                "window_end": end,
                "latency_mean": float(lat_base * (10.0 if is_fault else 1.0) + rng.uniform(-0.5, 0.5)),
                "error_rate": float(0.35 if is_fault else 0.01 + rng.uniform(-0.002, 0.002)),
            }
            if include_logs:
                row["log_error_count"] = float(40.0 if (svc == "db" and db_fault) else (5.0 if is_fault else 0.0))
            rows.append(row)

    return pd.DataFrame(rows)


def test_rank_root_causes_with_topology_prioritizes_earliest_upstream_dependency() -> None:
    telemetry = _make_propagation_telemetry(include_logs=True)
    # Frontend exhibits an anomaly at minute 11; call graph: frontend -> checkoutservice -> db
    anomalies = [
        {
            "anomaly_id": "anom-0001",
            "service_id": "frontend",
            "start_time": "2025-01-01T00:11:00+00:00",
            "end_time": "2025-01-01T00:12:00+00:00",
            "anomaly_score": 6.5,
            "is_anomaly": True,
            "detector_name": "baseline_zscore",
            "feature_context": {"latency_mean": 300.0},
        }
    ]
    topology = [("frontend", "checkoutservice"), ("checkoutservice", "db")]

    result = rank_root_causes(
        anomalies=anomalies,
        telemetry=telemetry,
        topology=topology,
        config={"lookback_seconds": 120.0, "top_k": 3},
    )

    assert result["evaluation"] is None
    assert result["summary"]["anomaly_count"] == 1
    assert result["summary"]["hypotheses_generated"] == 1
    assert result["summary"]["topology_available"] is True

    hyp = result["hypotheses"][0]
    assert hyp["anomaly_id"] == "anom-0001"
    assert hyp["topology_available"] is True
    assert "not proof of causation" in hyp["diagnosis_note"].lower()

    ranked = hyp["ranked_candidates"]
    assert [c["rank"] for c in ranked] == [1, 2, 3]
    assert ranked[0]["service_id"] == "db"
    assert ranked[0]["score"] > ranked[1]["score"]
    assert "dependency_relevance" in ranked[0]["score_breakdown"]
    assert "temporal_precedence" in ranked[0]["score_breakdown"]
    assert any("before anomaly onset" in ev for ev in ranked[0]["evidence"])


def test_rank_root_causes_without_topology_reports_uncertainty_honestly() -> None:
    telemetry = _make_propagation_telemetry(include_logs=False)
    anomalies = [
        {
            "anomaly_id": "anom-0001",
            "service_id": "frontend",
            "start_time": "2025-01-01T00:11:00+00:00",
            "end_time": "2025-01-01T00:12:00+00:00",
        }
    ]

    result = rank_root_causes(
        anomalies=anomalies,
        telemetry=telemetry,
        topology=None,
        config={"lookback_seconds": 120.0},
    )

    assert result["summary"]["topology_available"] is False
    hyp = result["hypotheses"][0]
    assert hyp["topology_available"] is False

    top_cand = hyp["ranked_candidates"][0]
    assert top_cand["service_id"] == "db"
    assert "dependency_relevance" not in top_cand["score_breakdown"]
    assert "log_error" not in top_cand["score_breakdown"]
    assert any("topology" in u.lower() for u in top_cand["uncertainty"])
    assert any("log" in u.lower() for u in top_cand["uncertainty"])


def test_empty_anomalies_returns_clean_empty_hypotheses() -> None:
    telemetry = _make_propagation_telemetry()
    result = rank_root_causes(anomalies=[], telemetry=telemetry, topology=None)

    assert result["hypotheses"] == []
    assert result["summary"]["anomaly_count"] == 0
    assert result["summary"]["hypotheses_generated"] == 0
    assert result["evaluation"] is None


def test_rca_evaluation_computes_top1_and_top3_when_labels_supplied() -> None:
    telemetry = _make_propagation_telemetry(include_logs=True)
    anomalies = [
        {
            "anomaly_id": "anom-0001",
            "service_id": "frontend",
            "start_time": "2025-01-01T00:11:00+00:00",
            "end_time": "2025-01-01T00:12:00+00:00",
        }
    ]
    topology = {"frontend": ["checkoutservice"], "checkoutservice": ["db"]}

    result = rank_root_causes(
        anomalies=anomalies,
        telemetry=telemetry,
        topology=topology,
        config={"ground_truth_causes": {"anom-0001": "db"}},
    )

    ev = result["evaluation"]
    assert ev is not None
    assert ev["support"] == 1
    assert ev["top_1_accuracy"] == pytest.approx(1.0)
    assert ev["top_3_accuracy"] == pytest.approx(1.0)


def test_member3_detection_output_flows_into_member4_rca() -> None:
    telemetry = _make_propagation_telemetry(include_logs=True)
    detection_result = detect_anomalies(
        telemetry,
        config={
            "detector": "baseline_zscore",
            "train_fraction": 0.6,
            "detector_params": {"zscore_threshold": 3.0},
        },
    )
    assert detection_result["summary"]["anomaly_count"] >= 1

    rca_result = rank_root_causes(
        anomalies=detection_result,
        telemetry=detection_result["window_scores"],
        topology=[("frontend", "checkoutservice"), ("checkoutservice", "db")],
        config={"lookback_seconds": 120.0},
    )

    assert "hypotheses" in rca_result
    assert "summary" in rca_result
    assert len(rca_result["hypotheses"]) == detection_result["summary"]["anomaly_count"]
    for hyp in rca_result["hypotheses"]:
        assert {"anomaly_id", "ranked_candidates", "diagnosis_note", "topology_available"} <= set(hyp.keys())
        for cand in hyp["ranked_candidates"]:
            assert {"service_id", "rank", "score", "evidence", "uncertainty", "score_breakdown"} <= set(cand.keys())
            assert cand["rank"] >= 1
