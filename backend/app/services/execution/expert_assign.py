from __future__ import annotations

import math
from typing import Dict, Any, List, Optional


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def helper_score(expertise_score: float, slack_factor: float) -> float:
    # expertise_score typically small PR -> scale
    return sigmoid(expertise_score * 10.0) * max(0.0, min(1.0, slack_factor))


def slack_factor_from_wip(wip_count: int) -> float:
    """
    Map WIP -> 0..1 (more WIP => lower factor)
    Simple: 1/(1+wip)
    """
    return 1.0 / (1.0 + max(0, int(wip_count)))


def pick_best_expert(
    candidates: List[Dict[str, Any]],
    exclude_users: set[str],
) -> Optional[Dict[str, Any]]:
    filtered = [c for c in candidates if c.get("user_id") not in exclude_users]
    if not filtered:
        return None
    filtered.sort(key=lambda x: float(x.get("helper_score", 0.0)), reverse=True)
    return filtered[0]
