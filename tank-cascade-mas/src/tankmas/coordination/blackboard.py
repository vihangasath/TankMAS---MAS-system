"""Blackboard (docs/04 §4.4) — shared state posted by the Coordinator."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Blackboard(BaseModel):
    tick: int = 0
    season: str | None = None
    mode: Literal["NORMAL", "FLOOD", "DROUGHT"] = "NORMAL"
    phase: str = "idle"
    tank_states: dict[str, dict] = Field(default_factory=dict)
    fo_status: dict[str, dict] = Field(default_factory=dict)
    adverts: list[dict] = Field(default_factory=list)
    agreements: dict[str, dict] = Field(default_factory=dict)
    transfers: list[dict] = Field(default_factory=list)
    alerts: list[dict] = Field(default_factory=list)
    directory: dict[str, dict] = Field(default_factory=dict)
    stats: dict = Field(default_factory=dict)
