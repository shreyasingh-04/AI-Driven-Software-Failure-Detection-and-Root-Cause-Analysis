"""Isolation Forest anomaly detector using scikit-learn."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler


@dataclass(frozen=True)
class IsolationForestScoreOutput:
    """Internal scoring output returned by the Isolation Forest detector."""

    scores: np.ndarray
    is_anomaly: np.ndarray
    used_features: list[str]
    skipped_missing_rows: int
    warnings: list[str]
    status: str


def _transform_per_service(
    df: pd.DataFrame,
    usable_features: list[str],
    valid_train_mask: np.ndarray,
    row_has_any_value: np.ndarray,
    service_col: str,
    min_history: int,
    min_rel_std: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Standardize each service relative to its own training slice (no future leakage).

    Missing cells for a service/feature fall back to 0.0 (centered neutral value)
    when the service never emits that signal, or are scaled using service/global
    training statistics so heterogeneous service scales do not mask smaller services.
    """
    train_df = df.loc[valid_train_mask]
    all_matrix = df[usable_features].to_numpy(dtype=float)

    global_means = np.nanmean(all_matrix[valid_train_mask], axis=0)
    global_stds = np.nanstd(all_matrix[valid_train_mask], axis=0, ddof=1)
    global_stds = np.where(
        np.isnan(global_stds) | (global_stds <= 1e-6),
        np.maximum(np.abs(global_means) * min_rel_std, 1.0),
        np.maximum(global_stds, np.abs(global_means) * min_rel_std),
    )

    svc_params: dict[str, list[tuple[float, float] | None]] = {}
    for service_id, svc_train in train_df.groupby(service_col, sort=False):
        svc_key = str(service_id)
        col_stats: list[tuple[float, float] | None] = []
        for col in usable_features:
            clean = svc_train[col].dropna().to_numpy(dtype=float)
            if clean.size >= min_history:
                mean = float(np.mean(clean))
                std = float(np.std(clean, ddof=1)) if clean.size >= 2 else 0.0
                rel_floor = abs(mean) * min_rel_std
                scale = (
                    max(rel_floor, 1.0)
                    if std <= 1e-6
                    else max(std, rel_floor)
                )
                col_stats.append((mean, scale))
            else:
                col_stats.append(None)
        svc_params[svc_key] = col_stats

    n_rows, n_cols = all_matrix.shape
    z_matrix = np.zeros((n_rows, n_cols), dtype=float)
    services_arr = df[service_col].astype(str).to_numpy()

    for idx in range(n_rows):
        if not row_has_any_value[idx]:
            continue
        svc_lookup = svc_params.get(services_arr[idx])
        for col_idx in range(n_cols):
            val = all_matrix[idx, col_idx]
            if np.isnan(val):
                z_matrix[idx, col_idx] = 0.0
                continue
            if svc_lookup is not None and svc_lookup[col_idx] is not None:
                mean, scale = svc_lookup[col_idx]  # type: ignore[misc]
            else:
                mean = float(global_means[col_idx])
                scale = float(global_stds[col_idx])
            z_matrix[idx, col_idx] = (val - mean) / scale

    return z_matrix[valid_train_mask], z_matrix[row_has_any_value]


def run_isolation_forest(
    df: pd.DataFrame,
    feature_columns: list[str],
    splits: pd.Series,
    detector_params: dict[str, Any],
    service_col: str | None = None,
) -> IsolationForestScoreOutput:
    """Fit IsolationForest strictly on training windows and score all windows.

    Converted anomaly_score uses ``-decision_function(X)`` so higher scores
    consistently indicate stronger anomaly evidence (threshold > 0.0).
    """
    if df.empty:
        return IsolationForestScoreOutput(
            scores=np.array([], dtype=float),
            is_anomaly=np.array([], dtype=bool),
            used_features=list(feature_columns),
            skipped_missing_rows=0,
            warnings=["Input feature table is empty; no windows scored."],
            status="completed",
        )

    contamination = detector_params.get("contamination", "auto")
    n_estimators = int(detector_params.get("n_estimators", 100))
    random_state = int(detector_params.get("random_state", 42))
    max_samples = detector_params.get("max_samples", "auto")
    per_service_scaling = bool(detector_params.get("per_service_scaling", True))
    min_history = int(detector_params.get("min_history_windows", 3))
    min_rel_std = float(detector_params.get("min_relative_std", 0.02))

    warnings: list[str] = []
    train_mask = splits.isin(["train", "all"]).to_numpy()
    train_df = df.loc[train_mask]

    usable_features = [
        col for col in feature_columns if train_df[col].notna().any()
    ]
    dropped_features = [c for c in feature_columns if c not in usable_features]
    if dropped_features:
        warnings.append(
            "Dropped feature(s) with no non-missing values in training slice: "
            f"{', '.join(dropped_features)}."
        )

    if not usable_features:
        return IsolationForestScoreOutput(
            scores=np.zeros(len(df), dtype=float),
            is_anomaly=np.zeros(len(df), dtype=bool),
            used_features=[],
            skipped_missing_rows=len(df),
            warnings=warnings + ["No usable features remain for IsolationForest."],
            status="skipped",
        )

    all_matrix = df[usable_features].to_numpy(dtype=float)
    row_has_any_value = ~np.isnan(all_matrix).all(axis=1)
    valid_train_mask = train_mask & row_has_any_value
    valid_train_count = int(valid_train_mask.sum())

    if valid_train_count < 2:
        return IsolationForestScoreOutput(
            scores=np.zeros(len(df), dtype=float),
            is_anomaly=np.zeros(len(df), dtype=bool),
            used_features=usable_features,
            skipped_missing_rows=int((~row_has_any_value).sum()),
            warnings=warnings
            + [
                f"IsolationForest requires at least 2 valid training rows; found {valid_train_count}."
            ],
            status="skipped",
        )

    if np.isnan(all_matrix[row_has_any_value]).any():
        warnings.append(
            "Partial missing feature values were handled using training baseline statistics; "
            "original NaN values remain flagged in feature_context."
        )

    if per_service_scaling and service_col and service_col in df.columns:
        x_train_scaled, x_score_scaled = _transform_per_service(
            df=df,
            usable_features=usable_features,
            valid_train_mask=valid_train_mask,
            row_has_any_value=row_has_any_value,
            service_col=service_col,
            min_history=min_history,
            min_rel_std=min_rel_std,
        )
    else:
        imputer = SimpleImputer(strategy="median")
        scaler = StandardScaler()
        x_train_scaled = scaler.fit_transform(imputer.fit_transform(all_matrix[valid_train_mask]))
        x_score_scaled = (
            scaler.transform(imputer.transform(all_matrix[row_has_any_value]))
            if row_has_any_value.any()
            else np.empty((0, len(usable_features)), dtype=float)
        )

    model = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        max_samples=max_samples,
        random_state=random_state,
    )
    model.fit(x_train_scaled)

    scores = np.zeros(len(df), dtype=float)
    is_anomaly = np.zeros(len(df), dtype=bool)
    skipped_missing_rows = int((~row_has_any_value).sum())

    if row_has_any_value.any():
        # Negate decision_function so higher score == more anomalous (anomaly when > 0).
        raw_decision = model.decision_function(x_score_scaled)
        preds = model.predict(x_score_scaled)
        scores[row_has_any_value] = -raw_decision.astype(float)
        is_anomaly[row_has_any_value] = preds == -1

    if skipped_missing_rows > 0:
        warnings.append(
            f"{skipped_missing_rows} window(s) had all selected features missing and could not be scored."
        )

    return IsolationForestScoreOutput(
        scores=scores,
        is_anomaly=is_anomaly,
        used_features=usable_features,
        skipped_missing_rows=skipped_missing_rows,
        warnings=warnings,
        status="completed",
    )
