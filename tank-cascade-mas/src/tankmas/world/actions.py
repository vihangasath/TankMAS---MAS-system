"""Actions agents can apply to the World (their only way to change it)."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..domain.ontology import CropPlan


@dataclass
class ReleaseAction:
    tank_id: str
    irrigation_m3: float = 0.0
    transfer_m3: float = 0.0
    transfer_to: str | None = None   # final destination tank of the transfer
    controlled_m3: float = 0.0       # pre-release (flood) to the downstream link


@dataclass
class AdoptPlanAction:
    fo_id: str
    plan: CropPlan


@dataclass
class AbandonAction:
    fo_id: str
    item_index: int


@dataclass
class ScaleAreaAction:
    fo_id: str
    factor: float


Action = ReleaseAction | AdoptPlanAction | AbandonAction | ScaleAreaAction


@dataclass
class Percept:
    tick: int
    data: dict = field(default_factory=dict)
