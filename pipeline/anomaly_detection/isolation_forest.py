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


def run_isolation_forest(
    df: pd.DataFrame,
    feature_columns: list[str],
    splits: pd.Series,
    detector_params: dict[str, Any],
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
            "Partial missing feature values were median-imputed using training statistics; "
            "original NaN values remain flagged in feature_context."
        )

    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()

    x_train = imputer.fit_transform(all_matrix[valid_train_mask])
    x_train_scaled = scaler.fit_transform(x_train)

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
        x_score = imputer.transform(all_matrix[row_has_any_value])
        x_score_scaled = scaler.transform(x_score)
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
