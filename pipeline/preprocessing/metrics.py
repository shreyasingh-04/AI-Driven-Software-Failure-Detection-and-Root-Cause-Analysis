"""Metrics preprocessing for wide-format service telemetry."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

import numpy as np
import pandas as pd

from pipeline.ingestion.schema import REQUIRED_METRICS_TIMESTAMP_COL
from pipeline.preprocessing.alignment import (
    assign_time_windows,
    normalize_service_name,
    parse_unix_timestamps_to_utc,
    resolve_window_seconds,
)

DEFAULT_METRIC_AGGREGATIONS: dict[str, tuple[str, ...]] = {
    "cpu": ("mean", "max", "min"),
    "mem": ("mean", "max", "min"),
}
DEFAULT_FALLBACK_AGGREGATIONS: tuple[str, ...] = ("mean", "max")
# Supported aggregations are restricted to NaN-preserving reductions so all-missing
# windows remain NaN rather than collapsing to fabricated zeros (as count/sum can do).
SUPPORTED_METRIC_AGGREGATIONS: frozenset[str] = frozenset({"mean", "max", "min", "std", "median"})
_ALLOWED_AGGS = SUPPORTED_METRIC_AGGREGATIONS


@dataclass
class MetricsPreprocessResult:
    """Output of metrics preprocessing for a single case or table."""

    long_df: pd.DataFrame
    aggregated_df: pd.DataFrame
    parse_errors: int = 0
    null_timestamps: int = 0
    duplicate_count: int = 0
    duplicates_removed: int = 0
    out_of_order_count: int = 0
    raw_missingness: float = 0.0
    raw_missing_cells: int = 0
    raw_total_cells: int = 0
    unparsed_columns: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    available: bool = True


def _sanitize_metric_name(metric_name: str) -> str:
    """Convert raw metric suffix (e.g. 'latency-50') into a safe feature identifier."""
    sanitized = re.sub(r"[^a-zA-Z0-9]+", "_", metric_name).strip("_")
    return sanitized or "metric"


def _resolve_metric_aggs(
    metric_name: str,
    config: dict[str, Any] | None,
) -> tuple[str, ...]:
    """Resolve aggregation functions for a metric suffix."""
    custom = (config or {}).get("metric_aggregations")
    if isinstance(custom, dict):
        if metric_name in custom:
            aggs = tuple(str(a).lower() for a in custom[metric_name])
        elif "default" in custom:
            aggs = tuple(str(a).lower() for a in custom["default"])
        else:
            aggs = DEFAULT_METRIC_AGGREGATIONS.get(metric_name, DEFAULT_FALLBACK_AGGREGATIONS)
    else:
        aggs = DEFAULT_METRIC_AGGREGATIONS.get(metric_name, DEFAULT_FALLBACK_AGGREGATIONS)

    if not aggs:
        raise ValueError(
            f"metric_aggregations for '{metric_name}' must specify at least one supported "
            f"aggregation from {sorted(_ALLOWED_AGGS)}."
        )

    invalid = [a for a in aggs if a not in _ALLOWED_AGGS]
    if invalid:
        raise ValueError(
            f"Unsupported metric aggregation(s) for '{metric_name}': {invalid}. "
            f"Supported NaN-preserving aggregations: {sorted(_ALLOWED_AGGS)}."
        )
    return aggs


def preprocess_metrics(
    metrics_df: pd.DataFrame | None,
    config: dict[str, Any] | None = None,
    alias_map: dict[str, str] | None = None,
) -> MetricsPreprocessResult:
    """Clean, convert wide-to-long, and window-aggregate service metrics.

    Missing values are preserved as ``NaN`` and never filled with zero.
    """
    empty_long = pd.DataFrame(
        columns=[
            "timestamp",
            "window_start",
            "window_end",
            "raw_service_name",
            "service_id",
            "metric_name",
            "metric_value",
        ]
    )
    empty_agg = pd.DataFrame(columns=["service_id", "window_start", "window_end"])

    if metrics_df is None:
        return MetricsPreprocessResult(
            long_df=empty_long,
            aggregated_df=empty_agg,
            raw_missingness=1.0,
            notes=["Metrics table is unavailable (None)."],
            available=False,
        )

    if not isinstance(metrics_df, pd.DataFrame):
        raise TypeError("metrics_df must be a pandas DataFrame or None.")

    if metrics_df.empty:
        return MetricsPreprocessResult(
            long_df=empty_long,
            aggregated_df=empty_agg,
            raw_missingness=1.0,
            notes=["Metrics table contains 0 rows."],
            available=False,
        )

    if REQUIRED_METRICS_TIMESTAMP_COL not in metrics_df.columns:
        raise ValueError(
            f"Metrics DataFrame is missing required timestamp column '{REQUIRED_METRICS_TIMESTAMP_COL}'."
        )

    cfg = config or {}
    window_seconds = resolve_window_seconds(cfg)
    notes: list[str] = []

    work_df = metrics_df.copy()
    raw_total_cells = int(work_df.shape[0] * work_df.shape[1])
    raw_missing_cells = int(work_df.isna().sum().sum())
    raw_missingness = float(raw_missing_cells / raw_total_cells) if raw_total_cells > 0 else 1.0

    orig_cols = list(work_df.columns)
    duplicate_count = int(work_df.duplicated().sum())

    # Parse and audit timestamps on the raw table before optional deduplication so
    # duplicate removal never hides malformed timestamps or out-of-order rows.
    parsed_ts, ts_parse_errors, null_ts_count, out_of_order_count = parse_unix_timestamps_to_utc(
        work_df[REQUIRED_METRICS_TIMESTAMP_COL], unit="s"
    )
    work_df["_parsed_timestamp"] = parsed_ts

    duplicates_removed = 0
    if duplicate_count > 0:
        if bool(cfg.get("deduplicate_metrics", False)):
            work_df = work_df.drop_duplicates(subset=orig_cols, keep="first").reset_index(drop=True)
            duplicates_removed = duplicate_count
            notes.append(f"Metrics: removed {duplicates_removed} exact duplicate row(s) (deduplicate_metrics=True).")
        else:
            notes.append(f"Metrics: detected {duplicate_count} exact duplicate row(s); retained (deduplicate_metrics=False).")

    if ts_parse_errors > 0:
        notes.append(f"Metrics: {ts_parse_errors} malformed timestamp value(s) could not be parsed.")
    if null_ts_count > 0:
        notes.append(f"Metrics: {null_ts_count} row(s) had null timestamps and were excluded.")
    if out_of_order_count > 0:
        notes.append(f"Metrics: detected {out_of_order_count} out-of-order timestamp transition(s); sorted chronologically.")

    valid_ts_mask = work_df["_parsed_timestamp"].notna()
    work_df = work_df.loc[valid_ts_mask].copy()
    if work_df.empty:
        return MetricsPreprocessResult(
            long_df=empty_long,
            aggregated_df=empty_agg,
            parse_errors=ts_parse_errors,
            null_timestamps=null_ts_count,
            duplicate_count=duplicate_count,
            duplicates_removed=duplicates_removed,
            out_of_order_count=out_of_order_count,
            raw_missingness=raw_missingness,
            raw_missing_cells=raw_missing_cells,
            raw_total_cells=raw_total_cells,
            notes=notes + ["Metrics: no valid timestamps remained after parsing."],
            available=False,
        )

    work_df = work_df.sort_values("_parsed_timestamp", kind="mergesort").reset_index(drop=True)

    # Identify wide-format <service>_<metric> columns
    col_specs: list[tuple[str, str, str, str]] = []
    unparsed_columns: list[str] = []
    for col in work_df.columns:
        if col in {REQUIRED_METRICS_TIMESTAMP_COL, "_parsed_timestamp"}:
            continue
        col_str = str(col)
        if "_" not in col_str:
            unparsed_columns.append(col_str)
            continue
        raw_service, metric_name = col_str.split("_", 1)
        canon_service = normalize_service_name(raw_service, alias_map)
        if not canon_service or not metric_name:
            unparsed_columns.append(col_str)
            continue
        col_specs.append((col_str, raw_service, canon_service, metric_name))

    if unparsed_columns:
        notes.append(
            f"Metrics: skipped {len(unparsed_columns)} column(s) without '<service>_<metric>' format: {unparsed_columns}."
        )

    if not col_specs:
        return MetricsPreprocessResult(
            long_df=empty_long,
            aggregated_df=empty_agg,
            parse_errors=ts_parse_errors,
            null_timestamps=null_ts_count,
            duplicate_count=duplicate_count,
            duplicates_removed=duplicates_removed,
            out_of_order_count=out_of_order_count,
            raw_missingness=raw_missingness,
            raw_missing_cells=raw_missing_cells,
            raw_total_cells=raw_total_cells,
            unparsed_columns=unparsed_columns,
            notes=notes + ["Metrics: no valid '<service>_<metric>' columns found."],
            available=False,
        )

    # Parse numeric values safely and track malformed cells before wide-to-long conversion
    numeric_parse_errors = 0
    metric_col_names = [spec[0] for spec in col_specs]

    numeric_block: dict[str, pd.Series] = {}
    for col_name in metric_col_names:
        raw_series = work_df[col_name]
        if pd.api.types.is_bool_dtype(raw_series):
            # Booleans are not valid continuous metric measurements
            non_null = int(raw_series.notna().sum())
            numeric_parse_errors += non_null
            coerced = pd.Series(np.nan, index=raw_series.index, dtype="float64")
        else:
            if pd.api.types.is_object_dtype(raw_series) or pd.api.types.is_string_dtype(raw_series):
                stripped = raw_series.astype("string").str.strip()
                non_missing = stripped.notna() & (stripped != "")
            else:
                non_missing = raw_series.notna()

            if pd.api.types.is_object_dtype(raw_series):
                bool_obj_mask = raw_series.map(lambda val: isinstance(val, bool))
                sanitized_series = raw_series.mask(bool_obj_mask, np.nan)
            else:
                sanitized_series = raw_series

            coerced = pd.to_numeric(sanitized_series, errors="coerce").astype("float64")
            inf_mask = np.isinf(coerced.to_numpy(na_value=0.0))
            if inf_mask.any():
                coerced = coerced.mask(pd.Series(inf_mask, index=coerced.index), np.nan)

            numeric_parse_errors += int((non_missing & coerced.isna()).sum())

        numeric_block[col_name] = coerced

    if numeric_parse_errors > 0:
        notes.append(
            f"Metrics: {numeric_parse_errors} malformed non-numeric metric cell(s) were converted to NaN."
        )

    total_parse_errors = ts_parse_errors + numeric_parse_errors

    # Build clean numeric wide table and melt to structured long representation
    wide_clean = pd.DataFrame(numeric_block, index=work_df.index)
    wide_clean.insert(0, "timestamp", work_df["_parsed_timestamp"])
    win_start, win_end = assign_time_windows(wide_clean["timestamp"], window_seconds=window_seconds)
    wide_clean.insert(1, "window_start", win_start)
    wide_clean.insert(2, "window_end", win_end)

    long_df = wide_clean.melt(
        id_vars=["timestamp", "window_start", "window_end"],
        value_vars=metric_col_names,
        var_name="_source_col",
        value_name="metric_value",
    )

    col_lookup = {col: (raw_svc, canon_svc, m_name) for col, raw_svc, canon_svc, m_name in col_specs}
    mapped_meta = long_df["_source_col"].map(col_lookup)
    long_df["raw_service_name"] = mapped_meta.map(lambda t: t[0])
    long_df["service_id"] = mapped_meta.map(lambda t: t[1])
    long_df["metric_name"] = mapped_meta.map(lambda t: t[2])
    long_df = long_df.drop(columns=["_source_col"])[
        [
            "timestamp",
            "window_start",
            "window_end",
            "raw_service_name",
            "service_id",
            "metric_name",
            "metric_value",
        ]
    ]

    # Aggregate independently per (service_id, window_start, window_end, metric_name).
    # Note: min_count / skipna=True ensures all-NaN windows stay NaN rather than becoming 0.
    grouped_metric = long_df.groupby(
        ["service_id", "window_start", "window_end", "metric_name"],
        sort=False,
        observed=True,
    )["metric_value"]

    observed_metrics = sorted(long_df["metric_name"].unique().tolist())
    needed_aggs: set[str] = set()
    metric_agg_plan: dict[str, tuple[str, ...]] = {}
    for m_name in observed_metrics:
        aggs = _resolve_metric_aggs(m_name, cfg)
        metric_agg_plan[m_name] = aggs
        needed_aggs.update(aggs)

    stats_multi = grouped_metric.agg(sorted(needed_aggs))
    unstacked = stats_multi.unstack("metric_name")

    # Disambiguate sanitized metric names deterministically to avoid silent column collisions.
    used_sanitized: dict[str, str] = {}
    sanitized_map: dict[str, str] = {}
    for m_name in observed_metrics:
        base = _sanitize_metric_name(m_name)
        candidate = base
        suffix_idx = 2
        while candidate in used_sanitized:
            candidate = f"{base}_{suffix_idx}"
            suffix_idx += 1
        if candidate != base:
            notes.append(
                f"Metrics: sanitized name collision between '{used_sanitized[base]}' and '{m_name}'; "
                f"renamed feature metric prefix to '{candidate}'."
            )
        used_sanitized[candidate] = m_name
        sanitized_map[m_name] = candidate

    agg_columns: dict[str, pd.Series] = {}
    for m_name in observed_metrics:
        sanitized = sanitized_map[m_name]
        for agg_name in metric_agg_plan[m_name]:
            col_key = f"metric_{sanitized}_{agg_name}"
            if (agg_name, m_name) in unstacked.columns:
                agg_columns[col_key] = unstacked[(agg_name, m_name)].astype("float64")

    agg_df = pd.DataFrame(agg_columns, index=unstacked.index).reset_index()

    # Track valid non-null metric observations and original service prefixes per window
    svc_win_stats = (
        long_df.assign(_is_valid=long_df["metric_value"].notna())
        .groupby(["service_id", "window_start", "window_end"], sort=False, observed=True)
        .agg(
            _metrics_valid_count=("_is_valid", "sum"),
            _metrics_raw_services=("raw_service_name", lambda s: ",".join(sorted(set(s.astype(str))))),
        )
        .reset_index()
    )

    agg_df = pd.merge(
        agg_df,
        svc_win_stats,
        on=["service_id", "window_start", "window_end"],
        how="left",
    )

    return MetricsPreprocessResult(
        long_df=long_df,
        aggregated_df=agg_df,
        parse_errors=total_parse_errors,
        null_timestamps=null_ts_count,
        duplicate_count=duplicate_count,
        duplicates_removed=duplicates_removed,
        out_of_order_count=out_of_order_count,
        raw_missingness=raw_missingness,
        raw_missing_cells=raw_missing_cells,
        raw_total_cells=raw_total_cells,
        unparsed_columns=unparsed_columns,
        notes=notes,
        available=True,
    )
