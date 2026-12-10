"""Unified entry point for anomaly detection (Member 3)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from pipeline.anomaly_detection.baseline import run_baseline_zscore
from pipeline.anomaly_detection.evaluation import evaluate_detection
from pipeline.anomaly_detection.isolation_forest import run_isolation_forest
from pipeline.anomaly_detection.validation import (
    _format_iso_utc,
    assign_chronological_split,
    extract_row_feature_context,
    validate_and_prepare_features,
)
from pipeline.common.contracts import (
    AnomalyRecord,
    DetectionResult,
    DetectionSummary,
    SUPPORTED_DETECTORS,
    WindowScoreRecord,
)


def detect_anomalies(
    feature_df: pd.DataFrame,
    config: dict[str, Any] | None = None,
) -> DetectionResult:
    """Detect anomalous service/time windows using a configured detector.

    Args:
        feature_df: Per-service, per-window feature DataFrame with at least
            ``service_id`` and ``window_start`` columns.
        config: Optional detection configuration dictionary. Supported keys:
            - ``detector``: ``"baseline_zscore"`` (default) or ``"isolation_forest"``
            - ``feature_columns``: explicit list of numeric feature columns
            - ``train_fraction``: chronological split fraction in (0, 1] or None (default 0.6)
            - ``split_timestamp``: explicit UTC cutoff timestamp string
            - ``detector_params``: dict of detector-specific hyperparameters
            - ``label_column``: optional ground-truth binary column (default ``"label"``)

    Returns:
        ``DetectionResult`` matching ``pipeline.common.contracts.DetectionResult``.
    """
    cfg: dict[str, Any] = dict(config) if config is not None else {}
    detector_name = str(cfg.get("detector", "baseline_zscore"))
    if detector_name not in SUPPORTED_DETECTORS:
        raise ValueError(
            f"Unsupported detector '{detector_name}'. Supported: {', '.join(SUPPORTED_DETECTORS)}"
        )

    prepared = validate_and_prepare_features(feature_df, cfg)
    df = prepared.df
    warnings = list(prepared.warnings)

    splits, split_warnings = assign_chronological_split(
        df=df,
        start_col=prepared.start_col,
        config=cfg,
    )
    warnings.extend(split_warnings)

    detector_params = dict(cfg.get("detector_params") or {})
    if detector_name == "baseline_zscore":
        scored = run_baseline_zscore(
            df=df,
            feature_columns=prepared.feature_columns,
            splits=splits,
            service_col=prepared.service_col,
            detector_params=detector_params,
        )
    else:
        scored = run_isolation_forest(
            df=df,
            feature_columns=prepared.feature_columns,
            splits=splits,
            detector_params=detector_params,
            service_col=prepared.service_col,
        )

    warnings.extend(scored.warnings)

    anomalies: list[AnomalyRecord] = []
    window_scores: list[WindowScoreRecord] = []
    services_affected: set[str] = set()

    for idx in range(len(df)):
        row = df.iloc[idx]
        service_id = str(row[prepared.service_col])
        start_iso = _format_iso_utc(pd.Timestamp(row[prepared.start_col]))
        end_iso = _format_iso_utc(pd.Timestamp(row[prepared.end_col]))
        score = float(scored.scores[idx])
        is_anom = bool(scored.is_anomaly[idx])
        split_val = str(splits.iloc[idx])

        feature_context, missing_features = extract_row_feature_context(
            row=row,
            feature_columns=scored.used_features,
        )

        window_scores.append(
            WindowScoreRecord(
                service_id=service_id,
                start_time=start_iso,
                end_time=end_iso,
                anomaly_score=score,
                is_anomaly=is_anom,
                split=split_val,  # type: ignore[typeddict-item]
                feature_context=feature_context,
            )
        )

        if is_anom:
            services_affected.add(service_id)
            anomalies.append(
                AnomalyRecord(
                    anomaly_id=f"anom-{len(anomalies) + 1:04d}",
                    service_id=service_id,
                    start_time=start_iso,
                    end_time=end_iso,
                    anomaly_score=score,
                    is_anomaly=True,
                    detector_name=detector_name,
                    feature_context=feature_context,
                    missing_features=missing_features,
                )
            )

    evaluation, eval_warnings = evaluate_detection(
        df=df,
        is_anomaly_pred=scored.is_anomaly,
        splits=splits,
        label_col=prepared.label_col,
        start_col=prepared.start_col,
        end_col=prepared.end_col,
    )
    warnings.extend(eval_warnings)

    config_used = {
        "detector": detector_name,
        "feature_columns": scored.used_features,
        "train_fraction": cfg.get("train_fraction", 0.6),
        "split_timestamp": cfg.get("split_timestamp"),
        "detector_params": detector_params,
        "label_column": prepared.label_col,
    }

    summary = DetectionSummary(
        total_windows=len(df),
        anomaly_count=len(anomalies),
        services_affected=sorted(services_affected),
        feature_columns_used=scored.used_features,
        skipped_missing_rows=scored.skipped_missing_rows,
    )

    return DetectionResult(
        detector_name=detector_name,
        status=scored.status,  # type: ignore[typeddict-item]
        config_used=config_used,
        summary=summary,
        anomalies=anomalies,
        window_scores=window_scores,
        evaluation=evaluation,
        warnings=warnings,
    )
