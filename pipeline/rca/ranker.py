
"""Evidence-based Root Cause Analysis (RCA) ranker (Member 4)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pandas as pd

from pipeline.rca.evidence import (
    NormalizedTelemetry,
    ServiceEvidence,
    extract_anomaly_evidence,
    normalize_telemetry,
)
from pipeline.rca.topology import build_dependency_graph, compute_dependency_scores


DEFAULT_EVIDENCE_WEIGHTS: dict[str, float] = {
    "metric_deviation": 0.35,
    "temporal_precedence": 0.30,
    "log_error": 0.15,
    "dependency_relevance": 0.20,
}

DIAGNOSIS_NOTE = (
    "Ranked hypothesis based on available evidence; not proof of causation."
)


def _coerce_anomalies_list(anomalies: Any) -> list[dict[str, Any]]:
    """Normalize anomaly inputs from DetectionResult dict, list, or DataFrame."""
    if anomalies is None:
        return []

    if isinstance(anomalies, dict):
        if "anomalies" in anomalies and isinstance(anomalies["anomalies"], list):
            return list(anomalies["anomalies"])
        raise ValueError("Anomalies dict must contain an 'anomalies' list.")

    if isinstance(anomalies, pd.DataFrame):
        return anomalies.to_dict(orient="records")

    if isinstance(anomalies, list):
        return list(anomalies)

    raise TypeError(
        "anomalies must be a list of anomaly dicts, "
        "DetectionResult dict, or DataFrame."
    )


def _parse_anomaly_bounds(
    record: dict[str, Any],
    idx: int,
) -> tuple[str, str, pd.Timestamp, pd.Timestamp]:
    """Extract anomaly ID, service, and UTC time bounds."""
    anomaly_id = str(record.get("anomaly_id") or f"anom-{idx + 1:04d}")
    service_id_raw = record.get("service_id")

    if service_id_raw is None or str(service_id_raw).strip() == "":
        raise ValueError(f"Anomaly '{anomaly_id}' is missing 'service_id'.")

    service_id = str(service_id_raw)

    start_raw = (
        record.get("start_time")
        or record.get("window_start")
        or record.get("timestamp")
    )

    if start_raw is None:
        raise ValueError(
            f"Anomaly '{anomaly_id}' is missing 'start_time'/'window_start'."
        )

    start_ts = pd.to_datetime(start_raw, utc=True, errors="coerce")

    if pd.isna(start_ts):
        raise ValueError(
            f"Anomaly '{anomaly_id}' has invalid start timestamp: {start_raw!r}"
        )

    end_raw = (
        record.get("end_time")
        or record.get("window_end")
        or start_raw
    )

    end_ts = pd.to_datetime(end_raw, utc=True, errors="coerce")

    if pd.isna(end_ts):
        end_ts = start_ts

    return (
        anomaly_id,
        service_id,
        pd.Timestamp(start_ts),
        pd.Timestamp(end_ts),
    )


def _find_case_id_for_anomaly(
    norm_tel: NormalizedTelemetry,
    anomaly_start: pd.Timestamp,
    anomaly_end: pd.Timestamp,
) -> tuple[str | None, str]:
    """
    Match an anomaly interval to exactly one case using telemetry time ranges.

    Returns:
        (case_id, status)

        status is one of:
        - matched
        - legacy_no_case_column
        - unmatched
        - ambiguous
    """
    df = norm_tel.df

    # Preserve compatibility with older/synthetic telemetry without case IDs.
    if df.empty or "case_id" not in df.columns:
        return None, "legacy_no_case_column"

    start_col = norm_tel.start_col
    end_col = norm_tel.end_col

    if start_col not in df.columns or end_col not in df.columns:
        return None, "unmatched"

    working = df[["case_id", start_col, end_col]].copy()
    working = working.dropna(subset=["case_id", start_col, end_col])

    if working.empty:
        return None, "unmatched"

    working[start_col] = pd.to_datetime(
        working[start_col], utc=True, errors="coerce"
    )
    working[end_col] = pd.to_datetime(
        working[end_col], utc=True, errors="coerce"
    )

    working = working.dropna(subset=[start_col, end_col])

    if working.empty:
        return None, "unmatched"

    case_ranges = (
        working.groupby("case_id")
        .agg(
            case_start=(start_col, "min"),
            case_end=(end_col, "max"),
        )
        .reset_index()
    )

    # An anomaly belongs to a case when the two time intervals overlap.
    matches = case_ranges[
        (case_ranges["case_start"] <= anomaly_end)
        & (case_ranges["case_end"] >= anomaly_start)
    ]

    if len(matches) == 1:
        return str(matches.iloc[0]["case_id"]), "matched"

    if len(matches) == 0:
        return None, "unmatched"

    return None, "ambiguous"


def _collect_candidate_services(
    anomalous_service: str,
    norm_tel: NormalizedTelemetry,
    graph: Any,
) -> list[str]:
    """Gather candidate services from the selected case and topology."""
    services: set[str] = {anomalous_service}

    if not norm_tel.df.empty and norm_tel.service_col in norm_tel.df.columns:
        services.update(
            norm_tel.df[norm_tel.service_col]
            .dropna()
            .astype(str)
            .tolist()
        )

    if graph is not None:
        services.update(str(node) for node in graph.nodes)

    return sorted(services)


def _score_candidate(
    svc_evidence: ServiceEvidence,
    dep_score: float | None,
    dep_evidence: list[str],
    weights: dict[str, float],
    global_uncertainty: list[str],
) -> tuple[float, dict[str, float], list[str], list[str]]:
    """Combine evidence using fixed weights.

    Missing evidence contributes zero instead of increasing the
    relative influence of the remaining evidence dimensions.
    """
    available: dict[str, float] = {}

    if svc_evidence.metric_deviation is not None:
        available["metric_deviation"] = svc_evidence.metric_deviation

    if svc_evidence.temporal_precedence is not None:
        available["temporal_precedence"] = svc_evidence.temporal_precedence

    if svc_evidence.log_error is not None:
        available["log_error"] = svc_evidence.log_error

    if dep_score is not None:
        available["dependency_relevance"] = dep_score

    # Use all configured weights as the denominator.
    # Missing dimensions contribute zero.
    total_weight = sum(
        max(0.0, float(value))
        for value in weights.values()
    )

    if total_weight > 0.0:
        final_score = sum(
            max(0.0, float(weights.get(key, 0.0))) * float(value)
            for key, value in available.items()
        ) / total_weight
    else:
        final_score = 0.0

    score_breakdown = {
        key: round(float(value), 4)
        for key, value in available.items()
    }

    evidence_list = list(svc_evidence.evidence) + list(dep_evidence)

    if not evidence_list:
        evidence_list.append(
            "No strong metric, log, or dependency anomaly signal "
            "observed for this candidate."
        )

    uncertainty_list = list(
        dict.fromkeys(
            [*global_uncertainty, *svc_evidence.uncertainty]
        )
    )

    missing_dimensions = [
        dimension
        for dimension in (
            "metric_deviation",
            "temporal_precedence",
            "log_error",
            "dependency_relevance",
        )
        if dimension not in available
    ]

    for dimension in missing_dimensions:
        uncertainty_list.append(
            f"Evidence dimension '{dimension}' was unavailable "
            "and contributed zero to the score."
        )

    if total_weight == 0.0:
        uncertainty_list.append(
            "All configured evidence weights are zero; "
            "no usable score could be calculated."
        )

    uncertainty_list = list(dict.fromkeys(uncertainty_list))

    return (
        round(float(final_score), 4),
        score_breakdown,
        evidence_list,
        uncertainty_list,
    )


def _evaluate_rca_rankings(
    hypotheses: list[dict[str, Any]],
    anomaly_records: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    """Compute Top-1 and Top-3 accuracy when ground-truth labels exist."""
    gt_map = config.get("ground_truth_causes")
    labeled_cases: list[tuple[str, str]] = []

    for rec, hyp in zip(anomaly_records, hypotheses):
        anomaly_id = hyp["anomaly_id"]
        gt_service: str | None = None

        if isinstance(gt_map, dict) and anomaly_id in gt_map:
            gt_service = str(gt_map[anomaly_id])

        elif isinstance(gt_map, str) and gt_map.strip():
            gt_service = gt_map.strip()

        elif (
            rec.get("root_cause_service") is not None
            and not pd.isna(rec.get("root_cause_service"))
        ):
            gt_service = str(rec["root_cause_service"]).strip()

        if gt_service:
            labeled_cases.append((anomaly_id, gt_service))

    if not labeled_cases:
        return None

    hyp_lookup = {
        hypothesis["anomaly_id"]: hypothesis
        for hypothesis in hypotheses
    }

    top1_hits = 0
    top3_hits = 0

    for anomaly_id, gt_service in labeled_cases:
        ranked = [
            candidate["service_id"]
            for candidate in hyp_lookup[anomaly_id]["ranked_candidates"]
        ]

        if ranked[:1] == [gt_service]:
            top1_hits += 1

        if gt_service in ranked[:3]:
            top3_hits += 1

    support = len(labeled_cases)

    return {
        "support": support,
        "top_1_accuracy": round(top1_hits / support, 4),
        "top_3_accuracy": round(top3_hits / support, 4),
    }


def rank_root_causes(
    anomalies: Any,
    telemetry: Any,
    topology: Any = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Rank probable root-cause services for detected anomaly intervals.

    Args:
        anomalies: List of anomaly dictionaries or DetectionResult dictionary.
        telemetry: Aligned feature DataFrame, window_scores list, or telemetry bundle.
        topology: Optional directed service topology.
        config: Optional configuration containing:
            - lookback_seconds (default 180.0)
            - top_k (default 5)
            - weights (evidence weights)
            - edge_direction (default caller_to_callee)
            - z_cap (default 5.0)
            - deviation_threshold (default 2.0)
            - ground_truth_causes (optional evaluation labels)

    Returns:
        Dictionary containing hypotheses, summary, evaluation, and warnings.
    """
    cfg: dict[str, Any] = dict(config) if config is not None else {}

    lookback_seconds = float(cfg.get("lookback_seconds", 180.0))
    top_k = int(cfg.get("top_k", 5))
    edge_direction = str(cfg.get("edge_direction", "caller_to_callee"))
    z_cap = float(cfg.get("z_cap", 5.0))
    deviation_threshold = float(cfg.get("deviation_threshold", 2.0))

    if top_k < 1:
        raise ValueError("top_k must be >= 1.")

    if lookback_seconds < 0:
        raise ValueError("lookback_seconds must be non-negative.")

    weights = dict(DEFAULT_EVIDENCE_WEIGHTS)

    if isinstance(cfg.get("weights"), dict):
        for key, value in cfg["weights"].items():
            if key in weights:
                weights[key] = max(0.0, float(value))

    anomaly_records = _coerce_anomalies_list(anomalies)
    norm_tel = normalize_telemetry(telemetry, cfg)

    graph, topo_notes = build_dependency_graph(topology)
    topology_available = graph is not None

    warnings = list(norm_tel.quality_notes) + list(topo_notes)

    global_uncertainty: list[str] = list(topo_notes)

    if not norm_tel.log_columns:
        global_uncertainty.append("Log/error-message telemetry unavailable.")

    if not norm_tel.metric_columns:
        global_uncertainty.append("Performance metric telemetry unavailable.")

    hypotheses: list[dict[str, Any]] = []
    all_services_evaluated: set[str] = set()

    for idx, rec in enumerate(anomaly_records):
        (
            anomaly_id,
            anomalous_service,
            start_ts,
            end_ts,
        ) = _parse_anomaly_bounds(rec, idx)

        case_id, case_status = _find_case_id_for_anomaly(
            norm_tel,
            start_ts,
            end_ts,
        )

        anomaly_uncertainty = list(global_uncertainty)

        if case_status == "matched":
            # Keep only telemetry belonging to this anomaly's case.
            case_df = norm_tel.df[
                norm_tel.df["case_id"].astype(str) == case_id
            ].copy()

            case_norm_tel = replace(norm_tel, df=case_df)

        elif case_status == "legacy_no_case_column":
            # Backward compatibility for older telemetry/test fixtures.
            case_norm_tel = norm_tel

        else:
            # Do not fall back to all cases when matching fails.
            case_norm_tel = replace(
                norm_tel,
                df=norm_tel.df.iloc[0:0].copy(),
            )

            if case_status == "ambiguous":
                anomaly_uncertainty.append(
                    "Anomaly time overlaps multiple dataset cases; "
                    "case-specific telemetry was not used."
                )
            else:
                anomaly_uncertainty.append(
                    "No matching dataset case was found for this anomaly; "
                    "case-specific telemetry was not used."
                )

        candidates = _collect_candidate_services(
            anomalous_service,
            case_norm_tel,
            graph,
        )

        all_services_evaluated.update(candidates)

        ev_map = extract_anomaly_evidence(
            norm_tel=case_norm_tel,
            anomaly_start=start_ts,
            anomaly_end=end_ts,
            candidate_services=candidates,
            lookback_seconds=lookback_seconds,
            z_cap=z_cap,
            deviation_threshold=deviation_threshold,
            case_id=case_id if case_status == "matched" else None,
        )

        dep_map = compute_dependency_scores(
            graph=graph,
            anomalous_service=anomalous_service,
            candidate_services=candidates,
            edge_direction=edge_direction,
        )

        scored_candidates: list[dict[str, Any]] = []

        for service in candidates:
            dep_score: float | None = None
            dep_evidence: list[str] = []

            if topology_available:
                dep_score, dep_evidence = dep_map.get(
                    service,
                    (0.0, []),
                )

            (
                final_score,
                breakdown,
                evidence_list,
                uncertainty_list,
            ) = _score_candidate(
                svc_evidence=ev_map[service],
                dep_score=dep_score,
                dep_evidence=dep_evidence,
                weights=weights,
                global_uncertainty=anomaly_uncertainty,
            )

            scored_candidates.append(
                {
                    "service_id": service,
                    "score": final_score,
                    "evidence": evidence_list,
                    "uncertainty": uncertainty_list,
                    "score_breakdown": breakdown,
                    "_is_anomalous_svc": service == anomalous_service,
                }
            )

        scored_candidates.sort(
            key=lambda candidate: (
                -candidate["score"],
                not candidate["_is_anomalous_svc"],
                candidate["service_id"],
            )
        )

        ranked_candidates: list[dict[str, Any]] = []

        for rank_idx, candidate in enumerate(
            scored_candidates[:top_k],
            start=1,
        ):
            ranked_candidates.append(
                {
                    "service_id": candidate["service_id"],
                    "rank": rank_idx,
                    "score": candidate["score"],
                    "evidence": candidate["evidence"],
                    "uncertainty": candidate["uncertainty"],
                    "score_breakdown": candidate["score_breakdown"],
                }
            )

        hypotheses.append(
            {
                "anomaly_id": anomaly_id,
                "ranked_candidates": ranked_candidates,
                "diagnosis_note": DIAGNOSIS_NOTE,
                "topology_available": topology_available,
            }
        )

    evaluation = _evaluate_rca_rankings(
        hypotheses,
        anomaly_records,
        cfg,
    )

    top_overview = [
        {
            "anomaly_id": hypothesis["anomaly_id"],
            "top_service": (
                hypothesis["ranked_candidates"][0]["service_id"]
                if hypothesis["ranked_candidates"]
                else None
            ),
            "top_score": (
                hypothesis["ranked_candidates"][0]["score"]
                if hypothesis["ranked_candidates"]
                else None
            ),
        }
        for hypothesis in hypotheses
    ]

    summary = {
        "anomaly_count": len(anomaly_records),
        "hypotheses_generated": len(hypotheses),
        "topology_available": topology_available,
        "services_evaluated": sorted(all_services_evaluated),
        "weights_configured": weights,
        "top_candidates_overview": top_overview,
    }

    return {
        "hypotheses": hypotheses,
        "summary": summary,
        "evaluation": evaluation,
        "warnings": warnings,
    }
