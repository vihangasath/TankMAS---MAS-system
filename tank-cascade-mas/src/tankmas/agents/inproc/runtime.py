"""In-process runtime: synchronous tick loop over the InProcBus (docs/04 §4.2)."""
from __future__ import annotations

import json

import numpy as np

from ...config import Bundle
from ...messaging.bus import InProcBus
from ...messaging.logger import MessageLogger
from ...world.actions import Percept
from ...world.world import World
from ..brains.base import AgentContext
from ..brains.coordinator import CoordinatorBrain
from ..brains.farmer_org import FarmerOrgBrain
from ..brains.tank import TankBrain
from ..brains.weather import WeatherBrain

STRATEGY_FLAGS = {
    "mas": {"cnp": True, "warn": True},
    "mas-nocnp": {"cnp": False, "warn": True},
    "mas-nowarn": {"cnp": True, "warn": False},
}


class InProcRuntime:
    def __init__(self, bundle: Bundle, seed: int, strategy: str = "mas", log_path=None, progress=None):
        self.b = bundle
        self.seed = seed
        self.world = World(bundle, seed)
        self.logger = MessageLogger(log_path)
        self.bus = InProcBus(self.logger)
        self.flags = STRATEGY_FLAGS[strategy]
        self.p = bundle.scenario.params
        self.cal = bundle.cal
        self.progress = progress
        self.brains: dict = {}
        self.active_from: dict[str, int] = {}
        self.blackboards: list[dict] = []
        rngs = np.random.SeedSequence([seed, 99]).spawn(len(bundle.cascade.tanks) * 2 + 4)
        joins = {j["tank"]["id"]: int(j["day"]) for j in bundle.scenario.joins}
        i = 0

        def ctx(aid, join=None):
            nonlocal i
            i += 1
            return AgentContext(aid, bundle, np.random.default_rng(rngs[i]), self.flags, join)

        self.brains["coord"] = CoordinatorBrain(ctx("coord"))
        self.brains["weather"] = WeatherBrain(ctx("weather"))
        for t in bundle.cascade.tanks:
            j = joins.get(t.id)
            self.brains[f"tank:{t.id}"] = TankBrain(ctx(f"tank:{t.id}", j))
            fo = bundle.cascade.fo_of(t.id)
            if fo:
                self.brains[f"fo:{fo.id}"] = FarmerOrgBrain(ctx(f"fo:{fo.id}", j))
            if j is not None:
                self.active_from[f"tank:{t.id}"] = j
                if fo:
                    self.active_from[f"fo:{fo.id}"] = j
        self.failures = []
        for f in bundle.scenario.failures:
            s0 = self.cal.season_start_tick
            self.failures.append((f["agent"], s0 + int(f["down_day"]), s0 + int(f["up_day"])))
        for a in self.brains:
            self.bus.register(a)
        self.agents = sorted(self.brains)

    def _is_down(self, agent: str, tick: int) -> bool:
        return any(a == agent and d <= tick < u for a, d, u in self.failures)

    def _active(self, agent: str, tick: int) -> bool:
        return tick >= self.active_from.get(agent, 0) and not self._is_down(agent, tick)

    def _round(self, tick: int) -> None:
        for _ in range(self.p.max_message_rounds):
            if not self.bus.pending():
                return
            for a in self.agents:
                for m in self.bus.take(a):
                    if self._active(a, tick):
                        self.bus.send_all(self.brains[a].on_message(tick, m))
        raise RuntimeError(f"message rounds exceeded at tick {tick} (runaway negotiation?)")

    def run(self) -> World:
        w = self.world
        for tick in range(w.n_ticks):
            w.tick = tick
            for a in self.agents:
                off = self._is_down(a, tick) or tick < self.active_from.get(a, 0)
                if off:
                    self.bus.down.add(a)
                else:
                    self.bus.down.discard(a)
                    if tick > 0 and self._is_down(a, tick - 1):
                        self.brains[a].on_resume(tick)
            for a in self.agents:
                if not self._active(a, tick):
                    continue
                self.bus.send_all(self.brains[a].flush_msgs())
                kind = a.split(":")[0]
                if kind == "tank":
                    pc = w.tank_percept(a.split(":")[1])
                elif kind == "fo":
                    pc = w.fo_percept(a.split(":")[1])
                elif kind == "weather":
                    pc = w.weather_percept()
                else:
                    pc = Percept(tick, {})
                self.bus.send_all(self.brains[a].on_percept(tick, pc))
            self._round(tick)
            actions = []
            for a in self.agents:
                if self._active(a, tick):
                    actions += self.brains[a].on_tick_end(tick)
            w.apply(actions)
            w.step()
            self.blackboards.append(self.brains["coord"].snapshot())
            if self.progress:
                self.progress(tick, w.n_ticks)
        w.finalize()
        self.logger.flush()
        return w

    def agreements(self) -> dict:
        return self.brains["coord"].bb.agreements

    def snapshots(self) -> dict:
        return {a: b.snapshot() for a, b in self.brains.items()}

    def dump_blackboard(self, path) -> None:
        with open(path, "w") as f:
            for s in self.blackboards:
                f.write(json.dumps(s) + "\n")
