"""Contract checks for shared pipeline schema constants and TypedDicts."""

from pipeline.common import (
    FEATURE_TABLE_META_COLUMNS,
    MISSING_INDICATOR_PREFIX,
    OPTIONAL_LABEL_COLUMNS,
    SUPPORTED_DETECTORS,
)


def test_canonical_constants_defined() -> None:
    assert FEATURE_TABLE_META_COLUMNS == ("service_id", "window_start", "window_end")
    assert MISSING_INDICATOR_PREFIX == "missing_"
    assert "label" in OPTIONAL_LABEL_COLUMNS
    assert "baseline_zscore" in SUPPORTED_DETECTORS
    assert "isolation_forest" in SUPPORTED_DETECTORS
