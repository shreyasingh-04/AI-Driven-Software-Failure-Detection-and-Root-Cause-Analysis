"""Application log preprocessing and window-level keyword feature aggregation."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

import pandas as pd

from pipeline.ingestion.schema import REQUIRED_LOG_COLUMNS
from pipeline.preprocessing.alignment import (
    assign_time_windows,
    normalize_service_series,
    parse_unix_timestamps_to_utc,
    resolve_window_seconds,
)

# Heuristic keyword patterns used strictly for exploratory event counting.
# These do NOT represent verified log severity classifications when raw logs lack a severity field.
DEFAULT_ERROR_KEYWORDS: tuple[str, ...] = (
    "error",
    "err",
    "exception",
    "fail",
    "failed",
    "failure",
    "fatal",
    "critical",
    "panic",
    "traceback",
    "timeout",
    "deadline exceeded",
    "unavailable",
)
DEFAULT_WARNING_KEYWORDS: tuple[str, ...] = (
    "warn",
    "warning",
    "deprecated",
    "retry",
    "retrying",
    "backoff",
)


@dataclass
class LogsPreprocessResult:
    """Output of logs preprocessing for a single case or table."""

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


def _compile_keyword_pattern(
    override: Any,
    default_keywords: tuple[str, ...],
) -> re.Pattern[str]:
    """Compile a case-insensitive word-boundary regex for log keyword matching."""
    if override is None:
        terms = default_keywords
    elif isinstance(override, str):
        return re.compile(override, re.IGNORECASE)
    elif isinstance(override, (list, tuple, set)):
        terms = tuple(str(t).strip() for t in override if str(t).strip())
        if not terms:
            return re.compile(r"(?!x)x")
    else:
        raise TypeError("Log keyword configuration must be a regex string or list of keywords.")

    escaped = [re.escape(term) for term in terms]
    return re.compile(r"\b(?:" + "|".join(escaped) + r")\b", re.IGNORECASE)


def preprocess_logs(
    logs_df: pd.DataFrame | None,
    config: dict[str, Any] | None = None,
    alias_map: dict[str, str] | None = None,
) -> LogsPreprocessResult:
    """Clean, normalize service IDs, and aggregate log counts by service and time window."""
    empty_cleaned = pd.DataFrame(
        columns=[
            "timestamp",
            "window_start",
            "window_end",
            "container_name",
            "service_id",
            "message",
            "has_error_keyword",
            "has_warning_keyword",
        ]
    )
    empty_agg = pd.DataFrame(columns=["service_id", "window_start", "window_end"])

    if logs_df is None:
        return LogsPreprocessResult(
            cleaned_df=empty_cleaned,
            aggregated_df=empty_agg,
            raw_missingness=1.0,
            notes=["Logs table is unavailable (None)."],
            available=False,
        )

    if not isinstance(logs_df, pd.DataFrame):
        raise TypeError("logs_df must be a pandas DataFrame or None.")

    if logs_df.empty:
        return LogsPreprocessResult(
            cleaned_df=empty_cleaned,
            aggregated_df=empty_agg,
            raw_missingness=1.0,
            notes=["Logs table contains 0 rows."],
            available=False,
        )

    missing_cols = [c for c in REQUIRED_LOG_COLUMNS if c not in logs_df.columns]
    if missing_cols:
        raise ValueError(f"Logs DataFrame is missing required column(s): {missing_cols}")

    cfg = config or {}
    window_seconds = resolve_window_seconds(cfg)
    deduplicate_logs = bool(cfg.get("deduplicate_logs", False))
    notes: list[str] = []

    work_df = logs_df.copy()
    raw_total_cells = int(work_df.shape[0] * work_df.shape[1])
    raw_missing_cells = int(work_df.isna().sum().sum())
    raw_missingness = float(raw_missing_cells / raw_total_cells) if raw_total_cells > 0 else 1.0

    orig_cols = list(work_df.columns)
    duplicate_count = int(work_df.duplicated().sum())

    # Parse and audit timestamps on the raw table before optional deduplication so
    # duplicate removal never hides malformed timestamps or out-of-order rows.
    parsed_ts, ts_parse_errors, null_ts_count, out_of_order_count = parse_unix_timestamps_to_utc(
        work_df["timestamp"], unit="s"
    )
    work_df["_parsed_timestamp"] = parsed_ts

    duplicates_removed = 0
    if duplicate_count > 0:
        if deduplicate_logs:
            work_df = work_df.drop_duplicates(subset=orig_cols, keep="first").reset_index(drop=True)
            duplicates_removed = duplicate_count
            notes.append(
                f"Logs: removed {duplicates_removed} exact duplicate row(s) (deduplicate_logs=True)."
            )
        else:
            notes.append(
                f"Logs: detected {duplicate_count} exact duplicate row(s) and retained all events "
                "(deduplicate_logs=False; 1-second timestamp resolution can repeat identical messages)."
            )

    if ts_parse_errors > 0:
        notes.append(f"Logs: {ts_parse_errors} malformed timestamp value(s) could not be parsed.")
    if null_ts_count > 0:
        notes.append(f"Logs: {null_ts_count} row(s) had null timestamps and were excluded.")
    if out_of_order_count > 0:
        notes.append(f"Logs: detected {out_of_order_count} out-of-order timestamp transition(s); sorted chronologically.")

    work_df = work_df.loc[work_df["_parsed_timestamp"].notna()].copy()
    if work_df.empty:
        return LogsPreprocessResult(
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
            notes=notes + ["Logs: no valid timestamps remained after parsing."],
            available=False,
        )

    work_df = work_df.sort_values("_parsed_timestamp", kind="mergesort").reset_index(drop=True)

    # Preserve original container_name and normalize to canonical service_id
    work_df["service_id"] = normalize_service_series(work_df["container_name"], alias_map)
    missing_service_count = int(work_df["service_id"].isna().sum())
    if missing_service_count > 0:
        notes.append(
            f"Logs: {missing_service_count} row(s) had missing/empty container_name and could not be assigned to a service."
        )
        work_df = work_df.loc[work_df["service_id"].notna()].copy()

    if work_df.empty:
        return LogsPreprocessResult(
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
            notes=notes + ["Logs: no rows remained with valid service identifiers."],
            available=False,
        )

    win_start, win_end = assign_time_windows(work_df["_parsed_timestamp"], window_seconds=window_seconds)

    err_pattern = _compile_keyword_pattern(cfg.get("log_error_keywords"), DEFAULT_ERROR_KEYWORDS)
    warn_pattern = _compile_keyword_pattern(cfg.get("log_warning_keywords"), DEFAULT_WARNING_KEYWORDS)

    msg_series = work_df["message"].astype("string").fillna("")
    has_err = msg_series.str.contains(err_pattern, regex=True, na=False).astype("int64")
    has_warn = msg_series.str.contains(warn_pattern, regex=True, na=False).astype("int64")

    cleaned_df = pd.DataFrame(
        {
            "timestamp": work_df["_parsed_timestamp"],
            "window_start": win_start,
            "window_end": win_end,
            "container_name": work_df["container_name"],
            "service_id": work_df["service_id"].astype(str),
            "message": work_df["message"],
            "has_error_keyword": has_err,
            "has_warning_keyword": has_warn,
        }
    )

    notes.append(
        "Logs: error/warning keyword counts are heuristic text matches on 'message' and do not "
        "represent verified log severity classifications."
    )

    agg_df = (
        cleaned_df.groupby(["service_id", "window_start", "window_end"], sort=False, observed=True)
        .agg(
            log_count=("message", "size"),
            log_error_keyword_count=("has_error_keyword", "sum"),
            log_warning_keyword_count=("has_warning_keyword", "sum"),
            _logs_raw_containers=("container_name", lambda s: ",".join(sorted(set(s.astype(str))))),
        )
        .reset_index()
    )

    # Store counts as float64 so outer alignment preserves NaN cleanly where logs are absent
    for col in ("log_count", "log_error_keyword_count", "log_warning_keyword_count"):
        agg_df[col] = agg_df[col].astype("float64")
    agg_df["_logs_valid_count"] = agg_df["log_count"].astype("int64")

    return LogsPreprocessResult(
        cleaned_df=cleaned_df,
        aggregated_df=agg_df,
        parse_errors=ts_parse_errors,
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
