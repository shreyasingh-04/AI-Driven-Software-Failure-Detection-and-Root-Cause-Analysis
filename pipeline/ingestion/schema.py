"""Schema definitions and annotation parsers verified against RCAEval RE2-OB."""

from __future__ import annotations

import re
from typing import Any

SUPPORTED_TABLE_EXTENSIONS = (".parquet", ".csv")

# Verified RE2-OB case directory convention:
#   re2ob_<root_cause_service>_<fault_type>_<repetition>
# Also supports general RCAEval suite/system naming such as re1ob, re2tt, re3ob.
RCAEVAL_CASE_PATTERN = re.compile(
    r"^(?P<suite>re[123])(?P<system>ob|ss|tt)_(?P<service>[a-z0-9-]+)_(?P<fault>[a-z0-9]+)_(?P<repetition>\d+)$"
)

KNOWN_RE2OB_FAULTS = frozenset({"cpu", "mem", "disk", "delay", "loss", "socket"})

# Verified columns in released RE2-OB Parquet files
REQUIRED_METRICS_TIMESTAMP_COL = "time"
KNOWN_METRIC_SUFFIXES = frozenset(
    {
        "cpu",
        "mem",
        "diskio",
        "socket",
        "workload",
        "error",
        "latency-50",
        "latency-90",
    }
)

# Released RE2-OB logs.parquet has (timestamp, container_name, message).
# RCAEval converter docs also allow optional columns (time, level, req_path, error).
REQUIRED_LOG_COLUMNS = ("timestamp", "container_name", "message")
KNOWN_LOG_COLUMNS = frozenset(
    {"timestamp", "container_name", "message", "time", "level", "req_path", "error"}
)

# Released RE2-OB traces.parquet has all 11 columns below.
REQUIRED_TRACE_COLUMNS = ("traceID", "spanID", "serviceName", "duration")
KNOWN_TRACE_COLUMNS = frozenset(
    {
        "time",
        "traceID",
        "spanID",
        "serviceName",
        "methodName",
        "operationName",
        "parentSpanID",
        "startTimeMillis",
        "startTime",
        "duration",
        "statusCode",
    }
)


def parse_case_annotations(case_id: str) -> dict[str, Any]:
    """Extract ground-truth metadata encoded in an RCAEval case directory name.

    Returns ``None`` fields when ``case_id`` does not follow the RCAEval naming
    convention (for example, synthetic test fixtures or custom datasets).
    """
    match = RCAEVAL_CASE_PATTERN.match(case_id)
    if not match:
        return {
            "suite": None,
            "system": None,
            "root_cause_service": None,
            "fault_type": None,
            "repetition": None,
            "label_source": None,
        }

    return {
        "suite": match.group("suite").upper(),
        "system": match.group("system").upper(),
        "root_cause_service": match.group("service"),
        "fault_type": match.group("fault"),
        "repetition": int(match.group("repetition")),
        "label_source": "directory_name",
    }


def extract_metric_services_and_types(columns: list[str]) -> dict[str, Any]:
    """Split ``<service>_<metric>`` column names into service prefixes and suffixes."""
    service_prefixes: set[str] = set()
    metric_suffixes: set[str] = set()
    columns_without_separator: list[str] = []
    unexpected_suffixes: list[str] = []

    for col in columns:
        if col == REQUIRED_METRICS_TIMESTAMP_COL:
            continue
        if "_" not in col:
            columns_without_separator.append(col)
            continue
        service, suffix = col.split("_", 1)
        service_prefixes.add(service)
        metric_suffixes.add(suffix)
        if suffix not in KNOWN_METRIC_SUFFIXES:
            unexpected_suffixes.append(col)

    return {
        "service_prefixes": sorted(service_prefixes),
        "metric_suffixes": sorted(metric_suffixes),
        "columns_without_separator": sorted(columns_without_separator),
        "unexpected_metric_columns": sorted(unexpected_suffixes),
    }
