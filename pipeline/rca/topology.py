"""Optional service dependency graph construction and scoring for RCA (Member 4)."""

from __future__ import annotations

from typing import Any

import networkx as nx
import pandas as pd


_EDGE_SOURCE_KEYS: tuple[str, ...] = ("source", "parent_service", "caller", "from_service", "src")
_EDGE_TARGET_KEYS: tuple[str, ...] = ("target", "child_service", "callee", "to_service", "dst")


def _extract_edge_endpoints(edge: dict[str, Any]) -> tuple[str, str] | None:
    """Extract (source, target) service names from a dictionary edge record."""
    src = next((edge.get(k) for k in _EDGE_SOURCE_KEYS if edge.get(k) is not None), None)
    dst = next((edge.get(k) for k in _EDGE_TARGET_KEYS if edge.get(k) is not None), None)
    if src is None or dst is None:
        return None
    src_str, dst_str = str(src).strip(), str(dst).strip()
    if not src_str or not dst_str or src_str == dst_str:
        return None
    return src_str, dst_str


def build_dependency_graph(topology: Any) -> tuple[nx.DiGraph | None, list[str]]:
    """Build a directed service dependency graph from real topology/trace data.

    Edges represent ``caller -> callee`` (or ``upstream -> downstream``)
    relationships when supplied. If ``topology`` is ``None`` or empty, returns
    ``(None, notes)`` without fabricating any relationships.
    """
    if topology is None:
        return None, ["Dependency/topology data unavailable; graph evidence omitted."]

    graph = nx.DiGraph()

    if isinstance(topology, nx.DiGraph):
        graph = topology.copy()
    elif isinstance(topology, nx.Graph):
        graph = nx.DiGraph(topology)
    elif isinstance(topology, pd.DataFrame):
        if not topology.empty:
            cols = set(topology.columns)
            src_col = next((c for c in _EDGE_SOURCE_KEYS if c in cols), None)
            dst_col = next((c for c in _EDGE_TARGET_KEYS if c in cols), None)
            if src_col is None or dst_col is None:
                return None, [
                    "Topology DataFrame lacked recognized source/target columns; graph evidence omitted."
                ]
            for _, row in topology.iterrows():
                src, dst = row[src_col], row[dst_col]
                if pd.isna(src) or pd.isna(dst):
                    continue
                s_str, d_str = str(src).strip(), str(dst).strip()
                if s_str and d_str and s_str != d_str:
                    graph.add_edge(s_str, d_str)
    elif isinstance(topology, dict):
        if "edges" in topology and isinstance(topology["edges"], list):
            for item in topology["edges"]:
                if isinstance(item, (tuple, list)) and len(item) >= 2:
                    s_str, d_str = str(item[0]).strip(), str(item[1]).strip()
                    if s_str and d_str and s_str != d_str:
                        graph.add_edge(s_str, d_str)
                elif isinstance(item, dict):
                    pair = _extract_edge_endpoints(item)
                    if pair is not None:
                        graph.add_edge(*pair)
        else:
            for src, targets in topology.items():
                s_str = str(src).strip()
                if not s_str:
                    continue
                graph.add_node(s_str)
                if isinstance(targets, (list, tuple, set)):
                    for dst in targets:
                        d_str = str(dst).strip()
                        if d_str and d_str != s_str:
                            graph.add_edge(s_str, d_str)
    elif isinstance(topology, (list, tuple)):
        for item in topology:
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                s_str, d_str = str(item[0]).strip(), str(item[1]).strip()
                if s_str and d_str and s_str != d_str:
                    graph.add_edge(s_str, d_str)
            elif isinstance(item, dict):
                pair = _extract_edge_endpoints(item)
                if pair is not None:
                    graph.add_edge(*pair)
    else:
        return None, [
            f"Unsupported topology type '{type(topology).__name__}'; graph evidence omitted."
        ]

    if graph.number_of_edges() == 0:
        return None, [
            "Topology input contained no dependency edges; graph evidence omitted."
        ]

    return graph, []


def compute_dependency_scores(
    graph: nx.DiGraph | None,
    anomalous_service: str,
    candidate_services: list[str],
    edge_direction: str = "caller_to_callee",
) -> dict[str, tuple[float, list[str]]]:
    """Score candidate services by directed graph proximity to ``anomalous_service``.

    Args:
        graph: Directed service graph or ``None``.
        anomalous_service: Service exhibiting the detected anomaly.
        candidate_services: Candidate services to score.
        edge_direction:
            - ``"caller_to_callee"`` (default, standard trace span direction):
              edge ``A -> B`` means ``A`` calls/depends on ``B``, so failures in
              callee ``B`` propagate back to caller ``A``.
            - ``"impact"``: edge ``A -> B`` means ``A`` impacts/feeds ``B``.
    """
    if edge_direction not in {"caller_to_callee", "impact"}:
        raise ValueError("edge_direction must be 'caller_to_callee' or 'impact'.")

    if graph is None or anomalous_service not in graph:
        return {svc: (0.0, []) for svc in candidate_services}

    results: dict[str, tuple[float, list[str]]] = {}
    for svc in candidate_services:
        if svc not in graph:
            results[svc] = (0.0, [])
            continue
        if svc == anomalous_service:
            results[svc] = (
                0.5,
                [f"Service '{svc}' is directly exhibiting the detected anomaly."],
            )
            continue

        # Primary dependency direction: service whose failure can explain anomalous_service
        if edge_direction == "caller_to_callee":
            primary_dist = (
                int(nx.shortest_path_length(graph, anomalous_service, svc))
                if nx.has_path(graph, anomalous_service, svc)
                else None
            )
            secondary_dist = (
                int(nx.shortest_path_length(graph, svc, anomalous_service))
                if nx.has_path(graph, svc, anomalous_service)
                else None
            )
            primary_msg = (
                lambda d: f"'{anomalous_service}' depends on '{svc}' ({d} {'hop' if d == 1 else 'hops'} in call graph)."
            )
            secondary_msg = (
                lambda d: f"'{svc}' calls '{anomalous_service}' ({d} {'hop' if d == 1 else 'hops'} upstream caller)."
            )
        else:
            primary_dist = (
                int(nx.shortest_path_length(graph, svc, anomalous_service))
                if nx.has_path(graph, svc, anomalous_service)
                else None
            )
            secondary_dist = (
                int(nx.shortest_path_length(graph, anomalous_service, svc))
                if nx.has_path(graph, anomalous_service, svc)
                else None
            )
            primary_msg = (
                lambda d: f"Directed impact path from '{svc}' to '{anomalous_service}' ({d} {'hop' if d == 1 else 'hops'})."
            )
            secondary_msg = (
                lambda d: f"Reverse relationship from '{anomalous_service}' to '{svc}' ({d} {'hop' if d == 1 else 'hops'})."
            )

        if primary_dist is not None and (
            secondary_dist is None or primary_dist <= secondary_dist
        ):
            score = max(0.55, 1.0 - 0.15 * (primary_dist - 1))
            results[svc] = (float(score), [primary_msg(primary_dist)])
        elif secondary_dist is not None:
            score = min(0.35, 0.35 / secondary_dist)
            results[svc] = (float(score), [secondary_msg(secondary_dist)])
        else:
            results[svc] = (0.0, [])

    return results
