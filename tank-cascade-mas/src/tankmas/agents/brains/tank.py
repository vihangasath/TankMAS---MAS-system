"""TankAgent — model-based + goal-based resource agent (docs/03 §3.1)."""
from __future__ import annotations

import numpy as np

from ...domain import forecast as fc
from ...domain.hydrology import allocate_pro_rata, water_area_ha
from ...domain.ontology import TankSpec
from ...messaging.acl import Brain
from ...messaging.acl import Performative as P
from ...world.actions import ReleaseAction
from .base import AgentContext

Q_LEVELS = np.linspace(0, 1, 11)


def dependable_supply(spec: TankSpec, s_hat: float, bundle, tick: int, outlook: str, k: int,
                      rng: np.random.Generator) -> dict:
    """Q75 Monte-Carlo of the tank's own water balance (no releases) over the rest of the season."""
    cal, clim = bundle.cal, bundle.climate
    ens = fc.planning_ensemble(clim, cal, tick, outlook, k, rng)[:, tick:cal.end_tick]
    area = water_area_ha(spec, s_hat)
    ticks = range(tick, cal.end_tick)
    epan = np.array([clim.months[cal.month_of(t)].epan for t in ticks])
    evap = float((clim.pan_coeff * epan).sum() * area * 10.0)
    seep = spec.seepage_mm_day * area * 10.0 * len(ticks)
    qc = spec.runoff_coeff * ens.sum(axis=1) * spec.catchment_ha * 10.0
    surf = ens.sum(axis=1) * area * 10.0
    net = qc + surf - evap - seep
    ds = np.maximum(0.0, s_hat - spec.dead_storage_m3 - spec.reserve_m3 + net)
    return {
        "dependable_supply_m3": float(np.quantile(ds, 0.25)),
        "q75_inflow_m3": float(np.quantile(net, 0.25)),
        "quantiles": [float(x) for x in np.quantile(ds, Q_LEVELS)],
    }


class TankBrain(Brain):
    def __init__(self, ctx: AgentContext):
        self.spec: TankSpec = ctx.bundle.cascade.tank(ctx.agent_id.split(":")[1])
        super().__init__(ctx.agent_id)
        self.b = ctx.bundle
        self.p = ctx.bundle.scenario.params
        self.rng = ctx.rng
        self.flags = ctx.flags
        self.join_tick = ctx.join_tick
        self.fo_id = (ctx.bundle.cascade.fo_of(self.spec.id) or type("x", (), {"id": None})).id
        self.eff = ctx.bundle.cascade.irrigation_efficiency
        self.s_hat: float | None = None
        self.forecast = [0.0] * 7
        self.outlook = "NORMAL"
        self.mode = "NORMAL"
        self.base_ds = 0.0
        self.quantiles: list[float] = [0.0] * 11
        self.own_demand = 0.0
        self.agreement: dict | None = None
        self.committed = 0.0
        self.delivered = 0.0
        self.pledges_in: dict[str, dict] = {}
        self.pledges_out: dict[str, float] = {}
        self.holds: dict[str, tuple[str, float]] = {}
        self.queue: list[float] = []
        self.xfer_queue: list[list] = []
        self.warnings: dict[str, dict] = {}
        self.last_warn_vol = 0.0
        self.flood_today = 0.0
        self.expected_spill = 0.0
        self.backlog = 0.0
        self.auto_rotation = False
        self.last_grant = 0.0
        self.last_release = 0.0
        self.cnp: dict[str, dict] = {}
        self.transfers_received = 0.0
        self.stats = {"transfers_out": 0.0, "transfers_in": 0.0, "pre_release": 0.0}

    # ----- helpers -----
    @property
    def usable(self) -> float:
        return max(0.0, (self.s_hat or 0.0) - self.spec.dead_storage_m3 - self.spec.reserve_m3)

    def _pending_out(self) -> float:
        return sum(self.queue) + sum(v for _, v in self.xfer_queue)

    def _ds(self) -> float:
        pin = sum(p["net"] for p in self.pledges_in.values())
        return max(0.0, self.base_ds + pin - sum(self.pledges_out.values()))

    def surplus(self) -> float:
        return self._ds() - 1.1 * self.own_demand - sum(g for _, g in self.holds.values())

    # ----- percepts -----
    def on_percept(self, tick, percept):
        self.tick = tick
        d = percept.data
        sp = self.spec
        if self.s_hat is None:
            self.s_hat = d["storage_m3"]
        else:
            pred = (self.s_hat - self.last_release + d["inflow_up_m3"]
                    + sp.runoff_coeff * d["rain_mm"] * sp.catchment_ha * 10.0)
            self.s_hat = pred + 0.5 * (d["storage_m3"] - pred)
        self.transfers_received = d["transfer_received_m3"]
        if self.transfers_received > 0:
            self.stats["transfers_in"] += self.transfers_received
            if self.backlog > 0:
                extra = min(self.backlog, self.transfers_received * self.eff / 0.65)
                self.queue += [extra / 3.0] * 3
                self.backlog -= extra
        out = []
        if self.join_tick is not None and tick == self.join_tick:
            out.append(self.msg(P.REQUEST, "coord", "presence", {"join": "tank", "spec": sp.model_dump()}))
        content = {
            "tank_id": sp.id, "storage_est_m3": self.s_hat, "storage_frac": self.s_hat / sp.capacity_m3,
            "usable_m3": self.usable, "surplus_m3": self.surplus() if self.agreement else 0.0,
            "dependable_supply_m3": self._ds(), "expected_spill_m3": self.expected_spill,
            "delivered_m3": self.delivered, "committed_m3": self.committed, "mode": self.mode,
        }
        recv = ["coord"] + ([f"tank:{sp.downstream_id}"] if sp.downstream_id else [])
        out.append(self.msg(P.INFORM, recv, "state-publish", content))
        return out

    # ----- messages -----
    def on_message(self, tick, m):
        self.tick = tick
        h = getattr(self, "_h_" + m.protocol.replace("-", "_"), None)
        return h(m) if h else []

    def _h_state_publish(self, m):
        if m.sender == "weather":
            self.forecast = list(m.content.get("forecast_7d", self.forecast))
        return []

    def _h_presence(self, m):
        c = m.content
        if c.get("kind") == "AGENT_DOWN" and c.get("agent") == f"fo:{self.fo_id}":
            self.auto_rotation = True
        if c.get("kind") == "AGENT_UP" and c.get("agent") == f"fo:{self.fo_id}":
            self.auto_rotation = False
        return []

    def _h_drought(self, m):
        self.mode = m.content.get("mode", self.mode)
        return []

    # -- kanna planning (P2)
    def _h_kanna_planning(self, m):
        c, out = m.content, []
        if m.performative == P.INFORM and c.get("kind") == "OUTLOOK":
            self.outlook = c["outlook"]
        elif m.performative == P.REQUEST and c.get("action") == "dependable":
            r = dependable_supply(self.spec, self.s_hat or 0.0, self.b, self.tick, self.outlook,
                                  self.p.ensemble_k, self.rng)
            self.base_ds, self.quantiles = r["dependable_supply_m3"], r["quantiles"]
            out.append(self.msg(P.INFORM, m.sender, "kanna-planning", {"tank_id": self.spec.id, **r},
                                conv=m.conversation_id, in_reply_to=m.reply_with))
        elif m.performative == P.QUERY_IF:
            self.own_demand = float(c["demand_m3"])
            ds = self._ds()
            shift = ds - self.base_ds
            out.append(self.msg(P.INFORM, m.sender, "kanna-planning", {
                "kind": "FEASIBILITY", "fo_id": c["fo_id"], "tank_id": self.spec.id, "demand_m3": self.own_demand,
                "dependable_supply_m3": ds, "feasibility_ratio": ds / max(1.0, self.own_demand),
                "deficit_m3": max(0.0, self.own_demand - ds),
                "quantiles": [q + shift for q in self.quantiles]},
                conv=m.conversation_id, in_reply_to=m.reply_with))
        elif m.performative == P.CONFIRM or (m.performative == P.INFORM and "agreement" in c):
            self.agreement = c["agreement"]
            self.committed = float(self.agreement["committed_volume_m3"])
            self.own_demand = float(self.agreement["demand_m3"])
            self.pledges_in = {p["from_tank"]: {"gross": p["gross_m3"], "net": p["net_m3"],
                                                "factor": p["net_m3"] / max(1e-9, p["gross_m3"]),
                                                "lag": p.get("lag", 1)}
                               for p in c.get("pledges_in", [])}
        return out

    # -- contract net (P4)
    def _h_contract_net_transfer(self, m):
        c, out, perf = m.content, [], m.performative
        if perf == P.CFP:
            g2n = float(c["gross_to_net"])
            need_gross = float(c["volume_net_m3"]) / g2n
            if c["phase"] == "planning":
                offer = min(need_gross, max(0.0, self.surplus()))
            else:
                pend = self._pending_out()
                avail = max(0.0, self.usable - pend)
                offer = min(need_gross, self.pledges_out.get(c["for_tank"], 0.0), avail)
            if offer > 1.0 and self.flags.get("cnp", True):
                if c["phase"] == "planning":
                    self.holds[m.conversation_id + "|" + self.spec.id] = (c["for_tank"], offer)
                risk = (self.committed + offer) / max(1.0, self._ds()) if self.agreement else offer / max(1.0, self._ds())
                out.append(self.msg(P.PROPOSE, m.sender, "contract-net-transfer", {
                    "phase": c["phase"], "offer_gross_m3": offer, "net_m3": offer * g2n, "cost": risk,
                    "for_tank": c["for_tank"], "for_fo": c.get("for_fo"), "from_tank": self.spec.id,
                    "lag_total": c.get("lag_total", 1)},
                    conv=m.conversation_id, in_reply_to=m.reply_with))
            else:
                out.append(self.msg(P.REFUSE, m.sender, "contract-net-transfer", {
                    "phase": c["phase"], "reason": "no surplus", "from_tank": self.spec.id,
                    "for_tank": c["for_tank"], "for_fo": c.get("for_fo")},
                    conv=m.conversation_id, in_reply_to=m.reply_with))
        elif perf == P.ACCEPT_PROPOSAL:
            acc = float(c["accepted_gross_m3"])
            self.holds.pop(m.conversation_id + "|" + self.spec.id, None)
            if c["phase"] == "planning":
                self.pledges_out[c["for_tank"]] = self.pledges_out.get(c["for_tank"], 0.0) + acc
            else:
                self.pledges_out[c["for_tank"]] = max(0.0, self.pledges_out.get(c["for_tank"], 0.0) - acc)
                self.xfer_queue.append([c["for_tank"], acc])
                self.stats["transfers_out"] += acc
                out.append(self.msg(P.INFORM, [m.sender, "coord"], "contract-net-transfer", {
                    "kind": "TRANSFER_RELEASED", "from_tank": self.spec.id, "to_tank": c["for_tank"],
                    "volume_m3": acc, "release_day": self.tick, "net_m3": acc * float(c.get("gross_to_net", 1.0)),
                    "arrival_day": self.tick + int(c.get("lag_total", 1))},
                    conv=m.conversation_id, in_reply_to=m.reply_with))
        elif perf == P.REJECT_PROPOSAL:
            self.holds.pop(m.conversation_id + "|" + self.spec.id, None)
        elif perf == P.CANCEL:
            dest = c.get("for_tank")
            self.pledges_out.pop(dest, None)
            for k in [k for k, (d, _) in self.holds.items() if d == dest]:
                self.holds.pop(k)
        elif perf in (P.PROPOSE, P.REFUSE) and m.conversation_id in self.cnp:
            out += self._collect_bid(m)
        return out

    def _start_cnp(self, shortfall_net: float) -> list:
        out = []
        pledgers = {k: v for k, v in self.pledges_in.items() if v["gross"] > 1.0}
        if not pledgers or not self.flags.get("cnp", True) or shortfall_net < 50:
            return out
        conv = f"cnp-op:{self.spec.id}:{self.tick}"
        if conv in self.cnp:
            return out
        self.cnp[conv] = {"need_net": shortfall_net, "expected": len(pledgers), "bids": []}
        for src, p in sorted(pledgers.items()):
            out.append(self.msg(P.CFP, f"tank:{src}", "contract-net-transfer", {
                "phase": "operation", "for_tank": self.spec.id, "volume_net_m3": min(shortfall_net, p["net"]),
                "gross_to_net": p["factor"], "needed_by_day": self.tick + 2,
                "lag_total": p["lag"]}, conv=conv))
        return out

    def _collect_bid(self, m):
        st = self.cnp[m.conversation_id]
        st["bids"].append(m)
        if len(st["bids"]) < st["expected"]:
            return []
        out, need = [], st["need_net"]
        offers = sorted((b for b in st["bids"] if b.performative == P.PROPOSE),
                        key=lambda b: (b.content["cost"], b.sender))
        for b in offers:
            f = b.content["net_m3"] / max(1e-9, b.content["offer_gross_m3"])
            take_net = min(need, b.content["net_m3"])
            if take_net > 1.0:
                gross = take_net / f
                p = self.pledges_in.get(b.content["from_tank"])
                if p:
                    p["gross"] = max(0.0, p["gross"] - gross)
                    p["net"] = max(0.0, p["net"] - take_net)
                out.append(self.msg(P.ACCEPT_PROPOSAL, b.sender, "contract-net-transfer", {
                    "phase": "operation", "accepted_gross_m3": gross, "for_tank": self.spec.id,
                    "gross_to_net": f, "lag_total": b.content.get("lag_total", 1)},
                    conv=m.conversation_id, in_reply_to=b.reply_with))
                need -= take_net
            else:
                out.append(self.msg(P.REJECT_PROPOSAL, b.sender, "contract-net-transfer", {
                    "phase": "operation"}, conv=m.conversation_id, in_reply_to=b.reply_with))
        self.backlog += st["need_net"] - need
        del self.cnp[m.conversation_id]
        return out

    # -- rotational issue (P3)
    def _h_rotation_issue(self, m):
        c, out = m.content, []
        if m.performative == P.REQUEST:
            req = float(c["volume_m3"])
            out += self._serve_request(m, req)
        elif m.performative == P.ACCEPT_PROPOSAL:
            self._schedule(float(c["volume_m3"]))
        elif m.performative == P.INFORM and c.get("kind") == "ABANDON":
            self.committed = max(0.0, self.committed * 0.7)
        return out

    def _serve_request(self, m, req: float) -> list:
        out = []
        avail = max(0.0, self.usable - sum(self.xfer_queue_vols()) - sum(self.queue))
        cap_left = max(0.0, 1.2 * self.committed - self.delivered) if self.agreement else req
        entitled = min(req, cap_left)
        if entitled < req:  # extra request: served only from verified surplus (docs/03 §3.1 goal 4)
            sp = self.spec
            keep = 0.15 * (sp.capacity_m3 - sp.dead_storage_m3 - sp.reserve_m3)
            extra_ok = max(0.0, avail - sum(self.pledges_out.values()) - keep)
            entitled += min(req - entitled, extra_ok)
        grant = allocate_pro_rata(avail, {"irr": entitled})["irr"]
        if grant >= 0.98 * req:
            self._schedule(grant)
            out.append(self.msg(P.AGREE, m.sender, "rotation-issue", {"volume_m3": grant},
                                conv=m.conversation_id, in_reply_to=m.reply_with))
        elif grant > 1.0:
            out.append(self.msg(P.PROPOSE, m.sender, "rotation-issue", {
                "volume_m3": grant, "reason": "limited by reserve/commitment"},
                conv=m.conversation_id, in_reply_to=m.reply_with))
        else:
            out.append(self.msg(P.REFUSE, m.sender, "rotation-issue", {"reason": "reserve protected"},
                                conv=m.conversation_id, in_reply_to=m.reply_with))
        if grant < 0.98 * req:
            out += self._start_cnp(req - grant)
        return out

    def xfer_queue_vols(self):
        return [v for _, v in self.xfer_queue]

    def _schedule(self, volume: float) -> None:
        n = self.p.rotation_days
        self.queue += [volume / n] * n
        self.last_grant = volume
        self.delivered += volume

    # -- spill warning (P5)
    def _h_spill_warning(self, m):
        c = m.content
        if m.performative == P.INFORM and c.get("kind") == "SPILL_RISK" and self.flags.get("warn", True):
            self.warnings[m.sender] = {"vol": c["net_arrival_m3"], "arrival": c["arrival_tick"]}
        elif m.performative == P.INFORM and c.get("kind") in ("FLOOD", "NORMAL"):
            self.mode = c["kind"]
        return []

    def _assess_spill(self) -> tuple[float, int]:
        sp = self.spec
        area = water_area_ha(sp, self.s_hat or 0.0)
        k = (sp.runoff_coeff * sp.catchment_ha + area) * 10.0
        per_day = [r * k for r in self.forecast]
        for w in self.warnings.values():
            d = w["arrival"] - self.tick
            if 0 <= d < 7:
                per_day[d] += w["vol"]
        cap = sp.capacity_m3 * (0.9 if self.mode == "FLOOD" else 1.0)
        cum, eta = self.s_hat or 0.0, 0
        for d, v in enumerate(per_day):
            cum += v
            if cum > cap and eta == 0:
                eta = d + 1
        excess = max(0.0, cum - cap)
        return excess, (eta or 7)

    # ----- end of tick: act -----
    def on_tick_end(self, tick):
        self.tick = tick
        sp = self.spec
        self.warnings = {k: w for k, w in self.warnings.items() if w["arrival"] >= tick - 1}
        self._pending_msgs = []
        self.flood_today = 0.0
        if self.flags.get("warn", True) and self.s_hat is not None:
            excess, eta = self._assess_spill()
            room = max(0.0, self.usable)
            plan_pre = min(excess, room)
            self.flood_today = min(sp.sluice_max_m3_day, plan_pre / max(1, eta - 1) if eta > 1 else plan_pre)
            self.expected_spill = max(0.0, excess - plan_pre)
            if excess > 0.02 * sp.capacity_m3 or (excess > 0 and self.last_warn_vol > 0):
                if abs(excess - self.last_warn_vol) > 0.05 * max(excess, 1.0) or self.last_warn_vol == 0:
                    self._warn(excess, eta)
                    self.last_warn_vol = excess
            elif excess <= 0:
                self.last_warn_vol = 0.0
        irr = self.queue.pop(0) if self.queue else 0.0
        if self.auto_rotation and not self.queue and (tick - self.b.cal.season_start_tick) % self.p.rotation_days == 0 \
                and self.b.cal.season_start_tick <= tick < self.b.cal.end_tick - 5 and self.last_grant > 0:
            self._schedule(min(self.last_grant, max(0.0, 1.2 * self.committed - self.delivered)))
        xfer, dest = 0.0, None
        if self.xfer_queue:
            dest, vol = self.xfer_queue[0]
            xfer = min(vol, max(0.0, sp.sluice_max_m3_day - irr))
            self.xfer_queue[0][1] -= xfer
            if self.xfer_queue[0][1] < 1.0:
                self.xfer_queue.pop(0)
        ctrl = min(self.flood_today, max(0.0, sp.sluice_max_m3_day - irr - xfer))
        room = self.usable
        irr_a = min(irr, room)
        xfer_a = min(xfer, max(0.0, room - irr_a))
        ctrl_a = min(ctrl, max(0.0, room - irr_a - xfer_a))
        self.stats["pre_release"] += ctrl_a
        self.last_release = irr_a + xfer_a + ctrl_a
        if irr > irr_a:
            self.backlog += (irr - irr_a)
        if self.last_release <= 0:
            return []
        return [ReleaseAction(sp.id, irr_a, xfer_a, dest, ctrl_a)]

    def _warn(self, excess: float, eta: int):
        sp = self.spec
        net = excess * (1 - sp.link_loss_frac)
        content = {"kind": "SPILL_RISK", "tank_id": sp.id, "expected_spill_m3": excess, "eta_day": eta,
                   "net_arrival_m3": net, "arrival_tick": self.tick + eta - 1 + sp.link_lag_days}
        recv = ["coord"] + ([f"tank:{sp.downstream_id}"] if sp.downstream_id else [])
        self._pending_msgs.append(self.msg(P.INFORM, recv, "spill-warning", content))

    def flush_msgs(self) -> list:
        out, self._pending_msgs = getattr(self, "_pending_msgs", []), []
        return out

    def on_resume(self, tick):
        self.queue, self.xfer_queue, self.holds, self.cnp = [], [], {}, {}
        self.s_hat = None

    def snapshot(self):
        return {"s_hat": self.s_hat, "committed": self.committed, "delivered": self.delivered,
                "pledges_in": self.pledges_in, "pledges_out": self.pledges_out, "mode": self.mode,
                "expected_spill_m3": self.expected_spill, **self.stats}
