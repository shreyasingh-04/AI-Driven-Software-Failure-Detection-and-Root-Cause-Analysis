
"""Telemetry normalization and evidence extraction for Root Cause Analysis (Member 4)."""

from __future__ import annotations

from datetime import timedelta
import re
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd


_META_COLS: set[str] = {
    "service_id",
    "case_id",
    "window_start",
    "window_end",
    "start_time",
    "end_time",
    "timestamp",
    "anomaly_score",
    "is_anomaly",
    "split",
    "detector_name",
    "anomaly_id",
    "label",
    "fault_onset_time",
    "root_cause_service",
}

_LOG_COL_PATTERN = re.compile(
    r"(log.*(error|warn|fatal|crit|count)|error_log|fatal_count|exception_count)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NormalizedTelemetry:
    """Standardized telemetry DataFrame and discovered signal columns."""

    df: pd.DataFrame
    service_col: str
    start_col: str
    end_col: str
    metric_columns: list[str]
    log_columns: list[str]
    quality_notes: list[str]


@dataclass(frozen=True)
class ServiceEvidence:
    """Extracted evidence components and uncertainty notes for one candidate."""

    service_id: str
    metric_deviation: float | None
    temporal_precedence: float | None
    log_error: float | None
    evidence: list[str]
    uncertainty: list[str]


def normalize_telemetry(
    telemetry: Any,
    config: dict[str, Any] | None = None,
) -> NormalizedTelemetry:
    """Convert supported telemetry inputs into a clean, UTC-sorted DataFrame."""

    cfg = config or {}
    quality_notes: list[str] = []

    if isinstance(telemetry, pd.DataFrame):
        raw_df = telemetry.copy()

    elif isinstance(telemetry, dict):
        if isinstance(telemetry.get("quality_report"), dict):
            unavailable = (
                telemetry["quality_report"].get("unavailable_signals") or []
            )
            if unavailable:
                quality_notes.append(
                    "Unavailable signals reported by preprocessing: "
                    + ", ".join(map(str, unavailable))
                    + "."
                )

        if isinstance(telemetry.get("feature_df"), pd.DataFrame):
            raw_df = telemetry["feature_df"].copy()
        elif isinstance(telemetry.get("scored_df"), pd.DataFrame):
            raw_df = telemetry["scored_df"].copy()
        elif isinstance(telemetry.get("aligned_df"), pd.DataFrame):
            raw_df = telemetry["aligned_df"].copy()
        elif isinstance(telemetry.get("window_scores"), list):
            raw_df = _records_to_dataframe(telemetry["window_scores"])
        else:
            raise ValueError(
                "Telemetry dict must contain 'feature_df', 'scored_df', "
                "'aligned_df', or 'window_scores'."
            )

    elif isinstance(telemetry, list):
        raw_df = _records_to_dataframe(telemetry)

    else:
        raise TypeError(
            "telemetry must be a pandas DataFrame, list of window dicts, "
            "or telemetry bundle dict."
        )

    service_col = str(cfg.get("service_col", "service_id"))

    start_col = _resolve_col(
        raw_df,
        cfg.get("timestamp_col"),
        ("window_start", "start_time", "timestamp"),
    )

    end_col = _resolve_col(
        raw_df,
        cfg.get("window_end_col"),
        ("window_end", "end_time"),
    )

    if raw_df.empty:
        return NormalizedTelemetry(
            df=raw_df,
            service_col=service_col,
            start_col=start_col or "window_start",
            end_col=end_col or "window_end",
            metric_columns=[],
            log_columns=[],
            quality_notes=quality_notes + ["Telemetry input is empty."],
        )

    if service_col not in raw_df.columns or start_col is None:
        raise ValueError(
            "Telemetry must include 'service_id' and a timestamp column "
            "('window_start', 'start_time', or 'timestamp')."
        )

    raw_df[service_col] = raw_df[service_col].astype(str)

    raw_df[start_col] = pd.to_datetime(
        raw_df[start_col],
        utc=True,
        errors="coerce",
    )

    invalid_count = int(raw_df[start_col].isna().sum())

    if invalid_count:
        raw_df = raw_df.dropna(subset=[start_col])
        quality_notes.append(
            f"Dropped {invalid_count} telemetry row(s) with "
            "unparseable timestamps."
        )

    if end_col is None:
        end_col = "window_end"
        raw_df[end_col] = raw_df[start_col]
    else:
        raw_df[end_col] = pd.to_datetime(
            raw_df[end_col],
            utc=True,
            errors="coerce",
        ).fillna(raw_df[start_col])

    raw_df = raw_df.sort_values(
        [start_col, service_col],
        kind="mergesort",
    ).reset_index(drop=True)

    explicit_logs = set(cfg.get("log_columns") or [])
    explicit_metrics = set(cfg.get("metric_columns") or [])

    numeric_candidates = [
        col
        for col in raw_df.columns
        if col not in _META_COLS
        and col not in {service_col, start_col, end_col}
        and not str(col).startswith("missing_")
        and pd.api.types.is_numeric_dtype(raw_df[col])
        and not pd.api.types.is_bool_dtype(raw_df[col])
    ]

    if explicit_logs:
        log_columns = [
            col for col in numeric_candidates if col in explicit_logs
        ]
    else:
        log_columns = [
            col
            for col in numeric_candidates
            if _LOG_COL_PATTERN.search(str(col))
        ]

    if explicit_metrics:
        metric_columns = [
            col
            for col in numeric_candidates
            if col in explicit_metrics and col not in log_columns
        ]
    else:
        metric_columns = [
            col for col in numeric_candidates if col not in log_columns
        ]

    if not log_columns:
        quality_notes.append(
            "No log-error feature columns found in telemetry; "
            "log evidence unavailable."
        )

    if not metric_columns:
        quality_notes.append(
            "No numeric metric columns found in telemetry; "
            "metric evidence unavailable."
        )

    return NormalizedTelemetry(
        df=raw_df,
        service_col=service_col,
        start_col=start_col,
        end_col=end_col,
        metric_columns=metric_columns,
        log_columns=log_columns,
        quality_notes=quality_notes,
    )


def _resolve_col(
    df: pd.DataFrame,
    preferred: Any,
    fallbacks: tuple[str, ...],
) -> str | None:
    if preferred and str(preferred) in df.columns:
        return str(preferred)

    for col in fallbacks:
        if col in df.columns:
            return col

    return None


def _records_to_dataframe(
    records: list[dict[str, Any]],
) -> pd.DataFrame:
    """Flatten window_scores-style records."""

    if not records:
        return pd.DataFrame(
            columns=["service_id", "window_start", "window_end"]
        )

    flat_rows: list[dict[str, Any]] = []

    for rec in records:
        row = {
            key: value
            for key, value in rec.items()
            if key not in {"feature_context", "feature_summary"}
        }

        nested = rec.get("feature_context") or rec.get("feature_summary") or {}

        if isinstance(nested, dict):
            for feature_name, feature_value in nested.items():
                row[feature_name] = (
                    np.nan if feature_value is None else feature_value
                )

        flat_rows.append(row)

    return pd.DataFrame(flat_rows)


def _robust_baseline(
    values: pd.Series,
) -> tuple[float, float] | None:
    """Compute median and robust scale from non-missing observations."""

    clean = values.dropna().to_numpy(dtype=float)

    if clean.size == 0:
        return None

    median = float(np.median(clean))
    mad = float(np.median(np.abs(clean - median)))
    mad_scale = 1.4826 * mad

    if mad_scale > 1e-6:
        return median, mad_scale

    std = float(np.std(clean, ddof=1)) if clean.size >= 2 else 0.0

    if std > 1e-6:
        return median, std

    return median, max(abs(median) * 0.05, 1.0)


def _bounded_deviation(z_score: float, z_cap: float) -> float:
    """Compress a deviation into [0, 1] without early score saturation."""

    if not np.isfinite(z_score) or z_score <= 0:
        return 0.0

    return float(z_score / (z_score + max(float(z_cap), 1e-6)))


def _aggregate_feature_scores(
    feature_scores: list[tuple[str, float]],
    top_n: int = 3,
) -> float | None:
    """Aggregate the strongest feature scores instead of using one maximum."""

    if not feature_scores:
        return None

    ordered = sorted(
        feature_scores,
        key=lambda item: item[1],
        reverse=True,
    )

    strongest = [score for _, score in ordered[:top_n]]

    return float(np.mean(strongest))


def extract_anomaly_evidence(
    norm_tel: NormalizedTelemetry,
    anomaly_start: pd.Timestamp,
    anomaly_end: pd.Timestamp,
    candidate_services: list[str],
    lookback_seconds: float,
    z_cap: float = 5.0,
    deviation_threshold: float = 2.0,
    case_id: str | None = None,
) -> dict[str, ServiceEvidence]:
    """Compute metric, temporal, and log evidence for one anomaly.

    Case-specific filtering is applied before baseline estimation.
    Metric and log scores aggregate multiple features.
    Temporal precedence requires multiple strongly abnormal features
    whenever sufficient signals are available.
    """

    df = norm_tel.df

    if case_id is not None and "case_id" in df.columns:
        df = df.loc[
            df["case_id"].astype(str) == str(case_id)
        ].copy()

    if df.empty:
        return {
            svc: ServiceEvidence(
                service_id=svc,
                metric_deviation=None,
                temporal_precedence=None,
                log_error=None,
                evidence=[],
                uncertainty=[
                    "Telemetry unavailable for candidate evaluation."
                ],
            )
            for svc in candidate_services
        }

    window_start_bound = anomaly_start - timedelta(
        seconds=float(lookback_seconds)
    )

    all_cols = norm_tel.metric_columns + norm_tel.log_columns

    results: dict[str, ServiceEvidence] = {}

    # Require stronger evidence for temporal precedence than for
    # an individual feature deviation.
    temporal_threshold = max(float(deviation_threshold), 3.0)

    for svc in candidate_services:

        svc_df = df.loc[
            df[norm_tel.service_col] == svc
        ].copy()

        if svc_df.empty:
            results[svc] = ServiceEvidence(
                service_id=svc,
                metric_deviation=None,
                temporal_precedence=None,
                log_error=None,
                evidence=[],
                uncertainty=[
                    f"No telemetry observations recorded for service '{svc}'."
                ],
            )
            continue

        baseline_df = svc_df.loc[
            svc_df[norm_tel.start_col] < window_start_bound
        ]

        uncertainty: list[str] = []

        if len(baseline_df) < 3:
            baseline_df = svc_df.loc[
                svc_df[norm_tel.start_col] < anomaly_start
            ]

            uncertainty.append(
                f"Short lookback baseline for '{svc}'; "
                "using all available pre-anomaly observations."
            )

        if len(baseline_df) < 3:
            baseline_df = svc_df

            uncertainty.append(
                f"Limited pre-anomaly history for '{svc}'; "
                "baseline estimated across full series."
            )

        baselines: dict[str, tuple[float, float]] = {}

        for col in all_cols:
            stats = _robust_baseline(baseline_df[col])

            if stats is not None:
                baselines[col] = stats

        near_df = svc_df.loc[
            (svc_df[norm_tel.end_col] >= window_start_bound)
            & (svc_df[norm_tel.start_col] <= anomaly_end)
        ].sort_values(norm_tel.start_col)

        if near_df.empty:
            results[svc] = ServiceEvidence(
                service_id=svc,
                metric_deviation=None,
                temporal_precedence=None,
                log_error=None,
                evidence=[],
                uncertainty=uncertainty + [
                    f"No telemetry observations for '{svc}' "
                    "within anomaly/lookback interval."
                ],
            )
            continue

        evidence_notes: list[str] = []

        # ---------------------------------------------------------
        # 1. Metric deviation: aggregate the three strongest metrics.
        # ---------------------------------------------------------

        metric_score: float | None = None
        metric_feature_scores: list[tuple[str, float]] = []

        for col in norm_tel.metric_columns:
            if col not in baselines:
                continue

            vals = near_df[col].dropna()

            if vals.empty:
                continue

            median, scale = baselines[col]

            max_z = float(
                np.max(
                    np.abs(vals.to_numpy(dtype=float) - median) / scale
                )
            )

            metric_feature_scores.append((col, max_z))

        if metric_feature_scores:
            metric_score = _aggregate_feature_scores(
                [
                    (name, _bounded_deviation(z, z_cap))
                    for name, z in metric_feature_scores
                ]
            )

            strongest_metrics = sorted(
                metric_feature_scores,
                key=lambda item: item[1],
                reverse=True,
            )[:3]

            strongest_name, strongest_z = strongest_metrics[0]

            supporting_metrics = sum(
                1 for _, z in metric_feature_scores
                if z >= deviation_threshold
            )

            if strongest_z >= deviation_threshold:
                evidence_notes.append(
                    f"Metric '{strongest_name}' deviated by "
                    f"{strongest_z:.1f} robust baseline scales; "
                    f"{supporting_metrics} metric feature(s) "
                    "crossed the deviation threshold."
                )
        else:
            uncertainty.append(
                f"No usable metric values for '{svc}' "
                "in the anomaly interval."
            )

        # ---------------------------------------------------------
        # 2. Log evidence: aggregate multiple log features.
        # ---------------------------------------------------------

        log_score: float | None = None
        log_feature_scores: list[tuple[str, float]] = []

        for col in norm_tel.log_columns:
            if col not in baselines:
                continue

            vals = near_df[col].dropna()

            if vals.empty:
                continue

            median, scale = baselines[col]

            max_z = float(
                np.max(
                    np.maximum(
                        0.0,
                        vals.to_numpy(dtype=float) - median,
                    ) / scale
                )
            )

            log_feature_scores.append((col, max_z))

        if log_feature_scores:
            log_score = _aggregate_feature_scores(
                [
                    (name, _bounded_deviation(z, z_cap))
                    for name, z in log_feature_scores
                ]
            )

            strongest_logs = sorted(
                log_feature_scores,
                key=lambda item: item[1],
                reverse=True,
            )[:3]

            strongest_name, strongest_z = strongest_logs[0]

            if strongest_z >= deviation_threshold:
                evidence_notes.append(
                    f"Log signal '{strongest_name}' increased by "
                    f"{strongest_z:.1f} robust baseline scales."
                )
        else:
            uncertainty.append(
                f"Log error counts missing for '{svc}' "
                "in the anomaly interval."
            )

        # ---------------------------------------------------------
        # 3. Temporal precedence: require multiple strong signals.
        # ---------------------------------------------------------

        temporal_score: float | None = None

        usable_temporal_cols = [
            col for col in all_cols if col in baselines
        ]

        if usable_temporal_cols:

            required_signals = min(2, len(usable_temporal_cols))
            earliest_dev_ts: pd.Timestamp | None = None
            earliest_signal_count = 0

            for _, row in near_df.iterrows():
                abnormal_count = 0

                for col in usable_temporal_cols:
                    value = row[col]

                    if pd.isna(value):
                        continue

                    median, scale = baselines[col]
                    z_value = abs(float(value) - median) / scale

                    if z_value >= temporal_threshold:
                        abnormal_count += 1

                if abnormal_count >= required_signals:
                    earliest_dev_ts = pd.Timestamp(
                        row[norm_tel.start_col]
                    )
                    earliest_signal_count = abnormal_count
                    break

            if earliest_dev_ts is not None:

                if earliest_dev_ts < anomaly_start:
                    lead_seconds = float(
                        (anomaly_start - earliest_dev_ts).total_seconds()
                    )

                    lead_ratio = min(
                        1.0,
                        lead_seconds / max(1.0, lookback_seconds),
                    )

                    temporal_score = float(
                        0.75 + 0.25 * lead_ratio
                    )

                    evidence_notes.append(
                        f"'{svc}' showed {earliest_signal_count} "
                        "strong abnormal feature(s) "
                        f"{int(round(lead_seconds))}s before anomaly onset."
                    )

                else:
                    lag_seconds = float(
                        (earliest_dev_ts - anomaly_start).total_seconds()
                    )

                    anomaly_span = max(
                        1.0,
                        float(
                            (anomaly_end - anomaly_start).total_seconds()
                        ),
                    )

                    temporal_score = float(
                        max(
                            0.35,
                            0.70
                            - 0.35 * min(1.0, lag_seconds / anomaly_span),
                        )
                    )

                    evidence_notes.append(
                        f"'{svc}' showed {earliest_signal_count} "
                        "strong abnormal feature(s) within the "
                        f"anomaly interval (+{int(round(lag_seconds))}s)."
                    )

            else:
                temporal_score = 0.0

        else:
            uncertainty.append(
                "Temporal evidence unavailable because no baseline "
                "features could be calculated."
            )

        results[svc] = ServiceEvidence(
            service_id=svc,
            metric_deviation=metric_score,
            temporal_precedence=temporal_score,
            log_error=log_score,
            evidence=evidence_notes,
            uncertainty=uncertainty,
        )

    return results
