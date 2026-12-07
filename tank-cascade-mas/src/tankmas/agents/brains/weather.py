"""WeatherAgent — simple reflex / information provider (docs/03 §3.4)."""
from __future__ import annotations

from ...messaging.acl import Brain
from ...messaging.acl import Performative as P
from .base import AgentContext


class WeatherBrain(Brain):
    def __init__(self, ctx: AgentContext):
        super().__init__("weather")
        self.heavy = ctx.bundle.scenario.params.heavy_rain_mm
        self.last: dict = {}

    def on_percept(self, tick, percept):
        self.tick = tick
        d = percept.data
        self.last = d
        out = []
        if tick == 0:
            out.append(self.msg(P.INFORM, "*", "kanna-planning", {"outlook": d["outlook"], "kind": "OUTLOOK"}))
        out.append(self.msg(P.INFORM, "*", "state-publish", {"forecast_7d": d["forecast_7d"], "kind": "FORECAST"}))
        heavy = [(i + 1, v) for i, v in enumerate(d["forecast_7d"]) if v > self.heavy]
        if heavy:
            out.append(self.msg(P.INFORM, "coord", "spill-warning", {
                "kind": "HEAVY_RAIN", "eta_day": heavy[0][0], "max_mm": max(v for _, v in heavy)}))
        return out

    def snapshot(self):
        return {"outlook": self.last.get("outlook"), "forecast_7d": self.last.get("forecast_7d")}
