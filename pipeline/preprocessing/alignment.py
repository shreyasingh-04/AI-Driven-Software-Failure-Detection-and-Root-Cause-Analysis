"""Timestamp normalization, service alias mapping, and window alignment helpers."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

# Default cross-signal alias mapping verified on RCAEval RE2-OB:
# Traces emit "frontendservice" whereas metrics and logs emit "frontend".
# "frontend-external" is intentionally NOT merged into "frontend".
DEFAULT_SERVICE_ALIASES: dict[str, str] = {
    "frontendservice": "frontend",
}


def resolve_window_seconds(config: dict[str, Any] | None) -> int:
    """Resolve and validate the aggregation window size in seconds (default 60)."""
    if not config:
        return 60

    raw = config.get("window_seconds")
    if raw is None and "window_size" in config:
        raw = config["window_size"]
    if raw is None:
        return 60

    if isinstance(raw, bool):
        raise ValueError("window_seconds must be a positive integer, got bool.")

    if isinstance(raw, str):
        cleaned = raw.strip().lower()
        if cleaned.endswith("s"):
            cleaned = cleaned[:-1].strip()
        elif cleaned.endswith("min"):
            minutes = int(cleaned[:-3].strip())
            if minutes <= 0:
                raise ValueError("window_seconds must be positive.")
            return minutes * 60
        elif cleaned.endswith("m"):
            minutes = int(cleaned[:-1].strip())
            if minutes <= 0:
                raise ValueError("window_seconds must be positive.")
            return minutes * 60
        raw_num = int(cleaned)
    else:
        if isinstance(raw, float) and not raw.is_integer():
            raise ValueError(f"window_seconds must be a whole number of seconds, got {raw!r}.")
        raw_num = int(raw)

    if raw_num <= 0:
        raise ValueError(f"window_seconds must be a positive integer, got {raw!r}.")
    return raw_num


def build_service_alias_map(config: dict[str, Any] | None = None) -> dict[str, str]:
    """Build the service alias mapping from defaults and optional config overrides."""
    cfg = config or {}
    replace_defaults = bool(cfg.get("replace_default_service_aliases", False))
    aliases: dict[str, str] = {} if replace_defaults else dict(DEFAULT_SERVICE_ALIASES)

    custom_aliases = cfg.get("service_aliases")
    if custom_aliases is not None:
        if not isinstance(custom_aliases, dict):
            raise TypeError("config['service_aliases'] must be a dict mapping raw_name -> canonical_id.")
        for raw_name, canonical_name in custom_aliases.items():
            raw_key = str(raw_name).strip()
            canon_val = str(canonical_name).strip()
            if not raw_key or not canon_val:
                raise ValueError("Service alias keys and values must be non-empty strings.")
            aliases[raw_key] = canon_val

    return aliases


def normalize_service_name(
    name: Any,
    alias_map: dict[str, str] | None = None,
) -> str | None:
    """Normalize a single service/container identifier using ``alias_map``."""
    if name is None or pd.isna(name):
        return None
    cleaned = str(name).strip()
    if not cleaned:
        return None
    if alias_map:
        return alias_map.get(cleaned, cleaned)
    return cleaned


def normalize_service_series(
    series: pd.Series,
    alias_map: dict[str, str] | None = None,
) -> pd.Series:
    """Vectorized normalization of service identifiers while preserving nulls as NA."""
    cleaned = series.astype("string").str.strip()
    cleaned = cleaned.mask(cleaned == "", pd.NA)
    if not alias_map:
        return cleaned
    return cleaned.map(lambda val: pd.NA if pd.isna(val) else alias_map.get(str(val), str(val))).astype("string")


def parse_unix_timestamps_to_utc(
    series: pd.Series,
    *,
    unit: str = "s",
) -> tuple[pd.Series, int, int, int]:
    """Parse Unix timestamps (seconds or milliseconds) into UTC ``datetime64[ns, UTC]``.

    Returns:
        ``(parsed_utc_series, parse_error_count, null_count, out_of_order_count)``
    """
    if series.empty:
        empty_ts = pd.Series(pd.DatetimeIndex([], tz="UTC").as_unit("ns"), index=series.index)
        return empty_ts, 0, 0, 0

    if pd.api.types.is_bool_dtype(series):
        null_mask = series.isna()
        null_count = int(null_mask.sum())
        parse_errors = int((~null_mask).sum())
        parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns, UTC]")
    elif pd.api.types.is_datetime64_any_dtype(series):
        null_mask = series.isna()
        null_count = int(null_mask.sum())
        if getattr(series.dt, "tz", None) is None:
            parsed = series.dt.tz_localize("UTC")
        else:
            parsed = series.dt.tz_convert("UTC")
        parsed = parsed.dt.as_unit("ns")
        parse_errors = 0
    else:
        # Treat null or blank strings as missingness rather than malformed parse errors.
        is_na = series.isna()
        if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
            stripped = series.astype("string").str.strip()
            blank_mask = stripped.isna() | (stripped == "")
        else:
            blank_mask = is_na

        null_count = int(blank_mask.sum())
        # Reject Python bool objects mixed inside object-dtype Series so True/False never become 1/0.
        if pd.api.types.is_object_dtype(series):
            bool_obj_mask = series.map(lambda val: isinstance(val, bool))
            sanitized_series = series.mask(bool_obj_mask, np.nan)
        else:
            sanitized_series = series

        numeric = pd.to_numeric(sanitized_series, errors="coerce")
        numeric_float = numeric.astype("float64")
        inf_mask = np.isinf(numeric_float.to_numpy(na_value=0.0))
        if inf_mask.any():
            numeric = numeric.mask(pd.Series(inf_mask, index=series.index), np.nan)

        # Avoid out-of-bounds integer/float overflow during pd.to_datetime
        parsed = pd.to_datetime(numeric, unit=unit, utc=True, errors="coerce")
        parsed = parsed.dt.as_unit("ns")

        non_missing_mask = ~blank_mask
        parse_errors = int((non_missing_mask & parsed.isna()).sum())

    valid_ts = parsed.dropna()
    if len(valid_ts) >= 2:
        out_of_order_count = int((valid_ts.diff() < pd.Timedelta(0)).sum())
    else:
        out_of_order_count = 0

    return parsed, parse_errors, null_count, out_of_order_count


def assign_time_windows(
    timestamps: pd.Series,
    window_seconds: int = 60,
) -> tuple[pd.Series, pd.Series]:
    """Assign UTC epoch-aligned ``(window_start, window_end)`` bounds for each timestamp."""
    if window_seconds <= 0:
        raise ValueError(f"window_seconds must be positive, got {window_seconds}.")

    ts_ns = timestamps.dt.as_unit("ns")
    window_start = ts_ns.dt.floor(f"{window_seconds}s").dt.as_unit("ns")
    offset = pd.to_timedelta(window_seconds, unit="s").as_unit("ns")
    window_end = (window_start + offset).dt.as_unit("ns")
    return window_start, window_end


def _merge_provenance_values(left: pd.Series, right: pd.Series) -> pd.Series:
    """Combine comma-separated raw service names without inventing entries."""
    combined = pd.Series(pd.NA, index=left.index, dtype="string")
    both = left.notna() & right.notna()
    only_left = left.notna() & right.isna()
    only_right = left.isna() & right.notna()

    combined.loc[only_left] = left.loc[only_left].astype("string")
    combined.loc[only_right] = right.loc[only_right].astype("string")
    if both.any():
        merged_vals = [
            ",".join(sorted({p for p in f"{l_val},{r_val}".split(",") if p}))
            for l_val, r_val in zip(left.loc[both], right.loc[both])
        ]
        combined.loc[both] = pd.Series(merged_vals, index=left.loc[both].index, dtype="string")
    return combined


def align_signal_windows(
    metrics_agg: pd.DataFrame | None,
    logs_agg: pd.DataFrame | None,
    traces_agg: pd.DataFrame | None,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Outer-align independently aggregated signal tables by canonical service and window.

    No artificial service-window rows are synthesized when no signal has data, and
    missing signal measurements remain ``NaN`` rather than being filled with zero.
    """
    key_cols = ["service_id", "window_start", "window_end"]
    available_tables: list[tuple[str, pd.DataFrame]] = []

    for sig_name, df in (
        ("metrics", metrics_agg),
        ("logs", logs_agg),
        ("traces", traces_agg),
    ):
        if df is not None and not df.empty:
            available_tables.append((sig_name, df.copy()))

    if not available_tables:
        empty = pd.DataFrame(
            columns=[
                "service_id",
                "window_start",
                "window_end",
                "missing_metrics",
                "missing_logs",
                "missing_traces",
            ]
        )
        return empty, {
            "aligned_metrics_windows": 1.0,
            "aligned_logs_windows": 1.0,
            "aligned_traces_windows": 1.0,
        }

    aligned = available_tables[0][1]
    for _, next_df in available_tables[1:]:
        aligned = pd.merge(aligned, next_df, on=key_cols, how="outer", sort=False)

    # Compute missing_<signal> indicator columns (int64 0/1) based on valid observation counts.
    for sig_name, count_col in (
        ("metrics", "_metrics_valid_count"),
        ("logs", "_logs_valid_count"),
        ("traces", "_traces_valid_count"),
    ):
        indicator_col = f"missing_{sig_name}"
        if count_col in aligned.columns:
            valid_counts = pd.to_numeric(aligned[count_col], errors="coerce").fillna(0)
            aligned[indicator_col] = (valid_counts <= 0).astype("int64")
        else:
            aligned[indicator_col] = pd.Series(1, index=aligned.index, dtype="int64")

    # Preserve original raw service/container names from each signal into a clean provenance column
    raw_cols = [c for c in ("_metrics_raw_services", "_logs_raw_containers", "_traces_raw_services") if c in aligned.columns]
    if raw_cols:
        raw_combined = aligned[raw_cols[0]].astype("string")
        for col in raw_cols[1:]:
            raw_combined = _merge_provenance_values(raw_combined, aligned[col].astype("string"))
        aligned["raw_service_names"] = raw_combined

    internal_cols = [
        c
        for c in (
            "_metrics_valid_count",
            "_logs_valid_count",
            "_traces_valid_count",
            "_metrics_raw_services",
            "_logs_raw_containers",
            "_traces_raw_services",
        )
        if c in aligned.columns
    ]
    if internal_cols:
        aligned = aligned.drop(columns=internal_cols)

    aligned["service_id"] = aligned["service_id"].astype(str)
    aligned["window_start"] = pd.to_datetime(aligned["window_start"], utc=True).dt.as_unit("ns")
    aligned["window_end"] = pd.to_datetime(aligned["window_end"], utc=True).dt.as_unit("ns")
    aligned = aligned.sort_values(["window_start", "service_id"], kind="mergesort").reset_index(drop=True)

    n_rows = len(aligned)
    window_missingness = {
        "aligned_metrics_windows": float(aligned["missing_metrics"].sum() / n_rows) if n_rows else 1.0,
        "aligned_logs_windows": float(aligned["missing_logs"].sum() / n_rows) if n_rows else 1.0,
        "aligned_traces_windows": float(aligned["missing_traces"].sum() / n_rows) if n_rows else 1.0,
    }
    return aligned, window_missingness
