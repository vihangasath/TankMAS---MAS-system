"""The World: true hydrological + crop state. NOT an agent (golden rule 2)."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from ..config import Bundle
from ..domain import crops as cropmod
from ..domain import forecast as fc
from ..domain import rainfall as rf
from ..domain.hydrology import TankInputs, step_tank
from .actions import AbandonAction, AdoptPlanAction, Percept, ReleaseAction, ScaleAreaAction


@dataclass
class Flow:
    volume_m3: float
    kind: str                # spill | return | transfer | controlled
    dest: str | None = None  # final destination (transfers only)
    origin: str = ""


@dataclass
class FieldItem:
    crop_id: str
    area_ha: float
    start_tick: int
    max_area_ha: float
    cum_need_m3: float = 0.0   # net crop water need to date (m³)
    cum_use_m3: float = 0.0
    abandoned: bool = False
    abandon_tick: int | None = None
    finished: bool = False
    rel_yield: float | None = None


@dataclass
class FoField:
    fo_id: str
    tank_id: str
    items: list[FieldItem] = field(default_factory=list)
    bucket_m3: float = 0.0
    waste_m3: float = 0.0


class World:
    def __init__(self, bundle: Bundle, seed: int):
        self.b = bundle
        self.cal = bundle.cal
        sc = bundle.scenario
        self.p = sc.params
        casc = bundle.cascade
        ss = np.random.SeedSequence(seed)
        r_rain, r_sens, r_fc, r_out = (np.random.default_rng(s) for s in ss.spawn(4))
        self.rng_sens, self.rng_fc = r_sens, r_fc
        self.n_ticks = self.cal.end_tick
        n_gen = self.n_ticks + 10
        if sc.rainfall_csv:
            rain = rf.load_rain_csv(sc.rainfall_csv, self.cal.start_date, n_gen)
            rain = rain * sc.rain_scale
        else:
            rain = rf.generate_rain(bundle.climate, self.cal.start_date, n_gen, r_rain, sc.rain_scale)
        self.rain = rf.add_extreme_events(rain, sc.extreme_events, self.cal.season_start_tick)
        self.outlook = fc.seasonal_outlook(
            self.rain, bundle.climate, self.cal, self.p.outlook_skill, r_out, sc.outlook_override
        )
        self.storage = {t.id: casc.initial_storage_frac.get(t.id, 0.5) * t.capacity_m3 for t in casc.tanks}
        self.pipe: dict[str, dict[int, list[Flow]]] = {t.id: defaultdict(list) for t in casc.tanks}
        self.fields = {f.id: FoField(f.id, f.tank_id) for f in casc.fos}
        self.pending: dict[str, ReleaseAction] = {}
        self.delivered_today: dict[str, float] = {f: 0.0 for f in self.fields}
        self.last_rel_today: dict[str, float] = {f: 0.0 for f in self.fields}
        self.rows: list[dict] = []
        self.fo_rows: list[dict] = []
        self.outlet_m3 = 0.0
        self.tick = 0
        self.eff = casc.irrigation_efficiency

    # ---------- percepts ----------
    def _noise(self, sigma: float) -> float:
        return float(self.rng_sens.normal(1.0, sigma))

    def tank_percept(self, tid: str) -> Percept:
        p = self.p
        flows = self.pipe[tid].get(self.tick, [])
        arr = {
            "total": sum(f.volume_m3 for f in flows if f.kind != "transfer" or f.dest == tid),
            "transfer_in": sum(f.volume_m3 for f in flows if f.kind == "transfer" and f.dest == tid),
        }
        return Percept(self.tick, {
            "storage_m3": max(0.0, self.storage[tid] * self._noise(p.sigma_storage)),
            "rain_mm": max(0.0, float(self.rain[self.tick]) * self._noise(p.sigma_rain)),
            "inflow_up_m3": max(0.0, arr["total"] * self._noise(p.sigma_flow)),
            "transfer_received_m3": arr["transfer_in"],
        })

    def fo_percept(self, fid: str) -> Percept:
        f = self.fields[fid]
        items = []
        for it in f.items:
            rel = (it.cum_use_m3 / it.cum_need_m3) if it.cum_need_m3 > 1e-9 else 1.0
            items.append({
                "crop_id": it.crop_id, "area_ha": it.area_ha, "abandoned": it.abandoned,
                "finished": it.finished, "start_tick": it.start_tick,
                "rel_et": min(1.0, max(0.0, rel * self._noise(self.p.sigma_field))),
            })
        return Percept(self.tick, {
            "items": items, "bucket_m3": f.bucket_m3 * self._noise(self.p.sigma_field),
            "delivered_m3": self.last_rel_today[fid],
        })

    def weather_percept(self) -> Percept:
        return Percept(self.tick, {
            "forecast_7d": fc.make_forecast(self.rain, self.tick, self.rng_fc),
            "outlook": self.outlook,
            "true_rain_mm": float(self.rain[self.tick]),
        })

    # ---------- actions ----------
    def apply(self, actions: list) -> None:
        for a in actions:
            if isinstance(a, ReleaseAction):
                self.pending[a.tank_id] = a
            elif isinstance(a, AdoptPlanAction):
                f = self.fields[a.fo_id]
                f.items = [
                    FieldItem(i.crop_id, i.area_ha, self.cal.season_start_tick + i.start_day, i.area_ha)
                    for i in a.plan.items
                ]
            elif isinstance(a, AbandonAction):
                it = self.fields[a.fo_id].items[a.item_index]
                if not it.abandoned and not it.finished:
                    it.abandoned, it.abandon_tick = True, self.tick
                    it.rel_yield = 0.0
            elif isinstance(a, ScaleAreaAction):
                for it in self.fields[a.fo_id].items:
                    if not it.abandoned and not it.finished:
                        it.area_ha *= a.factor

    # ---------- dynamics ----------
    def step(self) -> None:
        t = self.tick
        casc = self.b.cascade
        clim = self.b.climate
        m = self.cal.month_of(t)
        mc = clim.months[m]
        rain = float(self.rain[t])
        self.last_rel_today = {f: 0.0 for f in self.fields}

        for tid in casc.topo_order():
            spec = casc.tank(tid)
            flows = self.pipe[tid].pop(t, [])
            qu = sum(f.volume_m3 for f in flows if f.kind != "transfer" or f.dest == tid)
            transfer_in = sum(f.volume_m3 for f in flows if f.kind == "transfer" and f.dest == tid)
            passing = [f for f in flows if f.kind == "transfer" and f.dest != tid]
            act = self.pending.pop(tid, None)
            rel_irr = act.irrigation_m3 if act else 0.0
            xfer = (act.transfer_m3 if act else 0.0) + (act.controlled_m3 if act else 0.0)
            s0 = self.storage[tid]
            s1, terms = step_tank(s0, TankInputs(rain, mc.epan, clim.pan_coeff, qu, rel_irr, xfer), spec)
            self.storage[tid] = s1
            # split the actual transfer/controlled release between its kinds (pro-rata)
            tr_req = act.transfer_m3 if act else 0.0
            ct_req = act.controlled_m3 if act else 0.0
            rx = terms["release_xfer_m3"]
            tr_out = rx * tr_req / (tr_req + ct_req) if (tr_req + ct_req) > 0 else 0.0
            ct_out = rx - tr_out
            irr = terms["release_irr_m3"]
            ret = spec.return_flow_frac * irr
            out_flows: list[Flow] = []
            if terms["spill_m3"] > 0:
                out_flows.append(Flow(terms["spill_m3"], "spill", origin=tid))
            if ret > 0:
                out_flows.append(Flow(ret, "return", origin=tid))
            if tr_out > 0:
                out_flows.append(Flow(tr_out, "transfer", act.transfer_to if act else None, tid))
            if ct_out > 0:
                out_flows.append(Flow(ct_out, "controlled", origin=tid))
            out_flows += [Flow(f.volume_m3, "transfer", f.dest, f.origin) for f in passing]
            link_loss = outlet = 0.0
            for fl in out_flows:
                if spec.downstream_id is None:
                    outlet += fl.volume_m3
                    continue
                lost = fl.volume_m3 * spec.link_loss_frac
                link_loss += lost
                net = fl.volume_m3 - lost
                arr_t = t + spec.link_lag_days
                self.pipe[spec.downstream_id][arr_t].append(Flow(net, fl.kind, fl.dest, fl.origin))
            self.outlet_m3 += outlet
            fo = casc.fo_of(tid)
            if fo and irr > 0:
                self.fields[fo.id].bucket_m3 += irr * self.eff
                self.last_rel_today[fo.id] = irr
            row = {
                "tick": t, "day": self.cal.season_day(t), "date": str(self.cal.date_of(t)), "tank_id": tid,
                "storage_start_m3": s0, "storage_end_m3": s1, "rain_mm": rain, **terms,
                "inflow_up_m3": qu, "transfer_in_m3": transfer_in,
                "pass_through_m3": sum(f.volume_m3 for f in passing), "return_flow_m3": ret,
                "transfer_out_m3": tr_out, "controlled_out_m3": ct_out, "link_loss_m3": link_loss,
                "outlet_m3": outlet, "dead_m3": spec.dead_storage_m3, "reserve_m3": spec.reserve_m3,
                "capacity_m3": spec.capacity_m3,
            }
            self.rows.append(row)

        # fields
        for f in self.fields.values():
            self._step_field(f, t, rain, m)
        self.tick += 1

    def _step_field(self, f: FoField, t: int, rain: float, month: int) -> None:
        et0 = self.b.climate.months[month].et0
        needs: list[tuple[FieldItem, float]] = []
        for it in f.items:
            crop = self.b.crops[it.crop_id]
            d = t - it.start_tick
            if it.abandoned or it.finished or d < 0:
                continue
            if d >= crop.duration_days:
                self._finish(it, crop)
                continue
            needs.append((it, cropmod.nir_mm(crop, d, et0, rain) * it.area_ha * 10.0))
        total = sum(n for _, n in needs)
        use_tot = min(f.bucket_m3, total)
        f.bucket_m3 -= use_tot
        cap = 5.0 * total
        if f.bucket_m3 > max(cap, 0.0) and total > 0:
            f.waste_m3 += f.bucket_m3 - cap
            f.bucket_m3 = cap
        for it, need in needs:
            use = use_tot * need / total if total > 0 else 0.0
            it.cum_need_m3 += need
            it.cum_use_m3 += use
        self.fo_rows.append({
            "tick": t, "day": self.cal.season_day(t), "fo_id": f.fo_id, "tank_id": f.tank_id,
            "need_net_m3": total, "used_net_m3": use_tot, "delivered_gross_m3": self.last_rel_today[f.fo_id],
            "rel_et_today": (use_tot / total) if total > 0 else 1.0, "bucket_m3": f.bucket_m3,
            "active_ha": sum(it.area_ha for it, _ in needs), "waste_m3": f.waste_m3,
        })

    def _finish(self, it: FieldItem, crop) -> None:
        rel = it.cum_use_m3 / it.cum_need_m3 if it.cum_need_m3 > 1e-9 else 1.0
        it.rel_yield = cropmod.yield_ratio(rel, crop.ky)
        it.finished = True

    def finalize(self) -> None:
        for f in self.fields.values():
            for it in f.items:
                if not it.finished and not it.abandoned:
                    self._finish(it, self.b.crops[it.crop_id])
