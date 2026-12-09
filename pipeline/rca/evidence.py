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
    """Extracted evidence components and uncertainty notes for one candidate service."""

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
    """Convert supported telemetry inputs into a clean, UTC-sorted DataFrame.

    Accepts:
        - ``pd.DataFrame`` (e.g., Member 2's ``feature_df`` or Member 3's ``scored_df``)
        - ``list[dict]`` (e.g., Member 3's ``window_scores`` with nested ``feature_context``)
        - ``dict`` bundle containing ``"feature_df"`` / ``"aligned_df"`` / ``"window_scores"``
          and optional ``"quality_report"``
    """
    cfg = config or {}
    quality_notes: list[str] = []

    raw_df: pd.DataFrame
    if isinstance(telemetry, pd.DataFrame):
        raw_df = telemetry.copy()
    elif isinstance(telemetry, dict):
        if "quality_report" in telemetry and isinstance(telemetry["quality_report"], dict):
            qr = telemetry["quality_report"]
            unavail = qr.get("unavailable_signals") or []
            if unavail:
                quality_notes.append(
                    f"Unavailable signals reported by preprocessing: {', '.join(map(str, unavail))}."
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
                "Telemetry dict must contain 'feature_df', 'scored_df', 'aligned_df', or 'window_scores'."
            )
    elif isinstance(telemetry, list):
        raw_df = _records_to_dataframe(telemetry)
    else:
        raise TypeError(
            "telemetry must be a pandas DataFrame, list of window dicts, or telemetry bundle dict."
        )

    service_col = str(cfg.get("service_col", "service_id"))
    start_col = _resolve_col(raw_df, cfg.get("timestamp_col"), ("window_start", "start_time", "timestamp"))
    end_col = _resolve_col(raw_df, cfg.get("window_end_col"), ("window_end", "end_time"))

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
            "Telemetry must include 'service_id' and a timestamp column ('window_start', 'start_time', or 'timestamp')."
        )

    raw_df[service_col] = raw_df[service_col].astype(str)
    raw_df[start_col] = pd.to_datetime(raw_df[start_col], utc=True, errors="coerce")
    if raw_df[start_col].isna().any():
        bad_count = int(raw_df[start_col].isna().sum())
        raw_df = raw_df.dropna(subset=[start_col])
        quality_notes.append(f"Dropped {bad_count} telemetry row(s) with unparseable timestamps.")

    if end_col is None:
        end_col = "window_end"
        raw_df[end_col] = raw_df[start_col]
    else:
        raw_df[end_col] = pd.to_datetime(raw_df[end_col], utc=True, errors="coerce").fillna(
            raw_df[start_col]
        )

    raw_df = raw_df.sort_values([start_col, service_col], kind="mergesort").reset_index(drop=True)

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
        log_columns = [c for c in numeric_candidates if c in explicit_logs]
    else:
        log_columns = [c for c in numeric_candidates if _LOG_COL_PATTERN.search(str(c))]

    if explicit_metrics:
        metric_columns = [c for c in numeric_candidates if c in explicit_metrics and c not in log_columns]
    else:
        metric_columns = [c for c in numeric_candidates if c not in log_columns]

    if not log_columns:
        quality_notes.append("No log-error feature columns found in telemetry; log evidence unavailable.")
    if not metric_columns:
        quality_notes.append("No numeric metric columns found in telemetry; metric evidence unavailable.")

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


def _records_to_dataframe(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Flatten window_scores-style records (including nested feature_context/feature_summary)."""
    if not records:
        return pd.DataFrame(columns=["service_id", "window_start", "window_end"])
    flat_rows: list[dict[str, Any]] = []
    for rec in records:
        row = {
            k: v
            for k, v in rec.items()
            if k not in {"feature_context", "feature_summary"}
        }
        nested = rec.get("feature_context") or rec.get("feature_summary") or {}
        if isinstance(nested, dict):
            for feat_name, feat_val in nested.items():
                row[feat_name] = np.nan if feat_val is None else feat_val
        flat_rows.append(row)
    return pd.DataFrame(flat_rows)


def _robust_baseline(values: pd.Series) -> tuple[float, float] | None:
    """Compute (median, scale) from non-missing observations."""
    clean = values.dropna().to_numpy(dtype=float)
    if clean.size == 0:
        return None
    median = float(np.median(clean))
    mad = float(np.median(np.abs(clean - median)))
    # Consistent scale factor for normal distribution (~1.4826 * MAD)
    mad_scale = 1.4826 * mad
    if mad_scale > 1e-6:
        return median, mad_scale
    std = float(np.std(clean, ddof=1)) if clean.size >= 2 else 0.0
    if std > 1e-6:
        return median, std
    return median, max(abs(median) * 0.05, 1.0)


def extract_anomaly_evidence(
    norm_tel: NormalizedTelemetry,
    anomaly_start: pd.Timestamp,
    anomaly_end: pd.Timestamp,
    candidate_services: list[str],
    lookback_seconds: float,
    z_cap: float = 5.0,
    deviation_threshold: float = 2.0,
) -> dict[str, ServiceEvidence]:
    """Compute metric, temporal, and log evidence per candidate service for one anomaly."""
    df = norm_tel.df
    if df.empty:
        return {
            svc: ServiceEvidence(
                service_id=svc,
                metric_deviation=None,
                temporal_precedence=None,
                log_error=None,
                evidence=[],
                uncertainty=["Telemetry unavailable for candidate evaluation."],
            )
            for svc in candidate_services
        }

    window_start_bound = anomaly_start - timedelta(seconds=float(lookback_seconds))
    all_cols = norm_tel.metric_columns + norm_tel.log_columns
    results: dict[str, ServiceEvidence] = {}

    for svc in candidate_services:
        svc_df = df.loc[df[norm_tel.service_col] == svc]
        if svc_df.empty:
            results[svc] = ServiceEvidence(
                service_id=svc,
                metric_deviation=None,
                temporal_precedence=None,
                log_error=None,
                evidence=[],
                uncertainty=[f"No telemetry observations recorded for service '{svc}'."],
            )
            continue

        # Baseline uses windows strictly before lookback start when enough history exists;
        # otherwise falls back to non-window observations or full service history with a caveat.
        baseline_df = svc_df.loc[svc_df[norm_tel.start_col] < window_start_bound]
        uncertainty: list[str] = []
        if len(baseline_df) < 3:
            baseline_df = svc_df.loc[svc_df[norm_tel.start_col] < anomaly_start]
        if len(baseline_df) < 3:
            baseline_df = svc_df
            uncertainty.append(
                f"Limited pre-anomaly history for '{svc}'; baseline estimated across full series."
            )

        baselines: dict[str, tuple[float, float]] = {}
        for col in all_cols:
            stats = _robust_baseline(baseline_df[col])
            if stats is not None:
                baselines[col] = stats

        # Observations overlapping [anomaly_start - lookback, anomaly_end]
        near_df = svc_df.loc[
            (svc_df[norm_tel.end_col] >= window_start_bound)
            & (svc_df[norm_tel.start_col] <= anomaly_end)
        ]
        if near_df.empty:
            results[svc] = ServiceEvidence(
                service_id=svc,
                metric_deviation=None,
                temporal_precedence=None,
                log_error=None,
                evidence=[],
                uncertainty=uncertainty
                + [f"No telemetry observations for '{svc}' within anomaly/lookback interval."],
            )
            continue

        evidence_notes: list[str] = []

        # 1. Metric deviation
        metric_score: float | None = None
        if norm_tel.metric_columns:
            best_metric_z = 0.0
            best_metric_name: str | None = None
            any_metric_present = False

            for col in norm_tel.metric_columns:
                if col not in baselines:
                    continue
                vals = near_df[col].dropna()
                if vals.empty:
                    continue
                any_metric_present = True
                med, scale = baselines[col]
                max_z = float(np.max(np.abs(vals.to_numpy(dtype=float) - med) / scale))
                if max_z > best_metric_z:
                    best_metric_z = max_z
                    best_metric_name = col

            if any_metric_present:
                metric_score = float(min(1.0, best_metric_z / z_cap))
                if best_metric_name is not None and best_metric_z >= deviation_threshold:
                    evidence_notes.append(
                        f"Metric '{best_metric_name}' deviated by {best_metric_z:.1f}x baseline scale near the anomaly."
                    )
            else:
                uncertainty.append(f"All metric values missing for '{svc}' in the anomaly interval.")

        # 2. Log error evidence
        log_score: float | None = None
        if norm_tel.log_columns:
            best_log_z = 0.0
            best_log_name: str | None = None
            any_log_present = False

            for col in norm_tel.log_columns:
                if col not in baselines:
                    continue
                vals = near_df[col].dropna()
                if vals.empty:
                    continue
                any_log_present = True
                med, scale = baselines[col]
                # Focus on increases in error logs above baseline
                max_z = float(np.max(np.maximum(0.0, vals.to_numpy(dtype=float) - med) / scale))
                if max_z > best_log_z:
                    best_log_z = max_z
                    best_log_name = col

            if any_log_present:
                log_score = float(min(1.0, best_log_z / z_cap))
                if best_log_name is not None and best_log_z >= deviation_threshold:
                    evidence_notes.append(
                        f"Log signal '{best_log_name}' elevated ({best_log_z:.1f}x baseline scale) near the anomaly."
                    )
            else:
                uncertainty.append(f"Log error counts missing for '{svc}' in the anomaly interval.")

        # 3. Temporal precedence (earliest significant deviation in [anomaly_start - lookback, anomaly_end])
        temporal_score: float | None = None
        if baselines:
            earliest_dev_ts: pd.Timestamp | None = None
            for _, row in near_df.iterrows():
                row_z = 0.0
                for col, (med, scale) in baselines.items():
                    val = row[col]
                    if pd.isna(val):
                        continue
                    z_val = abs(float(val) - med) / scale
                    if z_val > row_z:
                        row_z = z_val
                if row_z >= deviation_threshold:
                    earliest_dev_ts = pd.Timestamp(row[norm_tel.start_col])
                    break

            if earliest_dev_ts is not None:
                if earliest_dev_ts < anomaly_start:
                    lead_s = float((anomaly_start - earliest_dev_ts).total_seconds())
                    ratio = min(1.0, lead_s / max(1.0, lookback_seconds))
                    temporal_score = float(0.75 + 0.25 * ratio)
                    evidence_notes.append(
                        f"'{svc}' showed abnormal deviation {int(round(lead_s))}s before anomaly onset."
                    )
                else:
                    lag_s = float((earliest_dev_ts - anomaly_start).total_seconds())
                    span_s = max(1.0, float((anomaly_end - anomaly_start).total_seconds()))
                    temporal_score = float(max(0.35, 0.70 - 0.35 * min(1.0, lag_s / span_s)))
                    evidence_notes.append(
                        f"'{svc}' deviated within the anomaly interval (+{int(round(lag_s))}s from window start)."
                    )
            else:
                temporal_score = 0.0

        results[svc] = ServiceEvidence(
            service_id=svc,
            metric_deviation=metric_score,
            temporal_precedence=temporal_score,
            log_error=log_score,
            evidence=evidence_notes,
            uncertainty=uncertainty,
        )

    return results
