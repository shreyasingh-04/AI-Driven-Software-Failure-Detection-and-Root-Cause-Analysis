"""Evidence-based Root Cause Analysis (RCA) ranker (Member 4)."""

from __future__ import annotations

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

DIAGNOSIS_NOTE = "Ranked hypothesis based on available evidence; not proof of causation."


def _coerce_anomalies_list(anomalies: Any) -> list[dict[str, Any]]:
    """Normalize anomaly inputs from DetectionResult dict, list of dicts, or DataFrame."""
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
    raise TypeError("anomalies must be a list of anomaly dicts, DetectionResult dict, or DataFrame.")


def _parse_anomaly_bounds(
    record: dict[str, Any],
    idx: int,
) -> tuple[str, str, pd.Timestamp, pd.Timestamp]:
    """Extract (anomaly_id, service_id, start_ts, end_ts) from an anomaly record."""
    anomaly_id = str(record.get("anomaly_id") or f"anom-{idx + 1:04d}")
    service_id_raw = record.get("service_id")
    if service_id_raw is None or str(service_id_raw).strip() == "":
        raise ValueError(f"Anomaly '{anomaly_id}' is missing 'service_id'.")
    service_id = str(service_id_raw)

    start_raw = record.get("start_time") or record.get("window_start") or record.get("timestamp")
    if start_raw is None:
        raise ValueError(f"Anomaly '{anomaly_id}' is missing 'start_time'/'window_start'.")
    start_ts = pd.to_datetime(start_raw, utc=True, errors="coerce")
    if pd.isna(start_ts):
        raise ValueError(f"Anomaly '{anomaly_id}' has invalid start timestamp: {start_raw!r}")

    end_raw = record.get("end_time") or record.get("window_end") or start_raw
    end_ts = pd.to_datetime(end_raw, utc=True, errors="coerce")
    if pd.isna(end_ts):
        end_ts = start_ts

    return anomaly_id, service_id, pd.Timestamp(start_ts), pd.Timestamp(end_ts)


def _collect_candidate_services(
    anomalous_service: str,
    norm_tel: NormalizedTelemetry,
    graph: Any,
) -> list[str]:
    """Gather unique candidate service IDs from telemetry, topology, and anomaly record."""
    services: set[str] = {anomalous_service}
    if not norm_tel.df.empty and norm_tel.service_col in norm_tel.df.columns:
        services.update(norm_tel.df[norm_tel.service_col].dropna().astype(str).tolist())
    if graph is not None:
        services.update(str(n) for n in graph.nodes)
    return sorted(services)


def _score_candidate(
    svc_evidence: ServiceEvidence,
    dep_score: float | None,
    dep_evidence: list[str],
    weights: dict[str, float],
    global_uncertainty: list[str],
) -> tuple[float, dict[str, float], list[str], list[str]]:
    """Combine available normalized evidence dimensions into a [0, 1] hypothesis score."""
    available: dict[str, float] = {}
    if svc_evidence.metric_deviation is not None:
        available["metric_deviation"] = svc_evidence.metric_deviation
    if svc_evidence.temporal_precedence is not None:
        available["temporal_precedence"] = svc_evidence.temporal_precedence
    if svc_evidence.log_error is not None:
        available["log_error"] = svc_evidence.log_error
    if dep_score is not None:
        available["dependency_relevance"] = dep_score

    active_weight_sum = sum(weights.get(k, 0.0) for k in available)
    if active_weight_sum > 0.0:
        final_score = sum(
            weights.get(k, 0.0) * val for k, val in available.items()
        ) / active_weight_sum
    else:
        final_score = 0.0

    score_breakdown = {k: round(float(v), 4) for k, v in available.items()}
    evidence_list = list(svc_evidence.evidence) + list(dep_evidence)
    if not evidence_list:
        evidence_list.append("No strong metric, log, or dependency anomaly signal observed for this candidate.")

    uncertainty_list = list(dict.fromkeys([*global_uncertainty, *svc_evidence.uncertainty]))
    if active_weight_sum == 0.0:
        uncertainty_list.append("No usable evidence dimensions available to score this candidate.")

    return round(float(final_score), 4), score_breakdown, evidence_list, uncertainty_list


def _evaluate_rca_rankings(
    hypotheses: list[dict[str, Any]],
    anomaly_records: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    """Compute Top-1 and Top-3 localization accuracy only when ground-truth labels exist."""
    gt_map = config.get("ground_truth_causes")
    labeled_cases: list[tuple[str, str]] = []

    for rec, hyp in zip(anomaly_records, hypotheses):
        anom_id = hyp["anomaly_id"]
        gt_service: str | None = None
        if isinstance(gt_map, dict) and anom_id in gt_map:
            gt_service = str(gt_map[anom_id])
        elif isinstance(gt_map, str) and gt_map.strip():
            gt_service = gt_map.strip()
        elif rec.get("root_cause_service") is not None and not pd.isna(rec.get("root_cause_service")):
            gt_service = str(rec["root_cause_service"]).strip()

        if gt_service:
            labeled_cases.append((anom_id, gt_service))

    if not labeled_cases:
        return None

    hyp_lookup = {h["anomaly_id"]: h for h in hypotheses}
    top1_hits = 0
    top3_hits = 0
    for anom_id, gt_svc in labeled_cases:
        ranked = [c["service_id"] for c in hyp_lookup[anom_id]["ranked_candidates"]]
        if ranked[:1] == [gt_svc]:
            top1_hits += 1
        if gt_svc in ranked[:3]:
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
        anomalies: List of anomaly dictionaries (or Member 3 ``DetectionResult`` dict).
        telemetry: Aligned feature DataFrame, ``window_scores`` list, or telemetry bundle dict.
        topology: Optional directed service topology (``nx.DiGraph``, edge list, DataFrame,
            or adjacency dict). When omitted or empty, dependency evidence is omitted and
            reported in candidate ``uncertainty`` without fabricating edges.
        config: Optional dictionary with:
            - ``lookback_seconds`` (float, default 180.0)
            - ``top_k`` (int, default 5)
            - ``weights`` (dict of evidence weights)
            - ``edge_direction`` (``"caller_to_callee"`` or ``"impact"``, default ``"caller_to_callee"``)
            - ``z_cap`` (float, default 5.0)
            - ``deviation_threshold`` (float, default 2.0)
            - ``ground_truth_causes`` (optional str or dict for Top-1/Top-3 evaluation)

    Returns:
        Dictionary matching ``RcaResult`` (``hypotheses``, ``summary``, ``evaluation``, ``warnings``).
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
        for k, v in cfg["weights"].items():
            if k in weights:
                weights[k] = max(0.0, float(v))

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
        anom_id, anom_svc, start_ts, end_ts = _parse_anomaly_bounds(rec, idx)
        candidates = _collect_candidate_services(anom_svc, norm_tel, graph)
        all_services_evaluated.update(candidates)

        ev_map = extract_anomaly_evidence(
            norm_tel=norm_tel,
            anomaly_start=start_ts,
            anomaly_end=end_ts,
            candidate_services=candidates,
            lookback_seconds=lookback_seconds,
            z_cap=z_cap,
            deviation_threshold=deviation_threshold,
        )
        dep_map = compute_dependency_scores(
            graph=graph,
            anomalous_service=anom_svc,
            candidate_services=candidates,
            edge_direction=edge_direction,
        )

        scored_candidates: list[dict[str, Any]] = []
        for svc in candidates:
            dep_score: float | None = None
            dep_ev: list[str] = []
            if topology_available:
                dep_score, dep_ev = dep_map.get(svc, (0.0, []))

            final_score, breakdown, ev_list, unc_list = _score_candidate(
                svc_evidence=ev_map[svc],
                dep_score=dep_score,
                dep_evidence=dep_ev,
                weights=weights,
                global_uncertainty=global_uncertainty,
            )
            scored_candidates.append(
                {
                    "service_id": svc,
                    "score": final_score,
                    "evidence": ev_list,
                    "uncertainty": unc_list,
                    "score_breakdown": breakdown,
                    "_is_anomalous_svc": svc == anom_svc,
                }
            )

        scored_candidates.sort(
            key=lambda c: (-c["score"], not c["_is_anomalous_svc"], c["service_id"])
        )

        ranked_candidates: list[dict[str, Any]] = []
        for rank_idx, cand in enumerate(scored_candidates[:top_k], start=1):
            ranked_candidates.append(
                {
                    "service_id": cand["service_id"],
                    "rank": rank_idx,
                    "score": cand["score"],
                    "evidence": cand["evidence"],
                    "uncertainty": cand["uncertainty"],
                    "score_breakdown": cand["score_breakdown"],
                }
            )

        hypotheses.append(
            {
                "anomaly_id": anom_id,
                "ranked_candidates": ranked_candidates,
                "diagnosis_note": DIAGNOSIS_NOTE,
                "topology_available": topology_available,
            }
        )

    evaluation = _evaluate_rca_rankings(hypotheses, anomaly_records, cfg)
    top_overview = [
        {
            "anomaly_id": h["anomaly_id"],
            "top_service": h["ranked_candidates"][0]["service_id"] if h["ranked_candidates"] else None,
            "top_score": h["ranked_candidates"][0]["score"] if h["ranked_candidates"] else None,
        }
        for h in hypotheses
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
