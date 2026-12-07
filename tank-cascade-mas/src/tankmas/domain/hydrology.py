"""Tank water balance (docs/02 §2.3). Pure functions; volumes m³, areas ha, depths mm."""
from __future__ import annotations

from dataclasses import dataclass

from .ontology import TankSpec


def water_area_ha(spec: TankSpec, storage_m3: float) -> float:
    frac = max(0.0, min(1.0, storage_m3 / spec.capacity_m3))
    return spec.full_area_ha * frac ** (2.0 / 3.0)


@dataclass
class TankInputs:
    rain_mm: float
    epan_mm: float            # pan evaporation (mm/day); open-water E = pan_coeff * epan
    pan_coeff: float
    inflow_up_m3: float       # arrivals from upstream (already lagged and reduced by link loss)
    release_irr_m3: float = 0.0
    release_xfer_m3: float = 0.0  # transfers + controlled (pre-)releases to the downstream link


def step_tank(storage_m3: float, inp: TankInputs, spec: TankSpec) -> tuple[float, dict[str, float]]:
    """Advance one tank by one day. Order: inflows → rain → evap → seepage → release → spill."""
    area = water_area_ha(spec, storage_m3)
    qc = spec.runoff_coeff * inp.rain_mm * spec.catchment_ha * 10.0
    rain_surface = inp.rain_mm * area * 10.0
    s = storage_m3 + qc + inp.inflow_up_m3 + rain_surface
    evap = min(s, inp.pan_coeff * inp.epan_mm * area * 10.0)
    s -= evap
    seep = min(s, spec.seepage_mm_day * area * 10.0)
    s -= seep
    want = max(0.0, inp.release_irr_m3) + max(0.0, inp.release_xfer_m3)
    avail = max(0.0, s - spec.dead_storage_m3)
    cap = min(want, spec.sluice_max_m3_day, avail)
    scale = cap / want if want > 0 else 0.0
    rel_irr = max(0.0, inp.release_irr_m3) * scale
    rel_xfer = max(0.0, inp.release_xfer_m3) * scale
    s -= rel_irr + rel_xfer
    spill = max(0.0, s - spec.capacity_m3)
    s -= spill
    terms = {
        "area_ha": area, "qc_m3": qc, "qu_m3": inp.inflow_up_m3, "rain_m3": rain_surface,
        "evap_m3": evap, "seep_m3": seep, "release_irr_m3": rel_irr, "release_xfer_m3": rel_xfer,
        "spill_m3": spill,
    }
    return s, terms


def allocate_pro_rata(available_m3: float, requests: dict[str, float]) -> dict[str, float]:
    """Share `available_m3` across requests pro-rata (never exceeding any request)."""
    total = sum(max(0.0, v) for v in requests.values())
    if total <= 0:
        return {k: 0.0 for k in requests}
    if total <= available_m3:
        return {k: max(0.0, v) for k, v in requests.items()}
    f = max(0.0, available_m3) / total
    return {k: max(0.0, v) * f for k, v in requests.items()}
