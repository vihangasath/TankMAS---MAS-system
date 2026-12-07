"""YAML → pydantic loaders. Fails fast with clear errors."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from .domain.calendar import Calendar
from .domain.ontology import CascadeSpec, ClimateSpec, Crop, FoSpec, TankSpec

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def resolve(path: str | Path) -> Path:
    p = Path(path)
    if p.is_absolute() or p.exists():
        return p.resolve()
    return (PROJECT_ROOT / p).resolve()


def _yaml(path: str | Path) -> dict[str, Any]:
    with open(resolve(path)) as f:
        return yaml.safe_load(f)


class Params(BaseModel):
    rotation_days: int = 4
    equity_floor: float = 0.4
    max_rounds: int = 8
    drought_threshold: float = 0.3
    outlook_skill: float = 0.6
    heavy_rain_mm: float = 100.0
    ensemble_k: int = 50
    sigma_storage: float = 0.03
    sigma_rain: float = 0.10
    sigma_field: float = 0.05
    sigma_flow: float = 0.10
    silent_ticks_down: int = 3
    max_message_rounds: int = 400


class ScenarioSpec(BaseModel):
    id: str
    name: str
    description: str = ""
    season: Literal["YALA", "MAHA"]
    year: int = 2026
    cascade: str = "config/cascades/demo_cascade.yaml"
    crops: str = "config/crops.yaml"
    climate: str = "config/climate/dry_zone_placeholder.yaml"
    rain_scale: float = 1.0
    rainfall_csv: str | None = None
    extreme_events: list[dict] = Field(default_factory=list)
    outlook_override: Literal["BELOW", "NORMAL", "ABOVE"] | None = None
    failures: list[dict] = Field(default_factory=list)
    joins: list[dict] = Field(default_factory=list)
    initial_storage_frac: dict[str, float] | None = None
    params: Params = Field(default_factory=Params)
    planning_window_days: int = 14
    season_days: int | None = None


class Bundle(BaseModel):
    """Everything a run needs, resolved."""

    scenario: ScenarioSpec
    cascade: CascadeSpec            # full physical cascade (including later joiners)
    founding_ids: list[str]         # tanks known to the coordinator at start
    crops: dict[str, Crop]
    climate: ClimateSpec
    cal_kind: str = ""

    @property
    def cal(self) -> Calendar:
        s = self.scenario
        return Calendar(s.season, s.year, s.planning_window_days, s.season_days)


def load_cascade(path: str) -> CascadeSpec:
    c = _yaml(path)["cascade"]
    tanks, fos = [], []
    for t in c["tanks"]:
        fo = t.pop("fo", None)
        tanks.append(TankSpec(**t))
        if fo:
            fos.append(FoSpec(**fo, tank_id=t["id"]))
    return CascadeSpec(
        id=c["id"], name=c["name"], tanks=tanks, fos=fos,
        initial_storage_frac=c.get("initial_storage_frac", {}),
        irrigation_efficiency=c.get("irrigation_efficiency", 0.65),
    )


def load_bundle(scenario_path: str | Path) -> Bundle:
    sc = ScenarioSpec(**_yaml(scenario_path))
    cascade = load_cascade(sc.cascade)
    founding = [t.id for t in cascade.tanks]
    for j in sc.joins:
        t = TankSpec(**j["tank"])
        cascade.tanks.append(t)
        cascade.fos.append(FoSpec(**j["fo"], tank_id=t.id))
        cascade.initial_storage_frac[t.id] = j.get("initial_storage_frac", 0.5)
    if sc.initial_storage_frac:
        cascade.initial_storage_frac.update(sc.initial_storage_frac)
    for t in cascade.tanks:
        if t.return_flow_frac > 1 - cascade.irrigation_efficiency + 1e-9:
            raise ValueError(f"{t.id}: return_flow_frac exceeds irrigation losses (1-eff)")
        if t.downstream_id and t.downstream_id not in {x.id for x in cascade.tanks}:
            raise ValueError(f"{t.id}: unknown downstream {t.downstream_id}")
    crops = {c["id"]: Crop(**c) for c in _yaml(sc.crops)["crops"]}
    climate = ClimateSpec(**_yaml(sc.climate)["climate"])
    return Bundle(scenario=sc, cascade=cascade, founding_ids=founding, crops=crops, climate=climate)
