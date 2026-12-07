"""Weather forecasts and seasonal outlooks (docs/02 §2.5)."""
from __future__ import annotations

import numpy as np

from .calendar import Calendar
from .ontology import ClimateSpec
from .rainfall import generate_rain

OUTLOOK_SCALE = {"BELOW": 0.8, "NORMAL": 1.0, "ABOVE": 1.2}
OUTLOOKS = ("BELOW", "NORMAL", "ABOVE")


def make_forecast(
    true_rain: np.ndarray, tick: int, rng: np.random.Generator, horizon: int = 7, sigma0: float = 0.5,
    sigma_step: float = 0.1,
) -> list[float]:
    """7-day forecast: true future rain × unbiased LogNormal noise; σ grows with lead time."""
    out = []
    for lead in range(1, horizon + 1):
        t = tick + lead
        truth = float(true_rain[t]) if t < len(true_rain) else 0.0
        sigma = sigma0 + sigma_step * (lead - 1)
        out.append(truth * float(rng.lognormal(-0.5 * sigma**2, sigma)))
    return out


def seasonal_outlook(
    true_rain: np.ndarray, climate: ClimateSpec, cal: Calendar, skill: float, rng: np.random.Generator,
    override: str | None = None,
) -> str:
    if override:
        return override
    t0, t1 = cal.season_start_tick, cal.end_tick
    clim_rng = np.random.default_rng(777)
    totals = np.array(
        [generate_rain(climate, cal.start_date, t1, clim_rng)[t0:t1].sum() for _ in range(120)]
    )
    lo, hi = np.quantile(totals, [1 / 3, 2 / 3])
    obs = true_rain[t0:t1].sum()
    truth = "BELOW" if obs < lo else ("ABOVE" if obs > hi else "NORMAL")
    if rng.random() < skill:
        return truth
    return str(rng.choice([o for o in OUTLOOKS if o != truth]))


def planning_ensemble(
    climate: ClimateSpec, cal: Calendar, tick: int, outlook: str, k: int, rng: np.random.Generator
) -> np.ndarray:
    """K synthetic rain series [k, end_tick] from `tick`, conditioned on the outlook."""
    scale = OUTLOOK_SCALE[outlook]
    n = cal.end_tick + 1
    out = np.zeros((k, n))
    start = cal.date_of(tick)
    for i in range(k):
        out[i, tick:] = generate_rain(climate, start, n - tick, rng, rain_scale=scale)
    return out
