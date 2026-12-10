"""Transparent statistical baseline anomaly detector (per-service Z-score)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class BaselineScoreOutput:
    """Internal scoring output returned by the baseline z-score detector."""

    scores: np.ndarray
    is_anomaly: np.ndarray
    used_features: list[str]
    skipped_missing_rows: int
    warnings: list[str]
    status: str


def _compute_feature_stats(
    values: pd.Series,
    min_std: float,
    min_rel_std: float = 0.02,
) -> tuple[float, float, bool] | None:
    """Compute (mean, scale, is_constant) from non-missing numeric observations."""
    clean = values.dropna().to_numpy(dtype=float)
    if clean.size == 0:
        return None
    mean = float(np.mean(clean))
    std = float(np.std(clean, ddof=1)) if clean.size >= 2 else 0.0
    rel_floor = abs(mean) * min_rel_std
    if std <= min_std:
        # Fallback scale prevents division by zero on constant baselines while
        # still flagging genuine step changes (e.g., error_count jumping from 0 -> 5).
        fallback_scale = max(rel_floor, 1.0)
        return mean, fallback_scale, True
    effective_scale = max(std, rel_floor)
    return mean, effective_scale, False


def run_baseline_zscore(
    df: pd.DataFrame,
    feature_columns: list[str],
    splits: pd.Series,
    service_col: str,
    detector_params: dict[str, Any],
) -> BaselineScoreOutput:
    """Run per-service baseline Z-score detection fitted only on training windows.

    Args:
        df: Chronologically sorted DataFrame.
        feature_columns: Numeric feature columns to evaluate.
        splits: Series with values in {'train', 'eval', 'all'}.
        service_col: Service identifier column name.
        detector_params: Optional parameters:
            - zscore_threshold (float, default 3.0)
            - min_history_windows (int, default 3)
            - aggregation (str, 'max' or 'mean', default 'max')
            - min_std (float, default 1e-6)
    """
    if df.empty:
        return BaselineScoreOutput(
            scores=np.array([], dtype=float),
            is_anomaly=np.array([], dtype=bool),
            used_features=list(feature_columns),
            skipped_missing_rows=0,
            warnings=["Input feature table is empty; no windows scored."],
            status="completed",
        )

    threshold = float(detector_params.get("zscore_threshold", 3.0))
    min_history = int(detector_params.get("min_history_windows", 3))
    aggregation = str(detector_params.get("aggregation", "max")).lower()
    min_std = float(detector_params.get("min_std", 1e-6))
    min_rel_std = float(detector_params.get("min_relative_std", 0.02))

    if threshold <= 0:
        raise ValueError("zscore_threshold must be positive.")
    if aggregation not in {"max", "mean"}:
        raise ValueError("aggregation must be 'max' or 'mean'.")

    warnings: list[str] = []
    train_mask = splits.isin(["train", "all"])
    train_df = df.loc[train_mask]

    global_stats: dict[str, tuple[float, float, bool]] = {}
    usable_features: list[str] = []
    constant_features: set[str] = set()

    for col in feature_columns:
        stats = _compute_feature_stats(train_df[col], min_std=min_std, min_rel_std=min_rel_std)
        if stats is None:
            warnings.append(
                f"Feature '{col}' has no non-missing values in the training slice and was skipped."
            )
            continue
        global_stats[col] = stats
        usable_features.append(col)
        if stats[2]:
            constant_features.add(col)

    if not usable_features:
        return BaselineScoreOutput(
            scores=np.zeros(len(df), dtype=float),
            is_anomaly=np.zeros(len(df), dtype=bool),
            used_features=[],
            skipped_missing_rows=len(df),
            warnings=warnings + ["All feature columns are empty in the training slice."],
            status="skipped",
        )

    service_stats: dict[str, dict[str, tuple[float, float, bool]]] = {}
    services_using_global: set[str] = set()

    for service_id, svc_train in train_df.groupby(service_col, sort=False):
        svc_key = str(service_id)
        service_stats[svc_key] = {}
        svc_all = df.loc[df[service_col].astype(str) == svc_key]
        for col in usable_features:
            non_null_count = int(svc_train[col].notna().sum())
            if non_null_count >= min_history:
                stats = _compute_feature_stats(svc_train[col], min_std=min_std, min_rel_std=min_rel_std)
                if stats is not None:
                    service_stats[svc_key][col] = stats
                    if stats[2]:
                        constant_features.add(col)
                    continue
            service_stats[svc_key][col] = global_stats[col]
            if svc_all[col].notna().any():
                services_using_global.add(svc_key)

    if constant_features:
        warnings.append(
            "Zero-variance baseline detected for feature(s): "
            f"{', '.join(sorted(constant_features))}; fallback scale applied."
        )
    if services_using_global:
        warnings.append(
            "Service(s) with insufficient training history fell back to global baseline stats: "
            f"{', '.join(sorted(services_using_global))}."
        )

    n_rows = len(df)
    scores = np.zeros(n_rows, dtype=float)
    is_anomaly = np.zeros(n_rows, dtype=bool)
    skipped_missing_rows = 0

    feature_matrix = df[usable_features].to_numpy(dtype=float)
    services_arr = df[service_col].astype(str).to_numpy()

    for idx in range(n_rows):
        svc = services_arr[idx]
        svc_lookup = service_stats.get(svc, global_stats)
        z_values: list[float] = []

        for col_idx, col in enumerate(usable_features):
            val = feature_matrix[idx, col_idx]
            if np.isnan(val):
                continue
            mean, scale, _ = svc_lookup.get(col, global_stats[col])
            z_values.append(abs(val - mean) / scale)

        if not z_values:
            skipped_missing_rows += 1
            scores[idx] = 0.0
            is_anomaly[idx] = False
            continue

        row_score = max(z_values) if aggregation == "max" else float(np.mean(z_values))
        scores[idx] = float(row_score)
        is_anomaly[idx] = bool(row_score >= threshold)

    if skipped_missing_rows > 0:
        warnings.append(
            f"{skipped_missing_rows} window(s) had all selected features missing and could not be scored."
        )

    return BaselineScoreOutput(
        scores=scores,
        is_anomaly=is_anomaly,
        used_features=usable_features,
        skipped_missing_rows=skipped_missing_rows,
        warnings=warnings,
        status="completed",
    )
