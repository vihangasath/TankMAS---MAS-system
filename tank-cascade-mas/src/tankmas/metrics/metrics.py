"""KPIs (docs/06 §6.3)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import Bundle
from ..world.world import World


def jain(x: list[float]) -> float:
    x = np.asarray(x, float)
    return float(x.sum() ** 2 / (len(x) * (x**2).sum())) if (x**2).sum() > 0 else 1.0


def fo_results(w: World, b: Bundle) -> list[dict]:
    res = []
    casc = b.cascade
    for fid, f in w.fields.items():
        command = casc.tank(f.tank_id).command_ha
        inc = cost = area_kept = fail = prod = 0.0
        planned = 0.0
        yr_weighted = 0.0
        for it in f.items:
            crop = b.crops[it.crop_id]
            planned += it.max_area_ha
            if it.abandoned:
                prog = min(1.0, max(0.0, ((it.abandon_tick or 0) - it.start_tick) / crop.duration_days))
                cost += crop.cost_rs_ha * it.max_area_ha * prog
                fail += it.max_area_ha
                continue
            ry = it.rel_yield if it.rel_yield is not None else 0.0
            inc += ry * crop.potential_yield_t_ha * it.area_ha * crop.price_rs_kg * 1000.0
            cost += crop.cost_rs_ha * it.area_ha
            area_kept += it.area_ha
            yr_weighted += ry * it.area_ha
            if ry < 0.4:
                fail += it.area_ha
            else:
                prod += it.area_ha
        res.append({
            "fo_id": fid, "tank_id": f.tank_id, "command_ha": command, "planned_ha": planned,
            "cultivated_ha": area_kept, "productive_ha": prod, "failure_ha": fail,
            "gross_income_rs": inc, "cost_rs": cost, "net_income_rs": inc - cost,
            "rel_yield_cmd": yr_weighted / command if command else 0.0,
            "net_income_per_cmd_ha": (inc - cost) / command if command else 0.0,
            "rel_et_mean": float(np.mean([(i.cum_use_m3 / i.cum_need_m3) for i in f.items
                                           if i.cum_need_m3 > 0] or [1.0])),
        })
    return res


def compute_metrics(w: World, b: Bundle, msg_counts: dict | None = None, extra: dict | None = None) -> dict:
    df = pd.DataFrame(w.rows)
    fos = fo_results(w, b)
    casc = b.cascade
    inflow_tot = df["qc_m3"].sum() + df["rain_m3"].sum()
    irr_rel = float(df["release_irr_m3"].sum())
    net = sum(f["net_income_rs"] for f in fos)
    viol = df[df["storage_end_m3"] < df["dead_m3"] + df["reserve_m3"] - 1e-6]
    season = df[df["tick"] >= b.cal.season_start_tick]
    viol_s = season[season["storage_end_m3"] < season["dead_m3"] + season["reserve_m3"] - 1e-6]
    heads = [t.id for t in casc.tanks if casc.is_head(t.id)]
    tails = [t.id for t in casc.tanks if t.downstream_id is None]
    ry = {f["tank_id"]: f["rel_yield_cmd"] for f in fos}
    head_y = np.mean([ry[t] for t in heads if t in ry]) if heads else 0.0
    tail_y = np.mean([ry[t] for t in tails if t in ry]) if tails else 0.0
    spill_by_tank = df.groupby("tank_id")["spill_m3"].sum().to_dict()
    bund = df[df["storage_end_m3"] >= 0.98 * df["capacity_m3"]].groupby("tank_id").size().to_dict()
    out = {
        "cultivated_ha": sum(f["cultivated_ha"] for f in fos),
        "productive_ha": sum(f["productive_ha"] for f in fos),
        "failure_ha": sum(f["failure_ha"] for f in fos),
        "net_income_rs": net,
        "irrigation_released_m3": irr_rel,
        "water_productivity_rs_m3": net / irr_rel if irr_rel > 0 else 0.0,
        "spill_loss_pct": 100.0 * w.outlet_m3 / max(1.0, inflow_tot),
        "outlet_m3": w.outlet_m3,
        "total_spill_m3": float(df["spill_m3"].sum()),
        "reserve_violation_days": int(viol["tick"].nunique()),
        "reserve_violation_tank_days": int(len(viol)),
        "reserve_violation_days_season": int(viol_s["tick"].nunique()),
        "bund_risk_tank_days": int(sum(bund.values())),
        "jain_equity": jain([f["rel_yield_cmd"] for f in fos]),
        "head_tail_gap": float(head_y - tail_y),
        "transfers_m3": float(df["transfer_out_m3"].sum()),
        "pre_release_m3": float(df["controlled_out_m3"].sum()),
        "spill_by_tank": spill_by_tank,
        "fo": fos,
    }
    if msg_counts is not None:
        out["messages_total"] = int(sum(msg_counts.values()))
        out["messages_by_protocol"] = dict(msg_counts)
    if extra:
        out.update(extra)
    return out


def mass_balance_errors(w: World) -> dict:
    """Max |ΔS − (inflows − outflows)| per tank-day, and cascade-level residual."""
    df = pd.DataFrame(w.rows)
    d = (df["storage_end_m3"] - df["storage_start_m3"]) - (
        df["qc_m3"] + df["qu_m3"] + df["rain_m3"] - df["evap_m3"] - df["seep_m3"]
        - df["release_irr_m3"] - df["release_xfer_m3"] - df["spill_m3"])
    return {"tank_day_max_abs": float(d.abs().max())}
