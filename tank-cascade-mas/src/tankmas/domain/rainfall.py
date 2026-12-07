"""Markov-gamma daily rainfall generator (docs/02 §2.5)."""
from __future__ import annotations

from datetime import timedelta

import numpy as np

from .ontology import ClimateSpec

DAYS_IN_MONTH = {1: 31, 2: 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}


def transition_probs(pi: float) -> tuple[float, float]:
    """Return (p_wd, p_ww) with stationary wet probability pi."""
    if pi <= 0:
        return 0.0, 0.0
    if pi >= 1:
        return 1.0, 1.0
    p_ww = max(0.6, pi + 0.1)
    p_wd = pi * (1 - p_ww) / (1 - pi)
    return min(1.0, p_wd), min(1.0, p_ww)


def generate_rain(
    climate: ClimateSpec, start_date, n_days: int, rng: np.random.Generator, rain_scale: float = 1.0
) -> np.ndarray:
    u = rng.random(n_days)
    g = rng.gamma(climate.gamma_shape, 1.0, size=n_days)
    rain = np.zeros(n_days)
    wet = False
    first = climate.months[start_date.month]
    wet = u[0] < first.wet_prob
    for i in range(n_days):
        m = (start_date + timedelta(days=i)).month
        mc = climate.months[m]
        p_wd, p_ww = transition_probs(mc.wet_prob)
        if i > 0:
            wet = (u[i] < p_ww) if wet else (u[i] < p_wd)
        if wet and mc.wet_prob > 0:
            mean_wd = mc.rain_mm / (DAYS_IN_MONTH[m] * mc.wet_prob)
            rain[i] = g[i] * mean_wd / climate.gamma_shape * rain_scale
    return rain


def load_rain_csv(path: str, start_date, n_days: int) -> np.ndarray:
    import pandas as pd

    df = pd.read_csv(path, parse_dates=["date"]).set_index("date")["rain_mm"]
    idx = [start_date + timedelta(days=i) for i in range(n_days)]
    return np.array([float(df.get(np.datetime64(d), 0.0)) for d in idx])


def add_extreme_events(rain: np.ndarray, events: list[dict], season_start_tick: int) -> np.ndarray:
    out = rain.copy()
    for ev in events:
        t0 = season_start_tick + int(ev["start_day"])
        n = int(ev["days"])
        out[t0 : t0 + n] += float(ev["total_mm"]) / n
    return out
