"""Evaluation metrics for anomaly detection when ground-truth labels exist."""

from __future__ import annotations

import numpy as np
import pandas as pd

from pipeline.common.contracts import DetectionEvaluation


def _coerce_binary_labels(series: pd.Series) -> np.ndarray | None:
    """Convert binary/boolean label column to 0/1 numpy array, or return None if invalid."""
    if series.isna().any():
        return None
    if pd.api.types.is_bool_dtype(series):
        return series.astype(int).to_numpy()
    if pd.api.types.is_numeric_dtype(series):
        values = series.to_numpy(dtype=float)
        if np.isin(values, [0.0, 1.0]).all():
            return values.astype(int)
        return None
    normalized = series.astype(str).str.strip().str.lower()
    mapping = {
        "0": 0,
        "false": 0,
        "normal": 0,
        "1": 1,
        "true": 1,
        "anomaly": 1,
        "anomalous": 1,
    }
    if normalized.isin(mapping.keys()).all():
        return normalized.map(mapping).to_numpy(dtype=int)
    return None


def evaluate_detection(
    df: pd.DataFrame,
    is_anomaly_pred: np.ndarray,
    splits: pd.Series,
    label_col: str | None,
    start_col: str,
    end_col: str,
    fault_onset_col: str = "fault_onset_time",
) -> tuple[DetectionEvaluation | None, list[str]]:
    """Compute detection metrics on the evaluation split if valid labels exist.

    Returns:
        ``(DetectionEvaluation, warnings)`` or ``(None, warnings)`` when labels
        are unavailable or partially missing.
    """
    warnings: list[str] = []
    if df.empty or label_col is None or label_col not in df.columns:
        return None, warnings

    has_eval_split = bool((splits == "eval").any())
    eval_split_name = "eval" if has_eval_split else "all"
    eval_mask = (splits == "eval").to_numpy() if has_eval_split else np.ones(len(df), dtype=bool)

    eval_df = df.loc[eval_mask]
    y_true = _coerce_binary_labels(eval_df[label_col])
    if y_true is None:
        warnings.append(
            f"Label column '{label_col}' contains missing or non-binary values in '{eval_split_name}' split; evaluation skipped."
        )
        return None, warnings

    y_pred = np.asarray(is_anomaly_pred[eval_mask], dtype=int)
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))

    notes: list[str] = []
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    if (tp + fp) == 0:
        notes.append("No positive predictions in evaluation slice; precision set to 0.0.")

    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    if (tp + fn) == 0:
        notes.append("No positive ground-truth labels in evaluation slice; recall set to 0.0.")

    f1 = (
        (2.0 * precision * recall / (precision + recall))
        if (precision + recall) > 0
        else 0.0
    )

    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    if (fp + tn) == 0:
        notes.append("No negative ground-truth labels in evaluation slice; FPR set to 0.0.")

    detection_delay_seconds: float | None = None
    if fault_onset_col in eval_df.columns and eval_df[fault_onset_col].notna().any():
        onset_series = pd.to_datetime(
            eval_df[fault_onset_col].dropna(), utc=True, errors="coerce"
        ).dropna()
        if not onset_series.empty:
            onset_ts = onset_series.min()
            detected_after_onset = eval_df.loc[
                (y_pred == 1) & (eval_df[end_col] >= onset_ts), start_col
            ]
            if not detected_after_onset.empty:
                first_detected = detected_after_onset.min()
                detection_delay_seconds = max(
                    0.0, float((first_detected - onset_ts).total_seconds())
                )
            else:
                notes.append(
                    "Fault onset timestamp provided, but no anomaly was detected at or after onset."
                )

    return (
        DetectionEvaluation(
            label_column=label_col,
            eval_split=eval_split_name,
            support_total=int(len(y_true)),
            support_positive=int(np.sum(y_true == 1)),
            support_negative=int(np.sum(y_true == 0)),
            precision=float(precision),
            recall=float(recall),
            f1_score=float(f1),
            false_positive_rate=float(fpr),
            detection_delay_seconds=detection_delay_seconds,
            notes=notes,
        ),
        warnings,
    )
