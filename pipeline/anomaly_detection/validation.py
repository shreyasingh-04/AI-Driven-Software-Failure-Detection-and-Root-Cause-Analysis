"""Input validation, feature selection, and chronological splitting for anomaly detection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from pipeline.common.contracts import (
    MISSING_INDICATOR_PREFIX,
    OPTIONAL_LABEL_COLUMNS,
)


REQUIRED_INPUT_COLUMNS: tuple[str, ...] = ("service_id", "window_start")


@dataclass(frozen=True)
class PreparedFeatures:
    """Validated, chronologically sorted feature table and metadata."""

    df: pd.DataFrame
    feature_columns: list[str]
    service_col: str
    start_col: str
    end_col: str
    label_col: str | None
    warnings: list[str]


def _format_iso_utc(ts: pd.Timestamp) -> str:
    """Format a UTC-aware pandas Timestamp as an ISO-8601 string."""
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    else:
        ts = ts.tz_convert("UTC")
    return ts.isoformat()


def validate_and_prepare_features(
    feature_df: pd.DataFrame,
    config: dict[str, Any],
) -> PreparedFeatures:
    """Validate feature_df schema, parse UTC timestamps, and resolve feature columns.

    Raises:
        TypeError: If ``feature_df`` is not a pandas DataFrame.
        ValueError: If required columns, timestamps, or numeric features are invalid.
    """
    if not isinstance(feature_df, pd.DataFrame):
        raise TypeError("feature_df must be a pandas DataFrame.")

    service_col = str(config.get("service_col", "service_id"))
    start_col = str(config.get("timestamp_col", "window_start"))
    end_col = str(config.get("window_end_col", "window_end"))
    label_col_cfg = config.get("label_column", "label")
    label_col = str(label_col_cfg) if label_col_cfg else None

    missing_required = [
        col for col in (service_col, start_col) if col not in feature_df.columns
    ]
    if missing_required:
        raise ValueError(
            f"feature_df is missing required column(s): {', '.join(missing_required)}"
        )

    warnings: list[str] = []
    df = feature_df.copy()

    if end_col not in df.columns:
        df[end_col] = df[start_col]
        warnings.append(
            f"Column '{end_col}' not provided; using '{start_col}' as window end."
        )

    if df.empty:
        requested = config.get("feature_columns")
        feature_cols = list(requested) if requested else []
        return PreparedFeatures(
            df=df,
            feature_columns=feature_cols,
            service_col=service_col,
            start_col=start_col,
            end_col=end_col,
            label_col=label_col if label_col and label_col in df.columns else None,
            warnings=warnings,
        )

    if df[service_col].isna().any():
        raise ValueError(f"Column '{service_col}' contains missing values.")
    df[service_col] = df[service_col].astype(str)

    parsed_start = pd.to_datetime(df[start_col], utc=True, errors="coerce")
    if parsed_start.isna().any():
        raise ValueError(f"Column '{start_col}' contains unparseable timestamps.")
    df[start_col] = parsed_start

    parsed_end = pd.to_datetime(df[end_col], utc=True, errors="coerce")
    if parsed_end.isna().any():
        raise ValueError(f"Column '{end_col}' contains unparseable timestamps.")
    df[end_col] = parsed_end

    excluded_cols = {
        service_col,
        start_col,
        end_col,
        *OPTIONAL_LABEL_COLUMNS,
    }
    if label_col:
        excluded_cols.add(label_col)

    requested_features = config.get("feature_columns")
    if requested_features is not None:
        feature_columns = list(requested_features)
        missing_features = [c for c in feature_columns if c not in df.columns]
        if missing_features:
            raise ValueError(
                f"Configured feature_columns not found: {', '.join(missing_features)}"
            )
        non_numeric = [
            c for c in feature_columns if not pd.api.types.is_numeric_dtype(df[c])
        ]
        if non_numeric:
            raise ValueError(
                f"Configured feature_columns must be numeric: {', '.join(non_numeric)}"
            )
    else:
        feature_columns = [
            col
            for col in df.columns
            if col not in excluded_cols
            and not col.startswith(MISSING_INDICATOR_PREFIX)
            and pd.api.types.is_numeric_dtype(df[col])
            and not pd.api.types.is_bool_dtype(df[col])
        ]

    if not feature_columns:
        raise ValueError("No numeric feature columns available for anomaly detection.")

    # Replace infinities with NaN so downstream scorers treat them as unavailable.
    inf_mask = np.isinf(df[feature_columns].to_numpy(dtype=float))
    if inf_mask.any():
        df[feature_columns] = df[feature_columns].replace([np.inf, -np.inf], np.nan)
        warnings.append("Infinite values in feature columns were converted to NaN.")

    df = df.sort_values([start_col, service_col], kind="mergesort").reset_index(drop=True)
    resolved_label = label_col if label_col and label_col in df.columns else None

    return PreparedFeatures(
        df=df,
        feature_columns=feature_columns,
        service_col=service_col,
        start_col=start_col,
        end_col=end_col,
        label_col=resolved_label,
        warnings=warnings,
    )


def assign_chronological_split(
    df: pd.DataFrame,
    start_col: str,
    config: dict[str, Any],
) -> tuple[pd.Series, list[str]]:
    """Assign each row to 'train', 'eval', or 'all' without future leakage.

    Rows are split using a timestamp boundary so future observations never leak
    into model or baseline fitting.
    """
    warnings: list[str] = []
    if df.empty:
        return pd.Series(dtype=str), warnings

    split_ts_raw = config.get("split_timestamp")
    train_fraction = config.get("train_fraction", 0.6)

    if split_ts_raw is not None:
        cutoff = pd.to_datetime(split_ts_raw, utc=True, errors="coerce")
        if pd.isna(cutoff):
            raise ValueError(f"Invalid split_timestamp: {split_ts_raw!r}")
        splits = np.where(df[start_col] < cutoff, "train", "eval")
    elif train_fraction is None:
        splits = np.full(len(df), "all", dtype=object)
    else:
        frac = float(train_fraction)
        if not (0.0 < frac <= 1.0):
            raise ValueError("train_fraction must be in (0.0, 1.0] or None.")
        if frac == 1.0:
            splits = np.full(len(df), "all", dtype=object)
        else:
            unique_ts = np.sort(df[start_col].unique())
            if len(unique_ts) < 2:
                warnings.append(
                    "Only one distinct timestamp present; using all rows for fitting and scoring."
                )
                splits = np.full(len(df), "all", dtype=object)
            else:
                cutoff_idx = max(1, min(len(unique_ts) - 1, int(np.floor(len(unique_ts) * frac))))
                cutoff = pd.Timestamp(unique_ts[cutoff_idx])
                splits = np.where(df[start_col] < cutoff, "train", "eval")

    split_series = pd.Series(splits, index=df.index, dtype="object")
    if (split_series == "train").any() and not (split_series == "eval").any():
        warnings.append("Chronological split produced no 'eval' rows; falling back to 'all'.")
        split_series = pd.Series(["all"] * len(df), index=df.index, dtype="object")
    elif (split_series == "eval").any() and not (split_series == "train").any():
        warnings.append("Chronological split produced no 'train' rows; falling back to 'all'.")
        split_series = pd.Series(["all"] * len(df), index=df.index, dtype="object")

    return split_series, warnings


def extract_row_feature_context(
    row: pd.Series,
    feature_columns: list[str],
) -> tuple[dict[str, float | None], list[str]]:
    """Return preserved feature values (NaN -> None) and list of missing feature names."""
    context: dict[str, float | None] = {}
    missing: list[str] = []
    for col in feature_columns:
        val = row[col]
        if pd.isna(val):
            context[col] = None
            missing.append(col)
        else:
            context[col] = float(val)
    return context, missing
