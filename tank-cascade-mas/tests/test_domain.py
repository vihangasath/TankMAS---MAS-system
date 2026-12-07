import numpy as np

from tankmas.config import load_bundle
from tankmas.domain import crops as cm
from tankmas.domain import rainfall as rf
from tankmas.domain.hydrology import TankInputs, allocate_pro_rata, step_tank


def bundle(name="s1_normal_maha"):
    return load_bundle(f"config/scenarios/{name}.yaml")


def test_hydrology_mass_balance_and_limits():
    b = bundle()
    spec = b.cascade.tank("T1")
    s0 = 100000.0
    s1, t = step_tank(s0, TankInputs(30, 4.0, 0.75, 5000, 5000, 3000), spec)
    d = t["qc_m3"] + t["qu_m3"] + t["rain_m3"] - t["evap_m3"] - t["seep_m3"] - t["release_irr_m3"] \
        - t["release_xfer_m3"] - t["spill_m3"]
    assert abs((s1 - s0) - d) < 1e-6
    assert t["release_irr_m3"] + t["release_xfer_m3"] <= spec.sluice_max_m3_day + 1e-9
    # never below dead storage through release; spill only above capacity
    s1, t = step_tank(spec.dead_storage_m3 + 100, TankInputs(0, 5, 0.75, 0, 6000, 0), spec)
    assert s1 >= spec.dead_storage_m3 - 1e-6 - (t["evap_m3"] + t["seep_m3"])
    s1, t = step_tank(spec.capacity_m3, TankInputs(50, 4, 0.75, 0), spec)
    assert t["spill_m3"] > 0 and abs(s1 - spec.capacity_m3) < 1e-6
    s1, t = step_tank(10000, TankInputs(0, 4, 0.75, 0), spec)
    assert t["spill_m3"] == 0


def test_pro_rata():
    out = allocate_pro_rata(100, {"a": 150, "b": 50})
    assert abs(sum(out.values()) - 100) < 1e-9 and abs(out["a"] - 75) < 1e-9
    assert allocate_pro_rata(500, {"a": 150})["a"] == 150


def test_rainfall_reproducible_and_means():
    b = bundle()
    r1 = rf.generate_rain(b.climate, b.cal.start_date, 200, np.random.default_rng(3))
    r2 = rf.generate_rain(b.climate, b.cal.start_date, 200, np.random.default_rng(3))
    assert np.array_equal(r1, r2)
    from datetime import date
    rng = np.random.default_rng(1)
    r = rf.generate_rain(b.climate, date(2001, 1, 1), 365 * 800, rng)
    days = [date(2001, 1, 1).toordinal() + i for i in range(len(r))]
    months = np.array([date.fromordinal(d).month for d in days])
    for m, mc in b.climate.months.items():
        mean = r[months == m].sum() / 800
        assert abs(mean - mc.rain_mm) / mc.rain_mm < 0.10, (m, mean, mc.rain_mm)


def test_kc_and_paddy_gir_range():
    b = bundle("s2_dry_yala")
    c = b.crops["paddy_105"]
    assert cm.kc_on_day(c, 0) == 1.05 and cm.kc_on_day(c, 30) == 1.20 and cm.kc_on_day(c, 104) == 0.90
    peff = cm.expected_peff_by_month(b.climate)
    from tankmas.domain.ontology import CropPlan, CropPlanItem
    plan = CropPlan(fo_id="x", season_id="y", items=[CropPlanItem(crop_id="paddy_105", area_ha=1, start_day=0)])
    gir = cm.plan_demand_m3(plan, b.crops, b.climate, b.cal, 0.65, peff)
    assert 11000 <= gir <= 19000, gir
    assert cm.yield_ratio(1.0, 1.1) == 1.0 and cm.yield_ratio(0.0, 1.1) == 0.0
