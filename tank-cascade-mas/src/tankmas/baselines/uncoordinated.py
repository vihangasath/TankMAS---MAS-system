"""B0 — uncoordinated status quo (docs/06 §6.2): every FO plants 100% paddy_105 at season start;
each tank serves its own FO first-come; no transfers, no warnings, no negotiation."""
from __future__ import annotations

from ..config import Bundle
from ..domain import crops as cm
from ..domain.ontology import CropPlan, CropPlanItem
from ..world.actions import AdoptPlanAction, ReleaseAction
from ..world.world import World


def run_uncoordinated(bundle: Bundle, seed: int, progress=None) -> World:
    w = World(bundle, seed)
    casc, cal = bundle.cascade, bundle.cal
    eff = casc.irrigation_efficiency
    for tick in range(w.n_ticks):
        w.tick = tick
        acts: list = []
        if tick == cal.season_start_tick:
            for fo in casc.fos:
                area = casc.tank(fo.tank_id).command_ha
                plan = CropPlan(fo_id=fo.id, season_id=cal.season_id,
                                items=[CropPlanItem(crop_id="paddy_105", area_ha=area, start_day=0)])
                acts.append(AdoptPlanAction(fo.id, plan))
        m = cal.month_of(tick)
        et0 = bundle.climate.months[m].et0
        for fo in casc.fos:
            f = w.fields[fo.id]
            need = 0.0
            for it in f.items:
                d = tick - it.start_tick
                crop = bundle.crops[it.crop_id]
                if not it.abandoned and 0 <= d < crop.duration_days:
                    need += cm.nir_mm(crop, d, et0, float(w.rain[tick])) * it.area_ha * 10.0
            want = max(0.0, need - f.bucket_m3) / eff
            if want > 0:
                acts.append(ReleaseAction(fo.tank_id, irrigation_m3=want))
        w.apply(acts)
        w.step()
        if progress:
            progress(tick, w.n_ticks)
    w.finalize()
    return w
