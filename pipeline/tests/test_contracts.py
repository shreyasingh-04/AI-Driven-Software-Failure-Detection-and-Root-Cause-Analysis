"""Contract verification tests using clearly labelled synthetic fixtures.

IMPORTANT: Fixtures in this file are synthetic interface checks ONLY.
They do not represent real telemetry, real model outputs, or experimental results.
"""

import pandas as pd
import pytest

from pipeline.common.contracts import (
    validate_detection_result,
    validate_preprocessed_bundle,
    validate_raw_bundle,
    validate_rca_result,
)


@pytest.fixture
def synthetic_raw_bundle():
    """Synthetic interface fixture mimicking Member 1 load_dataset output."""
    metrics_df = pd.DataFrame(
        [
            {"timestamp": "2026-01-01T00:00:00Z", "service_id": "svc-a", "cpu": 0.25},
            {"timestamp": "2026-01-01T00:01:00Z", "service_id": "svc-a", "cpu": 0.91},
        ]
    )
    return {
        "dataset_id": "synthetic_fixture_only",
        "tables": {"metrics": metrics_df},
        "metadata": {
            "dataset_id": "synthetic_fixture_only",
            "available_signals": ["metric"],
            "unavailable_signals": ["log", "trace"],
            "notes": ["SYNTHETIC INTERFACE FIXTURE ONLY"],
        },
    }


def test_raw_bundle_contract_accepts_valid_and_rejects_missing_keys(
    synthetic_raw_bundle,
):
    validate_raw_bundle(synthetic_raw_bundle)

    broken = dict(synthetic_raw_bundle)
    del broken["tables"]
    with pytest.raises(ValueError, match="missing required keys"):
        validate_raw_bundle(broken)


def test_preprocessed_bundle_contract(synthetic_raw_bundle):
    feature_df = synthetic_raw_bundle["tables"]["metrics"].copy()
    preprocessed = {
        "aligned_df": feature_df,
        "feature_df": feature_df,
        "quality_report": {
            "missingness": {"log": 1.0, "trace": 1.0},
            "parse_errors": 0,
            "duplicate_count": 0,
            "out_of_order_count": 0,
            "unavailable_signals": ["log", "trace"],
            "notes": ["SYNTHETIC INTERFACE FIXTURE ONLY"],
        },
        "metadata": {"window_size": "1min"},
    }
    validate_preprocessed_bundle(preprocessed)


def test_detection_and_rca_contracts():
    detection = {
        "detector_name": "synthetic_contract_stub",
        "anomalies": [
            {
                "anomaly_id": "anom-001",
                "service_id": "svc-a",
                "start_time": "2026-01-01T00:01:00Z",
                "end_time": "2026-01-01T00:02:00Z",
                "anomaly_score": 0.85,
                "is_anomaly": True,
                "detector_name": "synthetic_contract_stub",
                "feature_summary": {"cpu_mean": 0.91},
            }
        ],
        "scored_df": pd.DataFrame(),
        "summary": {"anomaly_count": 1},
        "evaluation": None,
    }
    validate_detection_result(detection)

    rca = {
        "hypotheses": [
            {
                "anomaly_id": "anom-001",
                "ranked_candidates": [
                    {
                        "service_id": "svc-a",
                        "rank": 1,
                        "score": 0.8,
                        "evidence": ["SYNTHETIC FIXTURE: metric spike observed"],
                        "uncertainty": ["Trace and log signals unavailable"],
                        "score_breakdown": {"metric_deviation": 0.8},
                    }
                ],
                "diagnosis_note": "Ranked hypothesis; not proof of causation.",
                "topology_available": False,
            }
        ],
        "summary": {"anomalies_analyzed": 1},
    }
    validate_rca_result(rca)

    bad_rca = {
        "hypotheses": [
            {
                "anomaly_id": "anom-001",
                "ranked_candidates": [
                    {
                        "service_id": "svc-a",
                        "rank": 0,
                        "score": 0.8,
                        "evidence": [],
                        "uncertainty": [],
                        "score_breakdown": {},
                    }
                ],
                "diagnosis_note": "Ranked hypothesis; not proof of causation.",
                "topology_available": False,
            }
        ],
        "summary": {},
    }
    with pytest.raises(ValueError, match="rank"):
        validate_rca_result(bad_rca)
