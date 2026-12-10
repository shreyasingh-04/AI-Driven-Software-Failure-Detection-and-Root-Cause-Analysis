"""Distributed trace span preprocessing and per-service window aggregation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from pipeline.ingestion.schema import REQUIRED_TRACE_COLUMNS
from pipeline.preprocessing.alignment import (
    assign_time_windows,
    normalize_service_series,
    parse_unix_timestamps_to_utc,
    resolve_window_seconds,
)

_OK_STATUS_STRINGS = frozenset({"0", "ok", "unset", "success"})
_ERROR_STATUS_STRINGS = frozenset({"error", "err", "fail", "failed"})


@dataclass
class TracesPreprocessResult:
    """Output of traces preprocessing for a single case or table."""

    cleaned_df: pd.DataFrame
    aggregated_df: pd.DataFrame
    parse_errors: int = 0
    null_timestamps: int = 0
    duplicate_count: int = 0
    duplicates_removed: int = 0
    out_of_order_count: int = 0
    raw_missingness: float = 0.0
    raw_missing_cells: int = 0
    raw_total_cells: int = 0
    notes: list[str] = field(default_factory=list)
    available: bool = True


def _interpret_status_codes(
    series: pd.Series | None,
    index: pd.Index,
) -> tuple[pd.Series, pd.Series, int]:
    """Interpret span status codes without guessing unknown/null values.

    Rejects boolean values and non-finite (+/-inf) numbers as unparseable rather
    than treating them as valid error status codes.

    Returns ``(is_interpretable_int, is_error_int, unparseable_non_null_count)``.
    """
    if series is None:
        zeros = pd.Series(0, index=index, dtype="int64")
        return zeros, zeros, 0

    if pd.api.types.is_bool_dtype(series):
        non_null = series.notna()
        zeros = pd.Series(0, index=index, dtype="int64")
        return zeros, zeros, int(non_null.sum())

    if pd.api.types.is_numeric_dtype(series):
        vals_float = series.to_numpy(dtype="float64", na_value=np.nan)
        finite_mask = pd.Series(np.isfinite(vals_float), index=index)
        non_null = series.notna()
        inf_errors = int((non_null & ~finite_mask).sum())
        is_err = finite_mask & (series != 0)
        return finite_mask.astype("int64"), is_err.astype("int64"), inf_errors

    str_vals = series.astype("string").str.strip()
    non_blank = str_vals.notna() & (str_vals != "")

    if pd.api.types.is_object_dtype(series):
        bool_obj_mask = series.map(lambda val: isinstance(val, bool))
        sanitized_str = str_vals.mask(bool_obj_mask, pd.NA)
    else:
        sanitized_str = str_vals

    numeric = pd.to_numeric(sanitized_str, errors="coerce")
    num_float = numeric.to_numpy(dtype="float64", na_value=np.nan)
    num_finite = pd.Series(np.isfinite(num_float), index=index)
    num_valid = numeric.notna() & num_finite
    num_err = num_valid & (numeric != 0)

    lowered = sanitized_str.str.lower()
    str_ok = (~numeric.notna()) & non_blank & lowered.isin(_OK_STATUS_STRINGS)
    str_err = (~numeric.notna()) & non_blank & lowered.isin(_ERROR_STATUS_STRINGS)

    interpretable = num_valid | str_ok | str_err
    is_error = num_err | str_err
    unparseable = int((non_blank & ~interpretable).sum())
    return interpretable.astype("int64"), is_error.astype("int64"), unparseable


def preprocess_traces(
    traces_df: pd.DataFrame | None,
    config: dict[str, Any] | None = None,
    alias_map: dict[str, str] | None = None,
) -> TracesPreprocessResult:
    """Clean trace spans using ``startTimeMillis`` and aggregate per-service window features.

    Important rules:
    - Never uses the ``HH:MM`` clock string in ``time`` as the primary timestamp.
    - Preserves null values (including root spans with missing ``parentSpanID`` and
      frontend spans with missing ``methodName``/``statusCode``).
    - Preserves ``duration`` in its raw source units without assuming/converting units.
    """
    empty_cleaned = pd.DataFrame(
        columns=[
            "timestamp",
            "window_start",
            "window_end",
            "traceID",
            "spanID",
            "parentSpanID",
            "serviceName",
            "service_id",
            "methodName",
            "operationName",
            "startTimeMillis",
            "startTime",
            "duration",
            "statusCode",
        ]
    )
    empty_agg = pd.DataFrame(columns=["service_id", "window_start", "window_end"])

    if traces_df is None:
        return TracesPreprocessResult(
            cleaned_df=empty_cleaned,
            aggregated_df=empty_agg,
            raw_missingness=1.0,
            notes=["Traces table is unavailable (None)."],
            available=False,
        )

    if not isinstance(traces_df, pd.DataFrame):
        raise TypeError("traces_df must be a pandas DataFrame or None.")

    if traces_df.empty:
        return TracesPreprocessResult(
            cleaned_df=empty_cleaned,
            aggregated_df=empty_agg,
            raw_missingness=1.0,
            notes=["Traces table contains 0 rows."],
            available=False,
        )

    missing_cols = [c for c in REQUIRED_TRACE_COLUMNS if c not in traces_df.columns]
    if missing_cols:
        raise ValueError(f"Traces DataFrame is missing required column(s): {missing_cols}")

    cfg = config or {}
    window_seconds = resolve_window_seconds(cfg)
    notes: list[str] = []

    work_df = traces_df.copy()
    raw_total_cells = int(work_df.shape[0] * work_df.shape[1])
    raw_missing_cells = int(work_df.isna().sum().sum())
    raw_missingness = float(raw_missing_cells / raw_total_cells) if raw_total_cells > 0 else 1.0

    orig_cols = list(work_df.columns)
    duplicate_count = int(work_df.duplicated().sum())

    if "startTimeMillis" in work_df.columns:
        ts_col = "startTimeMillis"
        ts_unit = "ms"
    elif "startTime" in work_df.columns:
        ts_col = "startTime"
        ts_unit = "us"
        notes.append("Traces: 'startTimeMillis' column absent; falling back to 'startTime' (microseconds).")
    else:
        raise ValueError(
            "Traces DataFrame must include 'startTimeMillis' (primary timestamp) or 'startTime'; "
            "the 'HH:MM' 'time' column is not valid for epoch alignment."
        )

    # Parse and audit timestamps on the raw table before optional deduplication so
    # duplicate removal never hides malformed timestamps or out-of-order rows.
    parsed_ts, ts_parse_errors, null_ts_count, out_of_order_count = parse_unix_timestamps_to_utc(
        work_df[ts_col], unit=ts_unit
    )
    work_df["_parsed_timestamp"] = parsed_ts

    duplicates_removed = 0
    if duplicate_count > 0:
        if bool(cfg.get("deduplicate_traces", False)):
            work_df = work_df.drop_duplicates(subset=orig_cols, keep="first").reset_index(drop=True)
            duplicates_removed = duplicate_count
            notes.append(
                f"Traces: removed {duplicates_removed} exact duplicate row(s) (deduplicate_traces=True)."
            )
        else:
            notes.append(
                f"Traces: detected {duplicate_count} exact duplicate row(s); retained (deduplicate_traces=False)."
            )

    if ts_parse_errors > 0:
        notes.append(f"Traces: {ts_parse_errors} malformed '{ts_col}' timestamp value(s) could not be parsed.")
    if null_ts_count > 0:
        notes.append(f"Traces: {null_ts_count} row(s) had null '{ts_col}' timestamps and were excluded.")
    if out_of_order_count > 0:
        notes.append(
            f"Traces: detected {out_of_order_count} out-of-order '{ts_col}' transition(s); sorted chronologically."
        )

    work_df = work_df.loc[work_df["_parsed_timestamp"].notna()].copy()
    if work_df.empty:
        return TracesPreprocessResult(
            cleaned_df=empty_cleaned,
            aggregated_df=empty_agg,
            parse_errors=ts_parse_errors,
            null_timestamps=null_ts_count,
            duplicate_count=duplicate_count,
            duplicates_removed=duplicates_removed,
            out_of_order_count=out_of_order_count,
            raw_missingness=raw_missingness,
            raw_missing_cells=raw_missing_cells,
            raw_total_cells=raw_total_cells,
            notes=notes + ["Traces: no valid timestamps remained after parsing."],
            available=False,
        )

    work_df = work_df.sort_values("_parsed_timestamp", kind="mergesort").reset_index(drop=True)

    # Normalize serviceName -> service_id while preserving raw serviceName
    work_df["service_id"] = normalize_service_series(work_df["serviceName"], alias_map)
    missing_svc = int(work_df["service_id"].isna().sum())
    if missing_svc > 0:
        notes.append(f"Traces: {missing_svc} row(s) had missing 'serviceName' and were excluded.")
        work_df = work_df.loc[work_df["service_id"].notna()].copy()

    if work_df.empty:
        return TracesPreprocessResult(
            cleaned_df=empty_cleaned,
            aggregated_df=empty_agg,
            parse_errors=ts_parse_errors,
            null_timestamps=null_ts_count,
            duplicate_count=duplicate_count,
            duplicates_removed=duplicates_removed,
            out_of_order_count=out_of_order_count,
            raw_missingness=raw_missingness,
            raw_missing_cells=raw_missing_cells,
            raw_total_cells=raw_total_cells,
            notes=notes + ["Traces: no rows remained with valid 'serviceName'."],
            available=False,
        )

    # Safe duration parsing without unit conversion
    raw_dur = work_df["duration"]
    if pd.api.types.is_object_dtype(raw_dur) or pd.api.types.is_string_dtype(raw_dur):
        dur_non_missing = raw_dur.astype("string").str.strip()
        dur_non_missing = dur_non_missing.notna() & (dur_non_missing != "")
    else:
        dur_non_missing = raw_dur.notna()

    parsed_dur = pd.to_numeric(raw_dur, errors="coerce").astype("float64")
    inf_dur = np.isinf(parsed_dur.to_numpy(na_value=0.0))
    if inf_dur.any():
        parsed_dur = parsed_dur.mask(pd.Series(inf_dur, index=parsed_dur.index), np.nan)
    dur_parse_errors = int((dur_non_missing & parsed_dur.isna()).sum())
    if dur_parse_errors > 0:
        notes.append(f"Traces: {dur_parse_errors} malformed 'duration' value(s) were converted to NaN.")

    status_series = work_df["statusCode"] if "statusCode" in work_df.columns else None
    status_interpretable, status_is_error, status_parse_errors = _interpret_status_codes(
        status_series, work_df.index
    )
    if status_parse_errors > 0:
        notes.append(
            f"Traces: {status_parse_errors} non-interpretable 'statusCode' value(s) were treated as unknown."
        )

    # Report missing optional span attributes transparently
    if "parentSpanID" in work_df.columns:
        root_count = int(work_df["parentSpanID"].isna().sum())
        if root_count > 0:
            notes.append(f"Traces: retained {root_count} root span(s) with null 'parentSpanID'.")
    if "methodName" in work_df.columns:
        null_method_count = int(work_df["methodName"].isna().sum())
        if null_method_count > 0:
            notes.append(f"Traces: {null_method_count} span(s) have null 'methodName' (preserved).")
    if "statusCode" in work_df.columns:
        null_status_count = int(work_df["statusCode"].isna().sum())
        if null_status_count > 0:
            notes.append(
                f"Traces: {null_status_count} span(s) have null 'statusCode'; error counts remain NaN "
                "for service-windows with no interpretable status codes."
            )
    else:
        notes.append("Traces: 'statusCode' column absent; 'trace_error_status_count' will remain NaN.")

    notes.append("Traces: 'duration' is aggregated in raw source units without unit conversion.")

    win_start, win_end = assign_time_windows(work_df["_parsed_timestamp"], window_seconds=window_seconds)

    cleaned_df = pd.DataFrame(
        {
            "timestamp": work_df["_parsed_timestamp"],
            "window_start": win_start,
            "window_end": win_end,
            "traceID": work_df["traceID"],
            "spanID": work_df["spanID"],
            "parentSpanID": work_df["parentSpanID"] if "parentSpanID" in work_df.columns else pd.NA,
            "serviceName": work_df["serviceName"],
            "service_id": work_df["service_id"].astype(str),
            "methodName": work_df["methodName"] if "methodName" in work_df.columns else pd.NA,
            "operationName": work_df["operationName"] if "operationName" in work_df.columns else pd.NA,
            "startTimeMillis": work_df["startTimeMillis"] if "startTimeMillis" in work_df.columns else pd.NA,
            "startTime": work_df["startTime"] if "startTime" in work_df.columns else pd.NA,
            "duration": parsed_dur,
            "statusCode": work_df["statusCode"] if "statusCode" in work_df.columns else pd.NA,
            "_status_interpretable": status_interpretable,
            "_status_is_error": status_is_error,
        }
    )

    grouped = cleaned_df.groupby(
        ["service_id", "window_start", "window_end"], sort=False, observed=True
    )
    agg_df = grouped.agg(
        trace_span_count=("spanID", "size"),
        trace_duration_mean=("duration", "mean"),
        trace_duration_max=("duration", "max"),
        _status_valid_sum=("_status_interpretable", "sum"),
        _status_error_sum=("_status_is_error", "sum"),
        _traces_raw_services=("serviceName", lambda s: ",".join(sorted(set(s.astype(str))))),
    ).reset_index()

    agg_df["trace_span_count"] = agg_df["trace_span_count"].astype("float64")
    agg_df["trace_duration_mean"] = agg_df["trace_duration_mean"].astype("float64")
    agg_df["trace_duration_max"] = agg_df["trace_duration_max"].astype("float64")
    agg_df["trace_error_status_count"] = np.where(
        agg_df["_status_valid_sum"] > 0,
        agg_df["_status_error_sum"].astype("float64"),
        np.nan,
    )
    agg_df["_traces_valid_count"] = agg_df["trace_span_count"].astype("int64")
    agg_df = agg_df.drop(columns=["_status_valid_sum", "_status_error_sum"])

    cleaned_df = cleaned_df.drop(columns=["_status_interpretable", "_status_is_error"])

    total_parse_errors = ts_parse_errors + dur_parse_errors + status_parse_errors

    return TracesPreprocessResult(
        cleaned_df=cleaned_df,
        aggregated_df=agg_df,
        parse_errors=total_parse_errors,
        null_timestamps=null_ts_count,
        duplicate_count=duplicate_count,
        duplicates_removed=duplicates_removed,
        out_of_order_count=out_of_order_count,
        raw_missingness=raw_missingness,
        raw_missing_cells=raw_missing_cells,
        raw_total_cells=raw_total_cells,
        notes=notes,
        available=True,
    )
