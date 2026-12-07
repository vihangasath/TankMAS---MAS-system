"""Shared ontology ("tank-cascade-v1") — the common vocabulary of all agents (docs/02 §2.1)."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ONTOLOGY = "tank-cascade-v1"


class TankSpec(BaseModel):
    id: str
    name: str
    capacity_m3: float
    dead_storage_m3: float
    full_area_ha: float
    catchment_ha: float
    runoff_coeff: float
    seepage_mm_day: float
    reserve_m3: float
    sluice_max_m3_day: float
    return_flow_frac: float = 0.25
    link_loss_frac: float = 0.10
    link_lag_days: int = Field(default=1, ge=1)
    downstream_id: str | None = None
    command_ha: float


class FoSpec(BaseModel):
    id: str
    name: str
    tank_id: str = ""
    n_farmers: int = 20
    risk_aversion: float = 0.5
    preferred_ofc: str = "green_gram"
    ofc_cap_frac: float = 1.0
    min_paddy_frac: float = 0.75  # subsistence preference (docs/DECISIONS.md D3)


class Crop(BaseModel):
    id: str
    name: str
    duration_days: int
    kc_stages: list[tuple[int, float]]
    land_prep_mm: float
    percolation_mm_day: float
    ky: float
    potential_yield_t_ha: float
    price_rs_kg: float
    cost_rs_ha: float

    @property
    def is_paddy(self) -> bool:
        return self.land_prep_mm > 0 or self.percolation_mm_day > 0

    @model_validator(mode="after")
    def _stages(self) -> Crop:
        if sum(d for d, _ in self.kc_stages) != self.duration_days:
            raise ValueError(f"{self.id}: kc stage days must sum to duration")
        return self


class MonthClimate(BaseModel):
    rain_mm: float
    wet_prob: float
    et0: float
    epan: float


class ClimateSpec(BaseModel):
    name: str = "climate"
    pan_coeff: float = 0.75
    gamma_shape: float = 0.8
    months: dict[int, MonthClimate]


class CascadeSpec(BaseModel):
    id: str
    name: str
    tanks: list[TankSpec]
    fos: list[FoSpec]
    initial_storage_frac: dict[str, float]
    irrigation_efficiency: float = 0.65

    def tank(self, tid: str) -> TankSpec:
        return next(t for t in self.tanks if t.id == tid)

    def fo(self, fid: str) -> FoSpec:
        return next(f for f in self.fos if f.id == fid)

    def fo_of(self, tid: str) -> FoSpec | None:
        return next((f for f in self.fos if f.tank_id == tid), None)

    def upstream_of(self, tid: str) -> list[str]:
        """Transitive upstream tanks (relation `upstreamOf`), nearest first."""
        direct = {t.id: [] for t in self.tanks}
        for t in self.tanks:
            if t.downstream_id in direct:
                direct[t.downstream_id].append(t.id)
        out: list[str] = []
        frontier = sorted(direct[tid])
        while frontier:
            out.extend(frontier)
            frontier = sorted(u for f in frontier for u in direct[f])
        return out

    def path(self, src: str, dst: str) -> list[str]:
        """Tank ids from src to dst following `feedsInto`; empty if not connected."""
        path = [src]
        cur = self.tank(src)
        while cur.id != dst:
            if cur.downstream_id is None:
                return []
            cur = self.tank(cur.downstream_id)
            path.append(cur.id)
        return path

    def topo_order(self) -> list[str]:
        """Upstream-first ordering."""
        depth: dict[str, int] = {}
        for t in self.tanks:
            depth[t.id] = len(self.upstream_of(t.id))
        return [t.id for t in sorted(self.tanks, key=lambda x: (depth[x.id], x.id))]

    def is_head(self, tid: str) -> bool:
        return not self.upstream_of(tid)


class CropPlanItem(BaseModel):
    crop_id: str
    area_ha: float
    start_day: int  # offset (days) from season start


class CropPlan(BaseModel):
    fo_id: str
    season_id: str
    items: list[CropPlanItem]
    bethma: bool = False
    extent: float = 1.0

    @property
    def area_ha(self) -> float:
        return sum(i.area_ha for i in self.items)


class Season(BaseModel):
    id: str
    kind: Literal["YALA", "MAHA"]
    start_date: date
    end_date: date
    planning_window_days: int = 14


class SeasonAgreement(BaseModel):
    season_id: str
    fo_id: str
    tank_id: str
    plan: CropPlan
    committed_volume_m3: float
    demand_m3: float
    transfer_pledges_in_m3: float = 0.0
    fallback: bool = False


class WaterTransfer(BaseModel):
    id: str
    from_tank: str
    to_tank: str
    volume_m3: float
    release_day: int
    arrival_day: int
    status: str = "released"


class Forecast(BaseModel):
    issued_day: int
    horizon_days: int
    daily_rain_mm_mean: list[float]
    tercile_outlook: Literal["BELOW", "NORMAL", "ABOVE"] = "NORMAL"


class Alert(BaseModel):
    kind: str  # SPILL_RISK | DROUGHT | AGENT_DOWN | AGENT_UP | HEAVY_RAIN | FLOOD
    source: str
    severity: int = 1
    tick: int = 0
    eta_day: int | None = None
    volume_m3: float = 0.0
    note: str = ""
