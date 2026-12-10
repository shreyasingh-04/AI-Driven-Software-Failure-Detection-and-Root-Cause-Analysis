"""Main preprocessing orchestrator for Member 2 (Data Preprocessing & Feature Extraction)."""

from __future__ import annotations

import copy
from typing import Any

import pandas as pd

from pipeline.common.contracts import validate_preprocessed_bundle
from pipeline.common.schemas import DataQualityReport, PreprocessedTelemetryBundle
from pipeline.features.extractor import extract_features
from pipeline.preprocessing.alignment import (
    align_signal_windows,
    build_service_alias_map,
    resolve_window_seconds,
)
from pipeline.preprocessing.logs import preprocess_logs
from pipeline.preprocessing.metrics import preprocess_metrics
from pipeline.preprocessing.traces import preprocess_traces


def _extract_case_entries(
    raw_data: dict[str, Any],
    selected_case_id: str | None,
) -> tuple[str, list[tuple[str, dict[str, Any]]], dict[str, Any] | None]:
    """Normalize supported Member 1 loader outputs into ``[(case_id, telemetry_dict), ...]``.

    Supports:
    - Full ``load_dataset()`` bundle containing ``cases`` and separated ``ground_truth``
    - Single ``load_case()`` dict containing ``case_id`` and ``telemetry``
    - ``RawDatasetBundle`` containing ``dataset_id`` and ``tables``
    """
    if not isinstance(raw_data, dict):
        raise TypeError("raw_data must be a dictionary produced by Member 1's loader.")

    ground_truth_copy: dict[str, Any] | None = None
    if "ground_truth" in raw_data and raw_data["ground_truth"] is not None:
        # Deep-copy only for isolated metadata storage; never used in feature computation.
        ground_truth_copy = copy.deepcopy(raw_data["ground_truth"])

    if "cases" in raw_data:
        cases = raw_data["cases"]
        if not isinstance(cases, dict) or not cases:
            raise ValueError("raw_data['cases'] must be a non-empty dictionary.")

        ordered_ids = list(raw_data.get("case_ids") or cases.keys())
        if selected_case_id is not None:
            if selected_case_id not in cases:
                raise ValueError(
                    f"Requested case_id '{selected_case_id}' not found in raw_data['cases']. "
                    f"Available: {sorted(cases.keys())}"
                )
            ordered_ids = [selected_case_id]
            if isinstance(ground_truth_copy, dict):
                if selected_case_id in ground_truth_copy:
                    ground_truth_copy = {selected_case_id: ground_truth_copy[selected_case_id]}
                else:
                    ground_truth_copy = None

        entries: list[tuple[str, dict[str, Any]]] = []
        for cid in ordered_ids:
            if cid not in cases:
                raise ValueError(f"case_id '{cid}' listed in case_ids is missing from raw_data['cases'].")
            case_obj = cases[cid]
            if not isinstance(case_obj, dict) or not isinstance(case_obj.get("telemetry"), dict):
                raise ValueError(f"Case '{cid}' must be a dict containing a 'telemetry' dict.")
            entries.append((str(cid), case_obj["telemetry"]))

        dataset_id = str(raw_data.get("dataset_id") or ordered_ids[0])
        return dataset_id, entries, ground_truth_copy

    if "telemetry" in raw_data:
        telemetry = raw_data["telemetry"]
        if not isinstance(telemetry, dict):
            raise ValueError("raw_data['telemetry'] must be a dictionary.")
        cid = str(raw_data.get("case_id") or "case_0")
        if selected_case_id is not None and selected_case_id != cid:
            raise ValueError(f"Requested case_id '{selected_case_id}' does not match '{cid}'.")
        return cid, [(cid, telemetry)], ground_truth_copy

    if "tables" in raw_data:
        tables = raw_data["tables"]
        if not isinstance(tables, dict):
            raise ValueError("raw_data['tables'] must be a dictionary.")
        dataset_id = str(raw_data.get("dataset_id") or "dataset")
        raw_meta = raw_data.get("metadata")
        if raw_meta is not None and not isinstance(raw_meta, dict):
            raise ValueError("raw_data['metadata'] must be a dictionary or None.")
        cid = str((raw_meta or {}).get("case_id") or dataset_id)
        if selected_case_id is not None and selected_case_id != cid:
            raise ValueError(f"Requested case_id '{selected_case_id}' does not match '{cid}'.")
        return dataset_id, [(cid, tables)], ground_truth_copy

    raise ValueError(
        "Unrecognized raw_data structure. Expected Member 1 output with 'cases', 'telemetry', or 'tables'."
    )


def preprocess_telemetry(
    raw_data: dict[str, Any],
    config: dict[str, Any] | None = None,
) -> PreprocessedTelemetryBundle:
    """Clean, normalize, align, and extract per-service/window features from raw telemetry.

    Ground-truth annotations (such as ``inject_time`` and ``root_cause_service``) are
    strictly isolated from feature engineering and never placed into ``feature_df`` or
    ``aligned_df``.

    Args:
        raw_data: Output from Member 1's ``load_dataset()`` or ``load_case()``, or a
            ``RawDatasetBundle`` dict.
        config: Optional configuration dictionary. Supported keys include:
            - ``window_seconds`` (int, default 60): Aggregation window width in seconds.
            - ``case_id`` (str | None): Optional single case ID to process from multi-case data.
            - ``service_aliases`` (dict[str, str]): Extra/override service alias mappings.
            - ``replace_default_service_aliases`` (bool, default False): Replace defaults.
            - ``deduplicate_logs`` (bool, default False): Drop exact duplicate log rows.
            - ``deduplicate_metrics`` (bool, default False): Drop exact duplicate metric rows.
            - ``deduplicate_traces`` (bool, default False): Drop exact duplicate trace rows.
            - ``log_error_keywords`` / ``log_warning_keywords``: Custom keyword list or regex.
            - ``metric_aggregations``: Custom per-metric aggregation tuples.
            - ``include_missing_indicators`` (bool, default True): Include ``missing_*`` columns.

    Returns:
        ``PreprocessedTelemetryBundle`` containing ``aligned_df``, ``feature_df``,
        ``quality_report``, and ``metadata``.
    """
    if config is not None and not isinstance(config, dict):
        raise TypeError("config must be a dictionary or None.")

    cfg: dict[str, Any] = dict(config) if config is not None else {}
    selected_case_id = cfg.get("case_id")
    if selected_case_id is not None:
        selected_case_id = str(selected_case_id)

    window_seconds = resolve_window_seconds(cfg)
    alias_map = build_service_alias_map(cfg)

    dataset_id, case_entries, isolated_ground_truth = _extract_case_entries(
        raw_data, selected_case_id=selected_case_id
    )

    aligned_parts: list[pd.DataFrame] = []
    all_notes: list[str] = []
    per_case_quality: dict[str, dict[str, Any]] = {}

    total_parse_errors = 0
    total_duplicate_count = 0
    total_duplicates_removed = 0
    total_out_of_order_count = 0

    signal_availability_counts = {"metrics": 0, "logs": 0, "traces": 0}
    signal_raw_missing_cells = {"metrics": 0, "logs": 0, "traces": 0}
    signal_raw_total_cells = {"metrics": 0, "logs": 0, "traces": 0}

    for cid, telemetry in case_entries:
        metrics_res = preprocess_metrics(telemetry.get("metrics"), config=cfg, alias_map=alias_map)
        logs_res = preprocess_logs(telemetry.get("logs"), config=cfg, alias_map=alias_map)
        traces_res = preprocess_traces(telemetry.get("traces"), config=cfg, alias_map=alias_map)

        case_aligned, _ = align_signal_windows(
            metrics_res.aggregated_df,
            logs_res.aggregated_df,
            traces_res.aggregated_df,
        )
        if not case_aligned.empty:
            case_aligned["case_id"] = cid
            aligned_parts.append(case_aligned)

        case_parse_errors = metrics_res.parse_errors + logs_res.parse_errors + traces_res.parse_errors
        case_dups = metrics_res.duplicate_count + logs_res.duplicate_count + traces_res.duplicate_count
        case_dups_removed = (
            metrics_res.duplicates_removed + logs_res.duplicates_removed + traces_res.duplicates_removed
        )
        case_ooo = (
            metrics_res.out_of_order_count + logs_res.out_of_order_count + traces_res.out_of_order_count
        )

        total_parse_errors += case_parse_errors
        total_duplicate_count += case_dups
        total_duplicates_removed += case_dups_removed
        total_out_of_order_count += case_ooo

        for sig_name, res in (
            ("metrics", metrics_res),
            ("logs", logs_res),
            ("traces", traces_res),
        ):
            if res.available:
                signal_availability_counts[sig_name] += 1
            signal_raw_missing_cells[sig_name] += res.raw_missing_cells
            signal_raw_total_cells[sig_name] += res.raw_total_cells
            for note in res.notes:
                tagged = f"[{cid}] {note}" if len(case_entries) > 1 else note
                if tagged not in all_notes:
                    all_notes.append(tagged)

        per_case_quality[cid] = {
            "available_signals": [
                s
                for s, r in (("metrics", metrics_res), ("logs", logs_res), ("traces", traces_res))
                if r.available
            ],
            "unavailable_signals": [
                s
                for s, r in (("metrics", metrics_res), ("logs", logs_res), ("traces", traces_res))
                if not r.available
            ],
            "parse_errors": case_parse_errors,
            "duplicate_count": case_dups,
            "duplicates_removed": case_dups_removed,
            "out_of_order_count": case_ooo,
            "aligned_rows": int(len(case_aligned)),
        }

    if aligned_parts:
        aligned_df = pd.concat(aligned_parts, ignore_index=True, sort=False)
        if aligned_df.duplicated(subset=["service_id", "window_start", "window_end"]).any():
            raise ValueError(
                "Overlapping (service_id, window_start, window_end) windows detected across multiple cases. "
                "Specify config={'case_id': '<case_id>'} to preprocess an individual case."
            )
        aligned_df = aligned_df.sort_values(["window_start", "service_id"], kind="mergesort").reset_index(
            drop=True
        )
    else:
        aligned_df = pd.DataFrame(
            columns=[
                "service_id",
                "window_start",
                "window_end",
                "missing_metrics",
                "missing_logs",
                "missing_traces",
            ]
        )

    feature_df, feature_columns = extract_features(aligned_df, config=cfg)

    n_cases = len(case_entries)
    unavailable_signals = [
        sig_name
        for sig_name in ("metrics", "logs", "traces")
        if signal_availability_counts[sig_name] == 0
    ]

    # Calculate honest, data-driven missingness ratios in [0.0, 1.0] weighted by raw cells
    missingness: dict[str, float] = {}
    for sig_name in ("metrics", "logs", "traces"):
        tot_cells = signal_raw_total_cells[sig_name]
        miss_cells = signal_raw_missing_cells[sig_name]
        if signal_availability_counts[sig_name] == 0 or tot_cells == 0:
            missingness[sig_name] = 1.0
        else:
            missingness[sig_name] = round(float(miss_cells / tot_cells), 6)

    n_aligned = len(aligned_df)
    for sig_name in ("metrics", "logs", "traces"):
        ind_col = f"missing_{sig_name}"
        if n_aligned > 0 and ind_col in aligned_df.columns:
            missingness[f"aligned_{sig_name}_windows"] = round(
                float(aligned_df[ind_col].sum() / n_aligned), 6
            )
        else:
            missingness[f"aligned_{sig_name}_windows"] = 1.0

    if n_aligned > 0 and feature_columns:
        total_feat_cells = int(len(feature_df) * len(feature_columns))
        na_feat_cells = int(feature_df[feature_columns].isna().sum().sum())
        missingness["feature_df_cells"] = round(float(na_feat_cells / total_feat_cells), 6)
    else:
        missingness["feature_df_cells"] = 1.0 if n_aligned == 0 else 0.0

    # Document calculation rules and assumptions transparently in quality notes
    summary_notes = [
        f"Window aggregation width: {window_seconds}s UTC epoch-aligned fixed windows.",
        f"Service alias mapping applied: {alias_map}.",
        (
            "Missingness definition: 'metrics'/'logs'/'traces' reflect raw missing-cell ratio "
            "weighted by total raw cells across processed case(s) (1.0 when signal unavailable); "
            "'aligned_<signal>_windows' reflects fraction of (service_id, window) rows lacking "
            "valid observations for that signal; 'feature_df_cells' reflects NaN ratio across "
            "extracted numeric feature columns (missing values are never filled with zero)."
        ),
        (
            f"Duplicate handling: detected {total_duplicate_count} exact duplicate row(s); "
            f"removed {total_duplicates_removed} row(s) "
            f"(deduplicate_logs={bool(cfg.get('deduplicate_logs', False))}, "
            f"deduplicate_metrics={bool(cfg.get('deduplicate_metrics', False))}, "
            f"deduplicate_traces={bool(cfg.get('deduplicate_traces', False))})."
        ),
        (
            "Ground-truth isolation: ground_truth annotations (inject_time, root_cause_service, "
            "fault_type) were excluded from feature extraction and placed only in metadata['ground_truth']."
        ),
    ]
    for sig_name in ("metrics", "logs", "traces"):
        avail_cnt = signal_availability_counts[sig_name]
        if 0 < avail_cnt < n_cases:
            summary_notes.append(
                f"Signal '{sig_name}' was available in {avail_cnt}/{n_cases} processed case(s)."
            )

    notes = all_notes + [n for n in summary_notes if n not in all_notes]

    quality_report: DataQualityReport = {
        "missingness": missingness,
        "parse_errors": int(total_parse_errors),
        "duplicate_count": int(total_duplicate_count),
        "out_of_order_count": int(total_out_of_order_count),
        "unavailable_signals": unavailable_signals,
        "notes": notes,
    }

    missing_indicator_cols = [
        c for c in feature_df.columns if c.startswith("missing_")
    ]
    service_ids = sorted(feature_df["service_id"].unique().tolist()) if not feature_df.empty else []

    metadata: dict[str, Any] = {
        "dataset_id": dataset_id,
        "processed_case_ids": [cid for cid, _ in case_entries],
        "window_seconds": window_seconds,
        "service_aliases": alias_map,
        "feature_columns": feature_columns,
        "missing_indicator_columns": missing_indicator_cols,
        "row_count": int(len(feature_df)),
        "service_ids": service_ids,
        "duplicates_removed": int(total_duplicates_removed),
        "per_case_quality": per_case_quality,
        "ground_truth": isolated_ground_truth,
        "ground_truth_isolated": True,
        "ground_truth_note": (
            "Ground truth is stored in metadata['ground_truth'] strictly for downstream evaluation "
            "and must never be included in model training or feature_df."
        ),
    }

    bundle: PreprocessedTelemetryBundle = {
        "aligned_df": aligned_df,
        "feature_df": feature_df,
        "quality_report": quality_report,
        "metadata": metadata,
    }
    validate_preprocessed_bundle(bundle)
    return bundle
