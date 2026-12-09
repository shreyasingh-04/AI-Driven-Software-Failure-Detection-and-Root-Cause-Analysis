"""Contract checks for shared pipeline constants and structural validators.

IMPORTANT: Synthetic fixtures in this file are interface checks ONLY.
They do not represent real telemetry, real model outputs, or experimental results.
"""

import pandas as pd
import pytest

from pipeline.common import (
    FEATURE_TABLE_META_COLUMNS,
    MISSING_INDICATOR_PREFIX,
    OPTIONAL_LABEL_COLUMNS,
    SUPPORTED_DETECTORS,
)
from pipeline.common.contracts import (
    validate_detection_result,
    validate_preprocessed_bundle,
    validate_raw_bundle,
    validate_rca_result,
)


def test_canonical_constants_defined() -> None:
    assert FEATURE_TABLE_META_COLUMNS == ("service_id", "window_start", "window_end")
    assert MISSING_INDICATOR_PREFIX == "missing_"
    assert "label" in OPTIONAL_LABEL_COLUMNS
    assert "baseline_zscore" in SUPPORTED_DETECTORS
    assert "isolation_forest" in SUPPORTED_DETECTORS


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
) -> None:
    validate_raw_bundle(synthetic_raw_bundle)

    broken = dict(synthetic_raw_bundle)
    del broken["tables"]
    with pytest.raises(ValueError, match="missing required keys"):
        validate_raw_bundle(broken)


def test_preprocessed_bundle_contract(synthetic_raw_bundle) -> None:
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


def test_detection_and_rca_contracts() -> None:
    detection = {
        "detector_name": "baseline_zscore",
        "status": "completed",
        "config_used": {"detector": "baseline_zscore"},
        "summary": {
            "total_windows": 2,
            "anomaly_count": 1,
            "services_affected": ["svc-a"],
            "feature_columns_used": ["cpu"],
            "skipped_missing_rows": 0,
        },
        "anomalies": [
            {
                "anomaly_id": "anom-0001",
                "service_id": "svc-a",
                "start_time": "2026-01-01T00:01:00+00:00",
                "end_time": "2026-01-01T00:02:00+00:00",
                "anomaly_score": 4.2,
                "is_anomaly": True,
                "detector_name": "baseline_zscore",
                "feature_context": {"cpu": 0.91},
                "missing_features": [],
            }
        ],
        "window_scores": [],
        "evaluation": None,
        "warnings": [],
    }
    validate_detection_result(detection)

    rca = {
        "hypotheses": [
            {
                "anomaly_id": "anom-0001",
                "ranked_candidates": [
                    {
                        "service_id": "svc-a",
                        "rank": 1,
                        "score": 0.8,
                        "evidence": ["SYNTHETIC FIXTURE: metric spike observed"],
                        "uncertainty": ["Trace and log signals unavailable"],
                    }
                ],
                "diagnosis_note": "Ranked hypothesis; not proof of causation.",
            }
        ],
        "summary": {"anomalies_analyzed": 1},
    }
    validate_rca_result(rca)

    bad_rca = {
        "hypotheses": [
            {
                "anomaly_id": "anom-0001",
                "ranked_candidates": [
                    {
                        "service_id": "svc-a",
                        "rank": 0,
                        "score": 0.8,
                        "evidence": [],
                        "uncertainty": [],
                    }
                ],
                "diagnosis_note": "Ranked hypothesis; not proof of causation.",
            }
        ],
        "summary": {},
    }
    with pytest.raises(ValueError, match="rank"):
        validate_rca_result(bad_rca)
