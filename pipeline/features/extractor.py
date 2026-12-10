"""Feature extraction from aligned per-service, per-window telemetry."""

from __future__ import annotations

from typing import Any

import pandas as pd

from pipeline.common.contracts import (
    FEATURE_TABLE_META_COLUMNS,
    MISSING_INDICATOR_PREFIX,
    OPTIONAL_LABEL_COLUMNS,
)

# Ground-truth / provenance columns that must never leak into model feature columns.
_EXCLUDED_PROVENANCE_AND_GT_COLUMNS: frozenset[str] = frozenset(
    {
        *FEATURE_TABLE_META_COLUMNS,
        *OPTIONAL_LABEL_COLUMNS,
        "case_id",
        "raw_service_names",
        "inject_time",
        "fault_type",
        "repetition",
        "root_cause_text",
        "label_source",
    }
)


def _sort_feature_columns(columns: list[str]) -> list[str]:
    """Order feature columns deterministically by signal family (metrics, logs, traces, other)."""
    metric_cols = sorted(c for c in columns if c.startswith("metric_"))
    log_cols = sorted(c for c in columns if c.startswith("log_"))
    trace_cols = sorted(c for c in columns if c.startswith("trace_"))
    other_cols = sorted(
        c for c in columns if not (c.startswith("metric_") or c.startswith("log_") or c.startswith("trace_"))
    )
    return [*metric_cols, *log_cols, *trace_cols, *other_cols]


def extract_features(
    aligned_df: pd.DataFrame,
    config: dict[str, Any] | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Build a clean, numeric per-service, per-window feature DataFrame.

    Args:
        aligned_df: Window-aligned DataFrame produced by ``align_signal_windows``.
        config: Optional configuration dictionary. Supports:
            - ``include_missing_indicators`` (bool, default True): include ``missing_*`` columns.

    Returns:
        Tuple of ``(feature_df, feature_columns)`` where ``feature_df`` contains one
        row per ``(service_id, window_start, window_end)``, numeric feature columns
        (preserving ``NaN`` for unavailable measurements), and optional ``missing_*``
        integer indicators, with zero ground-truth leakage.
    """
    if not isinstance(aligned_df, pd.DataFrame):
        raise TypeError("aligned_df must be a pandas DataFrame.")

    cfg = config or {}
    include_missing = bool(cfg.get("include_missing_indicators", True))

    missing_meta = [col for col in FEATURE_TABLE_META_COLUMNS if col not in aligned_df.columns]
    if missing_meta:
        raise ValueError(f"aligned_df missing required metadata column(s): {missing_meta}")

    feature_candidates = [
        str(col)
        for col in aligned_df.columns
        if str(col) not in _EXCLUDED_PROVENANCE_AND_GT_COLUMNS
        and not str(col).startswith(MISSING_INDICATOR_PREFIX)
        and not str(col).startswith("_")
        and pd.api.types.is_numeric_dtype(aligned_df[col])
        and not pd.api.types.is_bool_dtype(aligned_df[col])
    ]
    feature_columns = _sort_feature_columns(feature_candidates)

    missing_indicator_cols = (
        sorted(
            str(col)
            for col in aligned_df.columns
            if str(col).startswith(MISSING_INDICATOR_PREFIX)
            and pd.api.types.is_numeric_dtype(aligned_df[col])
            and not pd.api.types.is_bool_dtype(aligned_df[col])
        )
        if include_missing
        else []
    )

    ordered_cols = [*FEATURE_TABLE_META_COLUMNS, *feature_columns, *missing_indicator_cols]
    feature_df = aligned_df[ordered_cols].copy()

    if not feature_df.empty:
        feature_df["service_id"] = feature_df["service_id"].astype(str)
        feature_df["window_start"] = pd.to_datetime(feature_df["window_start"], utc=True).dt.as_unit("ns")
        feature_df["window_end"] = pd.to_datetime(feature_df["window_end"], utc=True).dt.as_unit("ns")

        if feature_df.duplicated(subset=list(FEATURE_TABLE_META_COLUMNS)).any():
            raise ValueError(
                "Duplicate (service_id, window_start, window_end) rows detected in feature_df."
            )

        for col in feature_columns:
            feature_df[col] = pd.to_numeric(feature_df[col], errors="coerce").astype("float64")
        for col in missing_indicator_cols:
            feature_df[col] = pd.to_numeric(feature_df[col], errors="coerce").fillna(1).astype("int64")

        feature_df = feature_df.sort_values(
            ["window_start", "service_id"], kind="mergesort"
        ).reset_index(drop=True)

    return feature_df, feature_columns
