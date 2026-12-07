"""CascadeCoordinatorAgent — goal-based mediator, blackboard owner (docs/03 §3.3)."""
from __future__ import annotations

import math

from ...coordination.blackboard import Blackboard
from ...domain import crops as cm
from ...domain.ontology import CascadeSpec, CropPlan, CropPlanItem, FoSpec, TankSpec
from ...messaging.acl import Brain
from ...messaging.acl import Performative as P
from ...world.actions import ReleaseAction
from .base import AgentContext


class CoordinatorBrain(Brain):
    def __init__(self, ctx: AgentContext):
        super().__init__("coord")
        self.b = ctx.bundle
        self.p = ctx.bundle.scenario.params
        self.cal = ctx.bundle.cal
        self.flags = ctx.flags
        full = ctx.bundle.cascade
        self.eff = full.irrigation_efficiency
        self.tanks: dict[str, TankSpec] = {t.id: t for t in full.tanks if t.id in ctx.bundle.founding_ids}
        self.fos: dict[str, FoSpec] = {f.id: f for f in full.fos if f.tank_id in self.tanks}
        self.bb = Blackboard(season=self.cal.season_id)
        self.last_seen: dict[str, int] = {}
        self.down: set[str] = set()
        for t in self.tanks:
            self.last_seen[f"tank:{t}"] = 0
        for f in self.fos:
            self.last_seen[f"fo:{f}"] = 0
        self.outlook = "NORMAL"
        self.p2: dict | None = None
        self.p2_done = False
        self.stats = {"negotiation_rounds": 0, "fallback_fos": [], "equity_rebalance": False, "drought_rounds": 0}
        self.heavy_tick = -99
        self.warn_ticks: dict[str, int] = {}
        self.quiet = 0
        self.drought_last = -99
        self.drought_wait: set[str] = set()
        self.drought_scales: dict[str, float] = {}
        self.default_est: dict[str, float] = {}
        self.default_given: dict[str, float] = {}
        self.peff = cm.expected_peff_by_month(ctx.bundle.climate, 1.0)
        self.plans: dict[str, CropPlan] = {}
        self.out_late: list = []
        self._refresh_directory()

    # ---------- topology view ----------
    @property
    def view(self) -> CascadeSpec:
        return CascadeSpec(id="view", name="view", tanks=list(self.tanks.values()), fos=list(self.fos.values()),
                           initial_storage_frac={}, irrigation_efficiency=self.eff)

    def _refresh_directory(self):
        d = {"coord": {"role": "coordinator", "alive": True}, "weather": {"role": "weather", "alive": True}}
        for t in self.tanks.values():
            d[f"tank:{t.id}"] = {"role": "tank", "downstream": t.downstream_id, "alive": f"tank:{t.id}" not in self.down}
        for f in self.fos.values():
            d[f"fo:{f.id}"] = {"role": "fo", "tank": f.tank_id, "alive": f"fo:{f.id}" not in self.down}
        self.bb.directory = d

    def g2n(self, src: str, dst: str) -> tuple[float, int]:
        path = self.view.path(src, dst)
        hops = max(0, len(path) - 1)
        f, lag = 1.0, 0
        for tid in path[:-1]:
            f *= 1 - self.tanks[tid].link_loss_frac
            lag += self.tanks[tid].link_lag_days
        return f, lag if hops else 0

    # ---------- tick hooks ----------
    def on_percept(self, tick, percept):
        self.tick = tick
        self.bb.tick = tick
        out = []
        if tick >= 1 and self.p2 is None and not self.p2_done:
            out += self._start_p2()
        return out

    def on_message(self, tick, m):
        self.tick = tick
        self.last_seen[m.sender] = tick
        if m.sender in self.down:
            self.down.discard(m.sender)
            self.bb.alerts.append({"kind": "AGENT_UP", "source": m.sender, "tick": tick, "severity": 1})
            self._refresh_directory()
            self.default_est.pop(m.sender, None)
            self.out_late.append(self.msg(P.INFORM, "*", "presence", {"kind": "AGENT_UP", "agent": m.sender}))
        h = getattr(self, "_h_" + m.protocol.replace("-", "_"), None)
        return h(m) if h else []

    # ---------- presence & join (P7) ----------
    def _h_presence(self, m):
        c = m.content
        if m.performative == P.REQUEST and c.get("join") == "tank":
            spec = TankSpec(**c["spec"])
            self.tanks[spec.id] = spec
            self.last_seen[m.sender] = self.tick
        elif m.performative == P.REQUEST and c.get("join") == "fo":
            spec = FoSpec(**c["spec"])
            self.fos[spec.id] = spec
            self.last_seen[m.sender] = self.tick
        else:
            return []
        self._refresh_directory()
        self.bb.alerts.append({"kind": "AGENT_JOIN", "source": m.sender, "tick": self.tick, "severity": 1})
        return [self.msg(P.AGREE, m.sender, "presence", {"joined": m.sender}, conv=m.conversation_id,
                         in_reply_to=m.reply_with)]

    # ---------- state publish ----------
    def _h_state_publish(self, m):
        c = m.content
        if m.sender.startswith("tank:"):
            self.bb.tank_states[c["tank_id"]] = {**c, "tick": self.tick}
        elif m.sender.startswith("fo:"):
            self.bb.fo_status[c["fo_id"]] = {k: v for k, v in c.items() if k != "items"} | {"tick": self.tick}
        return []

    # ---------- spill / flood (P5) ----------
    def _h_spill_warning(self, m):
        c = m.content
        if c.get("kind") == "SPILL_RISK" and self.flags.get("warn", True):
            self.warn_ticks[c["tank_id"]] = self.tick
            self.bb.alerts.append({"kind": "SPILL_RISK", "source": c["tank_id"], "tick": self.tick, "severity": 2,
                                   "eta_day": c["eta_day"], "volume_m3": c["expected_spill_m3"]})
        elif c.get("kind") == "HEAVY_RAIN" and self.flags.get("warn", True):
            if self.tick - self.heavy_tick > 3:
                self.bb.alerts.append({"kind": "HEAVY_RAIN", "source": "weather", "tick": self.tick, "severity": 2,
                                       "eta_day": c["eta_day"], "volume_m3": 0.0})
            self.heavy_tick = self.tick
        return []

    # ---------- transfers ----------
    def _h_contract_net_transfer(self, m):
        c = m.content
        if m.performative == P.INFORM and c.get("kind") == "TRANSFER_RELEASED":
            self.bb.transfers.append({"id": f"X{len(self.bb.transfers) + 1}", "from_tank": c["from_tank"],
                                      "to_tank": c["to_tank"], "volume_m3": c["volume_m3"],
                                      "release_day": c["release_day"], "arrival_day": c["arrival_day"],
                                      "net_m3": c["net_m3"], "status": "released"})
            return []
        if self.p2 and c.get("phase") == "planning" and m.performative in (P.PROPOSE, P.REFUSE):
            return self._pledge_reply(m)
        return []

    # =====================================================================
    # P2 — seasonal planning ("digital kanna meeting")
    # =====================================================================
    def _start_p2(self):
        self.p2 = {"phase": "supply", "round": 0, "wait": set(), "fo": {}, "supply": {}, "pledge_bids": {},
                   "rebalanced": False, "active": set(self.fos)}
        self.bb.phase = "P2:supply"
        out = []
        for t in sorted(self.tanks):
            out.append(self.msg(P.REQUEST, f"tank:{t}", "kanna-planning", {"action": "dependable"}))
            self.p2["wait"].add(t)
        return out

    def _h_kanna_planning(self, m):
        c, p2 = m.content, self.p2
        if m.performative == P.INFORM and c.get("kind") == "OUTLOOK":
            self.outlook = c["outlook"]
            return []
        if p2 is None:
            return []
        if p2["phase"] == "supply" and m.performative == P.INFORM and "dependable_supply_m3" in c:
            p2["supply"][c["tank_id"]] = c
            p2["wait"].discard(c["tank_id"])
            if not p2["wait"]:
                return self._new_round(sorted(p2["active"]))
        elif p2["phase"] == "proposals" and m.performative == P.PROPOSE:
            st = p2["fo"].setdefault(c["fo_id"], {})
            st.update(plan=c["plan"], demand=c["est_demand_m3"], extent=c["extent"], status="proposed")
            p2["wait"].discard(c["fo_id"])
            if not p2["wait"]:
                return self._query_feasibility()
        elif p2["phase"] == "feasibility" and m.performative == P.INFORM and c.get("kind") == "FEASIBILITY":
            st = p2["fo"][c["fo_id"]]
            st.update(ds=c["dependable_supply_m3"], deficit=c["deficit_m3"], quantiles=c["quantiles"])
            p2["wait"].discard(c["fo_id"])
            if not p2["wait"]:
                return self._pledge_phase()
        return []

    def _new_round(self, fo_ids):
        p2 = self.p2
        p2["round"] += 1
        self.stats["negotiation_rounds"] = p2["round"]
        p2["phase"] = "proposals"
        self.bb.phase = f"P2:round{p2['round']}"
        p2["round_fos"] = list(fo_ids)
        p2["wait"] = set(fo_ids)
        out = []
        for f in fo_ids:
            reb = p2.get("rebalance_for") == f
            out.append(self.msg(P.CFP, f"fo:{f}", "kanna-planning", {
                "season": self.cal.season_id, "round": p2["round"], "rounds_left": self.p.max_rounds - p2["round"],
                "outlook": self.outlook, "rebalance": reb, "min_extent": self.p.equity_floor if reb else 0.0}))
        return out

    def _query_feasibility(self):
        p2 = self.p2
        p2["phase"] = "feasibility"
        p2["wait"] = set(p2["round_fos"])
        return [self.msg(P.QUERY_IF, f"tank:{self.fos[f].tank_id}", "kanna-planning",
                         {"fo_id": f, "demand_m3": p2["fo"][f]["demand"]}) for f in sorted(p2["round_fos"])]

    def _pledge_phase(self):
        p2 = self.p2
        p2["pledge_bids"] = {}
        p2["pledge_wait"] = set()
        out = []
        if self.flags.get("cnp", True):
            for f in sorted(p2["round_fos"]):
                st = p2["fo"][f]
                st["pledges"] = []
                if st["deficit"] <= 1.0:
                    continue
                dest = self.fos[f].tank_id
                for u in self.view.upstream_of(dest):
                    g, lag = self.g2n(u, dest)
                    conv = f"cnp-plan:{f}:{p2['round']}"
                    out.append(self.msg(P.CFP, f"tank:{u}", "contract-net-transfer", {
                        "phase": "planning", "for_tank": dest, "for_fo": f, "volume_net_m3": st["deficit"],
                        "gross_to_net": g, "needed_by_day": self.cal.season_start_tick, "lag_total": lag}, conv=conv))
                    p2["pledge_wait"].add((f, u))
                    self.bb.adverts.append({"kind": "DEFICIT", "tank": dest, "m3": st["deficit"], "tick": self.tick})
        if not p2["pledge_wait"]:
            return self._decide()
        p2["phase"] = "pledges"
        return out

    def _pledge_reply(self, m):
        p2 = self.p2
        if p2["phase"] != "pledges":
            return []
        c = m.content
        key = (c["for_fo"], c["from_tank"])
        p2["pledge_wait"].discard(key)
        p2["pledge_bids"][key] = m
        if p2["pledge_wait"]:
            return []
        out = []
        by_fo: dict[str, list] = {}
        for (f, u), msg in p2["pledge_bids"].items():
            by_fo.setdefault(f, []).append((u, msg))
        for f in sorted(by_fo):
            st = p2["fo"][f]
            need = st["deficit"]
            offers = sorted([(x, ms) for x, ms in by_fo[f] if ms.performative == P.PROPOSE],
                            key=lambda t: (t[1].content["cost"], len(self.view.path(t[0], self.fos[f].tank_id)), t[0]))
            for u, ms in offers:
                oc = ms.content
                g = oc["net_m3"] / max(1e-9, oc["offer_gross_m3"])
                take_net = min(need, oc["net_m3"])
                if take_net > 1.0:
                    gross = take_net / g
                    st["pledges"].append({"from_tank": u, "gross_m3": gross, "net_m3": take_net,
                                          "lag": self.g2n(u, self.fos[f].tank_id)[1], "conv": ms.conversation_id})
                    out.append(self.msg(P.ACCEPT_PROPOSAL, f"tank:{u}", "contract-net-transfer", {
                        "phase": "planning", "accepted_gross_m3": gross, "for_tank": self.fos[f].tank_id},
                        conv=ms.conversation_id, in_reply_to=ms.reply_with))
                    need -= take_net
                else:
                    out.append(self.msg(P.REJECT_PROPOSAL, f"tank:{u}", "contract-net-transfer", {"phase": "planning"},
                                        conv=ms.conversation_id, in_reply_to=ms.reply_with))
        return out + self._decide()

    def _decide(self):
        p2 = self.p2
        out = []
        for f in sorted(p2["round_fos"]):
            st = p2["fo"][f]
            pledged = sum(p["net_m3"] for p in st.get("pledges", []))
            left = max(0.0, st["deficit"] - pledged)
            if left <= 1.0:
                st["status"] = "accepted"
                out.append(self.msg(P.ACCEPT_PROPOSAL, f"fo:{f}", "kanna-planning", {
                    "provisional": True, "pledged_m3": pledged}))
            else:
                st["status"] = "rejected"
                out.append(self.msg(P.REJECT_PROPOSAL, f"fo:{f}", "kanna-planning", {
                    "deficit_m3": left, "deficit_before_pledges_m3": st["deficit"], "pledged_m3": pledged,
                    "quantiles": st["quantiles"], "demand_m3": st["demand"]}))
        rejected = sorted(f for f in p2["active"] if p2["fo"][f]["status"] != "accepted")
        if rejected and p2["round"] < self.p.max_rounds:
            for f in rejected:  # cancel pledges, they will be re-negotiated with the relaxed plan
                for p in p2["fo"][f].get("pledges", []):
                    out.append(self.msg(P.CANCEL, f"tank:{p['from_tank']}", "contract-net-transfer",
                                        {"for_tank": self.fos[f].tank_id}))
                p2["fo"][f]["pledges"] = []
            p2["rebalance_for"] = None
            return out + self._new_round(rejected)
        if rejected:
            return out + self._fallback(rejected)
        eq = self._equity_check()
        if eq:
            p2["rebalanced"] = True
            self.stats["equity_rebalance"] = True
            p2["rebalance_for"] = eq
            p2["fo"][eq]["status"] = "rebalance"
            for p in p2["fo"][eq].get("pledges", []):
                out.append(self.msg(P.CANCEL, f"tank:{p['from_tank']}", "contract-net-transfer",
                                    {"for_tank": self.fos[eq].tank_id}))
            p2["fo"][eq]["pledges"] = []
            return out + self._new_round([eq])
        return out + self._confirm()

    def _equity_check(self) -> str | None:
        p2 = self.p2
        if p2["rebalanced"] or not self.flags.get("cnp", True):
            return None
        fr = {f: CropPlan(**p2["fo"][f]["plan"]).area_ha / self.tanks[self.fos[f].tank_id].command_ha
              for f in p2["active"]}
        lo = min(fr, key=lambda f: (fr[f], f))
        if fr[lo] < self.p.equity_floor and max(fr.values()) > 0.9 and self.view.upstream_of(self.fos[lo].tank_id):
            return lo
        return None

    def _fallback(self, rejected):
        """Proportional bethma after max_rounds without agreement (docs/03 §3.3)."""
        p2 = self.p2
        out = []
        for f in rejected:
            st = p2["fo"][f]
            tank = self.fos[f].tank_id
            area_full = self.tanks[tank].command_ha
            full = CropPlan(fo_id=f, season_id=self.cal.season_id,
                            items=[CropPlanItem(crop_id="paddy_90", area_ha=area_full, start_day=0)])
            dem = cm.plan_demand_m3(full, self.b.crops, self.b.climate, self.cal, self.eff, self.peff)
            ds = st.get("ds", 0.0) + sum(p["net_m3"] for p in st.get("pledges", []))
            extent = max(0.2, min(1.0, math.floor(min(1.0, ds / max(dem, 1.0)) / 0.2 + 1e-9) * 0.2))
            plan = CropPlan(fo_id=f, season_id=self.cal.season_id, bethma=extent < 1, extent=extent,
                            items=[CropPlanItem(crop_id="paddy_90", area_ha=area_full * extent, start_day=0)])
            st.update(plan=plan.model_dump(), demand=dem * extent, status="fallback", fallback=True)
            self.stats["fallback_fos"].append(f)
        return out + self._confirm()

    def _confirm(self):
        p2 = self.p2
        out = []
        pledges_out: dict[str, list] = {}
        for f in sorted(p2["active"]):
            st = p2["fo"][f]
            tank = self.fos[f].tank_id
            plan = CropPlan(**st["plan"])
            pin = [{"from_tank": p["from_tank"], "gross_m3": p["gross_m3"], "net_m3": p["net_m3"], "lag": p["lag"]}
                   for p in st.get("pledges", [])]
            ag = {"season_id": self.cal.season_id, "fo_id": f, "tank_id": tank, "plan": plan.model_dump(),
                  "committed_volume_m3": st["demand"], "demand_m3": st["demand"],
                  "transfer_pledges_in_m3": sum(p["net_m3"] for p in pin), "fallback": bool(st.get("fallback"))}
            self.bb.agreements[f] = ag
            self.plans[f] = plan
            for p in pin:
                pledges_out.setdefault(p["from_tank"], []).append({"to_tank": tank, "gross_m3": p["gross_m3"]})
            out.append(self.msg(P.CONFIRM, f"fo:{f}", "kanna-planning", {"agreement": ag}))
            out.append(self.msg(P.CONFIRM, f"tank:{tank}", "kanna-planning", {"agreement": ag, "pledges_in": pin}))
        p2["phase"] = "done"
        self.p2_done = True
        self.bb.phase = "operations"
        self.stats["agreed_tick"] = self.tick
        return out

    # =====================================================================
    # P6 — drought and bethma
    # =====================================================================
    def _h_drought(self, m):
        c = m.content
        if m.performative == P.PROPOSE:
            self.drought_wait.discard(c["fo_id"])
            self.drought_scales[c["fo_id"]] = c["scale"]
            out = [self.msg(P.ACCEPT_PROPOSAL, m.sender, "drought", {"scale": c["scale"]},
                            conv=m.conversation_id, in_reply_to=m.reply_with)]
            if not self.drought_wait:
                out.append(self.msg(P.CONFIRM, "*", "drought", {"scales": self.drought_scales, "mode": "DROUGHT"}))
            return out
        return []

    # ---------- end of tick: monitoring, presence, modes ----------
    def on_tick_end(self, tick):
        self.tick = tick
        self.bb.tick = tick
        msgs = self._monitor(tick)
        self.out_late += msgs
        return self._default_releases(tick)

    def _monitor(self, tick) -> list:
        out = []
        # presence (P7)
        for agent, seen in sorted(self.last_seen.items()):
            if agent in self.down or agent not in self.bb.directory:
                continue
            if tick - seen >= self.p.silent_ticks_down:
                self.down.add(agent)
                self.default_est[agent] = -1.0
                self.bb.alerts.append({"kind": "AGENT_DOWN", "source": agent, "tick": tick, "severity": 3})
                self._refresh_directory()
                out.append(self.msg(P.INFORM, "*", "presence", {"kind": "AGENT_DOWN", "agent": agent}))
        # flood mode
        if self.flags.get("warn", True):
            recent = [t for t, k in self.warn_ticks.items() if tick - k <= 3]
            trigger = len(recent) >= 2 or (tick - self.heavy_tick <= 2)
            if trigger and self.bb.mode != "FLOOD":
                self.bb.mode = "FLOOD"
                self.quiet = 0
                self.bb.alerts.append({"kind": "FLOOD", "source": "coord", "tick": tick, "severity": 3})
                out.append(self.msg(P.INFORM, "*", "spill-warning", {"kind": "FLOOD"}))
            elif self.bb.mode == "FLOOD":
                self.quiet = 0 if trigger or recent else self.quiet + 1
                if self.quiet >= 6:
                    self.bb.mode = "NORMAL"
                    out.append(self.msg(P.INFORM, "*", "spill-warning", {"kind": "NORMAL"}))
        # drought mode
        sd = self.cal.season_day(tick)
        if self.p2_done and 10 <= sd < self.cal.season_len - 20 and self.bb.tank_states:
            caps = sum(self.tanks[t].capacity_m3 for t in self.bb.tank_states if t in self.tanks)
            st = sum(v["storage_est_m3"] for t, v in self.bb.tank_states.items() if t in self.tanks)
            frac = st / caps if caps else 1.0
            if (frac < self.p.drought_threshold and tick - self.drought_last >= 20
                    and self.stats["drought_rounds"] < 3 and self.bb.mode != "FLOOD"):
                self.drought_last = tick
                self.stats["drought_rounds"] += 1
                self.bb.mode = "DROUGHT"
                self.bb.alerts.append({"kind": "DROUGHT", "source": "coord", "tick": tick, "severity": 3})
                out.append(self.msg(P.INFORM, "*", "drought", {"mode": "DROUGHT", "cascade_storage_frac": frac}))
                self.drought_wait = set(self.fos)
                for f in sorted(self.fos):
                    ts = self.bb.tank_states.get(self.fos[f].tank_id, {})
                    out.append(self.msg(P.CFP, f"fo:{f}", "drought", {
                        "max_demand_m3": ts.get("usable_m3", 0.0), "adjustment": "mid-season"}))
        return out

    def flush_msgs(self):
        out, self.out_late = self.out_late, []
        return out

    def _default_releases(self, tick) -> list:
        """Default sluice schedule for tanks whose agent is down (docs/04 P7)."""
        acts = []
        for agent in sorted(self.down):
            if not agent.startswith("tank:"):
                continue
            tid = agent.split(":")[1]
            fo = self.view.fo_of(tid)
            plan = self.plans.get(fo.id) if fo else None
            if plan is None or not self.p2_done:
                continue
            ts = self.bb.tank_states.get(tid, {})
            if self.default_est.get(agent, -1.0) < 0:
                self.default_est[agent] = ts.get("storage_est_m3", 0.0)
            prof = cm.plan_daily_gross_m3(plan, self.b.crops, self.b.climate, self.cal, self.eff, self.peff)
            sp = self.tanks[tid]
            want = float(prof[tick]) if tick < len(prof) else 0.0
            avail = max(0.0, self.default_est[agent] - sp.dead_storage_m3 - sp.reserve_m3)
            rel = min(want, avail, sp.sluice_max_m3_day)
            self.default_est[agent] -= rel
            if rel > 0:
                acts.append(ReleaseAction(tid, rel))
        return acts

    def snapshot(self):
        self.bb.stats = dict(self.stats)
        return self.bb.model_dump(mode="json")
