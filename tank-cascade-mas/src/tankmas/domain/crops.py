"""Crop water requirement and yield response (docs/02 §2.4, FAO-56 / FAO-33 style)."""
from __future__ import annotations

import numpy as np

from .calendar import Calendar
from .ontology import ClimateSpec, Crop, CropPlan

LP_DAYS = 14


def kc_on_day(crop: Crop, day: int) -> float:
    """Piecewise-constant Kc by stage; `day` counted from crop start (0-based)."""
    d = 0
    for n, kc in crop.kc_stages:
        d += n
        if day < d:
            return kc
    return crop.kc_stages[-1][1]


def effective_rain_mm(rain_mm: float) -> float:
    return 0.8 * rain_mm if rain_mm > 5.0 else 0.0


def nir_mm(crop: Crop, day: int, et0: float, rain_mm: float, peff_override: float | None = None) -> float:
    etc = kc_on_day(crop, day) * et0
    lp = crop.land_prep_mm / LP_DAYS if (crop.is_paddy and day < LP_DAYS) else 0.0
    peff = effective_rain_mm(rain_mm) if peff_override is None else peff_override
    return max(0.0, etc + crop.percolation_mm_day + lp - peff)


def gir_m3(nir: float, area_ha: float, eff: float) -> float:
    return nir * area_ha * 10.0 / eff


def yield_ratio(rel_et: float, ky: float) -> float:
    return float(min(1.0, max(0.0, 1.0 - ky * (1.0 - min(1.0, max(0.0, rel_et))))))


def expected_peff_by_month(climate: ClimateSpec, rain_scale: float = 1.0, n: int = 4000) -> dict[int, float]:
    """E[Peff] per day for each month under the rainfall model (deterministic Monte Carlo)."""
    rng = np.random.default_rng(12345)
    out: dict[int, float] = {}
    k = climate.gamma_shape
    for m, mc in climate.months.items():
        pi = mc.wet_prob
        mean_wd = mc.rain_mm * rain_scale / (30.0 * pi) if pi > 0 else 0.0
        amt = rng.gamma(k, mean_wd / k, size=n) if mean_wd > 0 else np.zeros(n)
        out[m] = float(pi * np.mean(np.where(amt > 5.0, 0.8 * amt, 0.0)))
    return out


def plan_daily_gross_m3(
    plan: CropPlan,
    crops: dict[str, Crop],
    climate: ClimateSpec,
    cal: Calendar,
    eff: float,
    peff_month: dict[int, float],
    n_ticks: int | None = None,
) -> np.ndarray:
    """Expected gross irrigation demand per tick (m³) of a plan under expected effective rain."""
    n = n_ticks or cal.end_tick + 1
    out = np.zeros(n)
    for item in plan.items:
        crop = crops[item.crop_id]
        t0 = cal.season_start_tick + item.start_day
        for d in range(crop.duration_days):
            t = t0 + d
            if t >= n:
                break
            m = cal.month_of(t)
            nir = nir_mm(crop, d, climate.months[m].et0, 0.0, peff_override=peff_month[m])
            out[t] += gir_m3(nir, item.area_ha, eff)
    return out


def plan_demand_m3(plan, crops, climate, cal, eff, peff_month) -> float:
    return float(plan_daily_gross_m3(plan, crops, climate, cal, eff, peff_month).sum())


def item_income_rs(crop: Crop, area_ha: float, rel_yield: float) -> float:
    return rel_yield * crop.potential_yield_t_ha * area_ha * crop.price_rs_kg * 1000.0
