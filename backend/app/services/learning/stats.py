from __future__ import annotations

import math
from typing import List, Tuple

import numpy as np


def ewma_alpha_from_halflife(hours: float, step_hours: float) -> float:
    """
    alpha = exp(-ln2/H * step)
    Using xt = alpha*xt-1 + (1-alpha)*yt
    """
    if hours <= 0:
        return 0.0
    return math.exp(-math.log(2.0) / hours * step_hours)


def median_mad(values: List[float]) -> Tuple[float, float]:
    if not values:
        return 0.0, 0.0
    arr = np.array(values, dtype=float)
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    return med, mad


def robust_sigma_from_mad(mad: float) -> float:
    return 1.4826 * mad
