"""FarmerOrgAgent — utility-based, BDI-flavoured request agent (docs/03 §3.2)."""
from __future__ import annotations

import numpy as np

from ...domain import crops as cm
from ...domain.ontology import CropPlan, CropPlanItem
from ...messaging.acl import Brain
from ...messaging.acl import Performative as P
from ...world.actions import AbandonAction, AdoptPlanAction, ScaleAreaAction
from .base import AgentContext


class FarmerOrgBrain(Brain):
    def __init__(self, ctx: AgentContext):
        self.fid = ctx.agent_id.split(":")[1]
        super().__init__(ctx.agent_id)
        self.b = ctx.bundle
        self.spec = ctx.bundle.cascade.fo(self.fid)
        self.tank_id = self.spec.tank_id
        self.command_ha = ctx.bundle.cascade.tank(self.tank_id).command_ha
        self.p = ctx.bundle.scenario.params
        self.cal = ctx.bundle.cal
        self.eff = ctx.bundle.cascade.irrigation_efficiency
        self.join_tick = ctx.join_tick
        self.peff = cm.expected_peff_by_month(ctx.bundle.climate, 1.0)
        self.season_id = self.cal.season_id
        self.outlook = "NORMAL"
        self.cands = self._make_candidates()
        self.mu = 0.1 * max(c["income"] for c in self.cands)
        self.prev: dict | None = None
        self.hint: dict | None = None
        self.rejections = 0
        self.rounds = 0
        self.plan: CropPlan | None = None
        self.profile: np.ndarray | None = None
        self.agreement: dict | None = None
        self.pending_actions: list = []
        self.bucket = 0.0
        self.items: list[dict] = []
        self.low_count: dict[int, int] = {}
        self.sent_requests = 0
        self.fallback = False
        self.forecast = [0.0] * 7
        self.dry: np.ndarray | None = None
        self.area_prof: np.ndarray | None = None
        self.abandoned = 0
        self.scale_applied = 1.0
        self.last_status: dict = {}

    # ----- candidate plans (deterministic order, docs/03 §3.2) -----
    def _make_candidates(self) -> list[dict]:
        cr = self.b.crops
        out = []
        ofc = self.spec.preferred_ofc
        for pf in (1.0, 0.75, 0.5, 0.0):
            if 1 - pf > self.spec.ofc_cap_frac + 1e-9:
                continue
            for var in ("paddy_105", "paddy_90"):
                if pf == 0.0 and var != "paddy_105":
                    continue
                for ext in (1.0, 0.8, 0.6, 0.4, 0.2):
                    for off in (0, 7, 14):
                        items = []
                        area = ext * self.command_ha
                        if pf > 0:
                            items.append(CropPlanItem(crop_id=var, area_ha=area * pf, start_day=off))
                        if pf < 1:
                            items.append(CropPlanItem(crop_id=ofc, area_ha=area * (1 - pf), start_day=off))
                        plan = CropPlan(fo_id=self.fid, season_id=self.season_id, items=items,
                                        bethma=ext < 1.0, extent=ext)
                        demand = cm.plan_demand_m3(plan, cr, self.b.climate, self.cal, self.eff, self.peff)
                        inc = sum(i.area_ha * (cr[i.crop_id].potential_yield_t_ha * cr[i.crop_id].price_rs_kg * 1000
                                               - cr[i.crop_id].cost_rs_ha) for i in items)
                        out.append({"plan": plan, "demand": demand, "pf": pf, "ext": ext, "off": off, "var": var,
                                    "income": inc, "order": len(out)})
        return out

    def utility(self, c: dict, f: float = 1.0, p_risk: float = 0.0) -> float:
        cr, fe = self.b.crops, min(1.0, f)
        e = risk = 0.0
        for i in c["plan"].items:
            cp = cr[i.crop_id]
            yr = cm.yield_ratio(fe, cp.ky) if fe < 1 else 1.0
            e += i.area_ha * (cp.potential_yield_t_ha * yr * cp.price_rs_kg * 1000 - cp.cost_rs_ha)
            risk += i.area_ha * cp.cost_rs_ha * p_risk
        return e - self.spec.risk_aversion * risk + self.mu * c["ext"]

    def _p_risk(self, demand: float) -> float:
        q = self.hint.get("quantiles") if self.hint else None
        if not q or demand <= 0:
            return 0.0
        thr = 0.6 * demand
        levels = np.linspace(0, 1, len(q))
        return float(np.interp(thr, q, levels, left=0.0, right=1.0))

    def _choose(self, max_demand: float | None, min_extent: float = 0.0) -> dict:
        widen = 0
        while True:
            allowed_pf = max(0.0, self.spec.min_paddy_frac - 0.25 * (self.rejections + widen))
            pool = [c for c in self.cands if c["pf"] >= allowed_pf - 1e-9 and c["ext"] >= min_extent - 1e-9
                    and (max_demand is None or c["demand"] <= max_demand)]
            if pool or allowed_pf <= 0:
                break
            widen += 1
        if not pool:
            return min((c for c in self.cands if c["ext"] == 0.2), key=lambda c: (c["demand"], c["order"]))
        return max(pool, key=lambda c: (round(self.utility(c, 1.0, self._p_risk(c["demand"])), 2), -c["order"]))

    # ----- messaging -----
    def on_percept(self, tick, percept):
        self.tick = tick
        d = percept.data
        self.items = d["items"]
        self.bucket = d["bucket_m3"]
        out = []
        if self.join_tick is not None and tick == self.join_tick:
            out.append(self.msg(P.REQUEST, "coord", "presence", {"join": "fo", "spec": self.spec.model_dump()}))
        act = [i for i in self.items if not i["abandoned"] and not i["finished"] and tick >= i["start_tick"]]
        mean_rel = float(np.mean([i["rel_et"] for i in act])) if act else 1.0
        self.last_status = {"fo_id": self.fid, "mean_rel_et": mean_rel, "bucket_m3": self.bucket,
                            "items": self.items, "area_ha": sum(i["area_ha"] for i in self.items if not i["abandoned"])}
        out.append(self.msg(P.INFORM, ["coord", f"tank:{self.tank_id}"], "state-publish", self.last_status))
        sd = self.cal.season_day(tick)
        if self.plan is not None and 0 <= sd < self.cal.season_len - 5 and sd % self.p.rotation_days == 0:
            out += self._rotation_request(tick)
        return out

    def _rotation_request(self, tick) -> list:
        n = self.p.rotation_days
        if self.dry is None:
            return []
        # dry-weather gross demand minus effective rain expected from the 7-day forecast (FO-side model)
        need_gross = 0.0
        for k in range(n):
            t = tick + k
            if t >= len(self.dry):
                break
            g = float(self.dry[t])
            if k >= 1 and k - 1 < len(self.forecast):
                g = max(0.0, g - cm.effective_rain_mm(self.forecast[k - 1]) * float(self.area_prof[t]) * 10.0 / self.eff)
            need_gross += g
        if need_gross <= 1.0:
            return []
        vol = max(0.0, need_gross - self.bucket / self.eff)
        # mid-season rule: abandon the least valuable item after repeated low relative ET
        out = []
        for idx, it in enumerate(self.items):
            if it["abandoned"] or it["finished"] or tick - it["start_tick"] < 20:
                continue
            self.low_count[idx] = self.low_count.get(idx, 0) + 1 if it["rel_et"] < 0.5 else 0
        if any(v >= 2 for v in self.low_count.values()):
            cands = [i for i, it in enumerate(self.items) if not it["abandoned"] and not it["finished"]
                     and self.low_count.get(i, 0) >= 2]
            idx = min(cands, key=lambda i: self.items[i]["area_ha"] * (1.0 if self.b.crops[self.items[i]["crop_id"]].is_paddy else 2.0))
            self.pending_actions.append(AbandonAction(self.fid, idx))
            self.low_count[idx] = 0
            self.abandoned += 1
            out.append(self.msg(P.INFORM, f"tank:{self.tank_id}", "rotation-issue", {"kind": "ABANDON", "item": idx}))
        self.sent_requests += 1
        out.append(self.msg(P.REQUEST, f"tank:{self.tank_id}", "rotation-issue",
                            {"volume_m3": vol, "rotation_days": n, "fo_id": self.fid}))
        return out

    def on_message(self, tick, m):
        self.tick = tick
        c, out = m.content, []
        if m.protocol == "kanna-planning":
            out += self._kanna(m)
        elif m.protocol == "rotation-issue":
            if m.performative == P.PROPOSE:
                out.append(self.msg(P.ACCEPT_PROPOSAL, m.sender, "rotation-issue", {"volume_m3": c["volume_m3"]},
                                    conv=m.conversation_id, in_reply_to=m.reply_with))
        elif m.protocol == "drought":
            out += self._drought(m)
        elif m.protocol == "state-publish" and m.sender == "weather":
            self.forecast = list(c.get("forecast_7d", self.forecast))
        return out

    def _proposal_msg(self, m, c: dict) -> list:
        self.prev = c
        self.rounds += 1
        return [self.msg(P.PROPOSE, m.sender, "kanna-planning", {
            "plan": c["plan"].model_dump(), "est_demand_m3": c["demand"], "extent": c["ext"],
            "utility": self.utility(c), "round": self.rounds, "fo_id": self.fid},
            conv=m.conversation_id, in_reply_to=m.reply_with)]

    def _kanna(self, m) -> list:
        c = m.content
        if m.performative == P.INFORM and c.get("kind") == "OUTLOOK":
            self.outlook = c["outlook"]
        elif m.performative == P.CFP:
            if c.get("rebalance"):
                ch = self._choose(None, min_extent=float(c.get("min_extent", 0.0)))
            elif self.prev is None:
                ch = self._choose(None)
            else:
                bound = self.prev["demand"] - float(self.hint.get("deficit_m3", 0.0)) if self.hint else None
                ch = self._choose(None if bound is None else bound * 0.98)
            return self._proposal_msg(m, ch)
        elif m.performative == P.REJECT_PROPOSAL:
            self.rejections += 1
            self.hint = c
        elif m.performative == P.ACCEPT_PROPOSAL:
            self.hint = None
        elif m.performative == P.CONFIRM:
            self.agreement = c["agreement"]
            self.fallback = bool(self.agreement.get("fallback"))
            self.plan = CropPlan(**self.agreement["plan"])
            self._build_profiles()
            self.pending_actions.append(AdoptPlanAction(self.fid, self.plan))
        return []

    def _build_profiles(self) -> None:
        cl, cr = self.b.climate, self.b.crops
        self.profile = cm.plan_daily_gross_m3(self.plan, cr, cl, self.cal, self.eff, self.peff)
        self.dry = cm.plan_daily_gross_m3(self.plan, cr, cl, self.cal, self.eff, {m: 0.0 for m in range(1, 13)})
        n = len(self.dry)
        self.area_prof = np.zeros(n)
        for i in self.plan.items:
            t0 = self.cal.season_start_tick + i.start_day
            self.area_prof[t0:t0 + cr[i.crop_id].duration_days] += i.area_ha

    def _drought(self, m) -> list:
        c = m.content
        if m.performative == P.CFP and self.plan is not None:
            t0 = self.tick
            remaining = float(self.profile[t0:].sum()) if self.profile is not None else 0.0
            mx = float(c["max_demand_m3"])
            scale = 1.0 if remaining <= mx or remaining <= 0 else max(0.4, np.floor(mx / remaining / 0.2) * 0.2)
            return [self.msg(P.PROPOSE, m.sender, "drought", {
                "scale": float(scale), "bethma": scale < 1.0, "remaining_demand_m3": remaining,
                "fo_id": self.fid}, conv=m.conversation_id, in_reply_to=m.reply_with)]
        if m.performative == P.ACCEPT_PROPOSAL and self.plan is not None:
            s = float(c["scale"])
            if s < 1.0:
                self.pending_actions.append(ScaleAreaAction(self.fid, s))
                t0 = self.tick
                for arr in (self.profile, self.dry, self.area_prof):
                    arr[t0:] *= s
                self.scale_applied *= s
        return []

    def on_tick_end(self, tick):
        acts, self.pending_actions = self.pending_actions, []
        return acts

    def on_resume(self, tick):
        pass

    def snapshot(self):
        return {"plan": self.plan.model_dump() if self.plan else None, "rounds": self.rounds,
                "rejections": self.rejections, "fallback": self.fallback, "abandoned": self.abandoned,
                "scale_applied": self.scale_applied, "status": self.last_status.get("mean_rel_et")}
