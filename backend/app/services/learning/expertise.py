from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Tuple

import networkx as nx

from app.utils.time import now_iso


def extract_edges(topic: str, messages: list[dict]) -> list[tuple[str, str]]:
    """
    Rule: "mention & question text = trust"
    If message has mentions -> create edge author -> mentioned_user for the topic
    """
    edges = []
    for m in messages:
        src = m["user_id"]
        for dst in (m.get("mentions") or []):
            if dst and dst != src:
                edges.append((src, dst))
    return edges


def pagerank_by_topic(edges_with_weights: Dict[Tuple[str, str], int]) -> Dict[str, float]:
    """
    Build directed graph and compute PageRank.
    edges_with_weights: {(src,dst): w}
    """
    G = nx.DiGraph()
    for (src, dst), w in edges_with_weights.items():
        G.add_edge(src, dst, weight=float(w))
    if G.number_of_nodes() == 0:
        return {}
    pr = nx.pagerank(G, alpha=0.85, weight="weight")
    return {k: float(v) for k, v in pr.items()}
