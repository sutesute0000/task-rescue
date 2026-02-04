from __future__ import annotations

import json
import math
from typing import List, Tuple, Dict, Any

import numpy as np


def cosine(a: List[float], b: List[float]) -> float:
    va = np.array(a, dtype=float)
    vb = np.array(b, dtype=float)
    na = np.linalg.norm(va)
    nb = np.linalg.norm(vb)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(va, vb) / (na * nb))


def build_parent_text(messages: List[dict]) -> str:
    lines = []
    for m in messages:
        lines.append(f"{m['user_id']}: {m['text']}")
    return "\n".join(lines)


def build_child_text(m: dict) -> str:
    return f"{m['user_id']}: {m['text']}"


def topk_search(query_vec: List[float], vectors: Dict[str, List[float]], k: int) -> List[Tuple[str, float]]:
    scored = []
    for cid, v in vectors.items():
        scored.append((cid, cosine(query_vec, v)))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:k]
