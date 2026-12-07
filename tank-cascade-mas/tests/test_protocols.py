import hashlib
import json

import pandas as pd

from tankmas.config import load_bundle
from tankmas.runner import run_id, run_scenario

from .conftest import sc


def test_world_mass_balance_whole_cascade(runs):
    for scen, strat in [("s3_extreme_rain", "mas"), ("s2_dry_yala", "uncoordinated"), ("s5_new_tank_joins", "mas")]:
        r = runs(scen, strat)
        assert r["metrics"]["mass_balance"]["tank_day_max_abs"] < 1e-6
        w, df = r["world"], pd.DataFrame(r["world"].rows)
        casc = r["bundle"].cascade
        nonout = df[df.tank_id.map(lambda t, c=casc: c.tank(t).downstream_id is not None)]
        departed = (nonout.spill_m3 + nonout.return_flow_m3 + nonout.transfer_out_m3 + nonout.controlled_out_m3).sum()
        remaining = sum(f.volume_m3 for pipe in w.pipe.values() for fl in pipe.values() for f in fl)
        assert abs(departed - nonout.link_loss_m3.sum() - df.qu_m3.sum() - remaining) < 1e-3


def test_bus_determinism(tmp_path):
    h = []
    for i in range(2):
        out = tmp_path / str(i)
        run_scenario(sc("s1_normal_maha"), "mas", 3, out)
        h.append(hashlib.sha256((out / "messages.jsonl").read_bytes()).hexdigest())
    assert h[0] == h[1]
    out = tmp_path / "x"
    run_scenario(sc("s1_normal_maha"), "mas", 4, out)
    assert hashlib.sha256((out / "messages.jsonl").read_bytes()).hexdigest() != h[0]


def test_every_message_logged(tmp_path):
    out = tmp_path / "r"
    r = run_scenario(sc("s1_normal_maha"), "mas", 1, out)
    rows = [json.loads(line) for line in (out / "messages.jsonl").read_text().splitlines()]
    assert len(rows) == r["metrics"]["messages_total"]
    assert all({"tick", "conversation_id", "performative", "protocol"} <= set(x) for x in rows)
    assert run_id("a", "mas", 1) == "a__mas__s1"


def test_kanna_s1_fast_agreement(runs):
    m = runs("s1_normal_maha")["metrics"]
    assert m["negotiation_rounds"] <= 3 and not m["fallback_fos"]
    assert m["cultivated_ha"] > 0


def test_kanna_s2_adapts_and_respects_reserve(runs):
    r = runs("s2_dry_yala")
    ags = r["metrics"]["agreements"]
    adapted = [a for a in ags.values()
               if a["plan"]["extent"] < 1 or any(not i["crop_id"].startswith("paddy") for i in a["plan"]["items"])]
    assert adapted
    for a in ags.values():  # no agreement promises more than the tank's dependable supply (+ pledges)
        st = r["runtime"].brains[f"tank:{a['tank_id']}"]
        assert a["demand_m3"] <= st.base_ds + a["transfer_pledges_in_m3"] + 1.0 or a["fallback"]


def test_kanna_deadlock_falls_back_to_bethma():
    b = load_bundle(sc("s2_dry_yala"))
    b.cascade.initial_storage_frac = {t.id: 0.0 for t in b.cascade.tanks}
    b.scenario.rain_scale = 0.05
    b.scenario.params.max_rounds = 3
    r = run_scenario(None, "mas", 1, bundle=b)
    m = r["metrics"]
    assert m["negotiation_rounds"] == 3 and m["fallback_fos"]
    assert all(a["plan"]["extent"] <= 1.0 for a in m["agreements"].values())


def test_contract_net_transfer_accounting():
    b = load_bundle(sc("s2_dry_yala"))
    b.cascade.initial_storage_frac.update({"T1": 0.95, "T2": 0.95, "T3": 0.95, "T4": 0.95, "T5": 0.05})
    r = run_scenario(None, "mas", 1, bundle=b)
    m, w = r["metrics"], r["world"]
    assert m["transfers"], "a deficit tail tank should receive transfers"
    df = pd.DataFrame(w.rows)
    t5_in = df[df.tank_id == "T5"].transfer_in_m3.sum()
    sent = sum(t["net_m3"] for t in m["transfers"] if t["arrival_day"] <= w.n_ticks - 1)
    assert abs(t5_in - sent) / max(sent, 1) < 0.02            # net = offer·(1-loss)^links
    for t in m["transfers"]:
        hops = len(r["bundle"].cascade.path(t["from_tank"], t["to_tank"])) - 1
        assert abs(t["net_m3"] - t["volume_m3"] * 0.9**hops) < 1e-6
        assert t["arrival_day"] == t["release_day"] + hops  # Σ lags (1 day per link)
    pledged = {k: v for k, v in r["runtime"].brains["tank:T3"].pledges_out.items()}
    assert all(v >= 0 for v in pledged.values())              # never over-pledged


def test_spill_warning_precedes_wave_and_helps():
    on = run_scenario(sc("s3_extreme_rain"), "mas", 1)
    off = run_scenario(sc("s3_extreme_rain"), "mas-nowarn", 1)
    msgs = on["runtime"].bus.history
    warns = [m for m in msgs if m.protocol == "spill-warning" and m.content.get("kind") == "SPILL_RISK"]
    assert warns
    df = pd.DataFrame(on["world"].rows)
    first_t5_spill = df[(df.tank_id == "T5") & (df.spill_m3 > 0)].tick.min()
    t5_warn = [m for m in warns if m.sender == "tank:T4" or m.sender == "tank:T3"]
    assert min(m.tick for m in warns) < df[df.rain_mm > 50].tick.min() + 1
    assert not t5_warn or min(m.tick for m in t5_warn) <= first_t5_spill
    assert on["metrics"]["pre_release_m3"] > 0
    assert on["metrics"]["total_spill_m3"] < off["metrics"]["total_spill_m3"]
    assert on["metrics"]["bund_risk_tank_days"] <= off["metrics"]["bund_risk_tank_days"]


def test_drought_mode_reduces_demand(runs):
    r = runs("s2_dry_yala")
    assert r["metrics"]["drought_rounds"] >= 1
    assert any(a["kind"] == "DROUGHT" for a in r["metrics"]["alerts"])
    assert any(fo["scale_applied"] < 1.0 for fo in r["metrics"]["fo_stats"].values()) \
        or any(m.content.get("scale", 1) < 1 for m in r["runtime"].bus.history if m.protocol == "drought")


def test_presence_failure_and_rejoin(runs):
    r = runs("s4_agent_failure")
    m = r["metrics"]
    assert [e["source"] for e in m["agent_down_events"]] == ["tank:T3"]
    assert [e["source"] for e in m["agent_up_events"]] == ["tank:T3"]
    assert m["agent_down_events"][0]["tick"] < m["agent_up_events"][0]["tick"]
    assert m["meta"]["end_tick"] == r["world"].tick  # season completed
    df = pd.DataFrame(r["world"].rows)
    gap = df[(df.tank_id == "T3") & (df.tick.between(60, 66))].release_irr_m3.sum()
    assert gap > 0  # default schedule kept the sluice working while the agent was down


def test_new_tank_joins(runs):
    r = runs("s5_new_tank_joins")
    d = r["runtime"].brains["coord"].bb.directory
    assert "tank:T6" in d and "fo:FO6" in d
    assert "FO6" in r["metrics"]["agreements"]


def test_ablation_flags_change_message_mix(runs):
    full, nocnp = runs("s2_dry_yala"), runs("s2_dry_yala", "mas-nocnp")
    assert nocnp["metrics"]["messages_by_protocol"].get("contract-net-transfer", 0) == 0
    assert full["metrics"]["messages_by_protocol"]["contract-net-transfer"] > 0


def test_mas_beats_uncoordinated_in_scarcity(runs):
    assert runs("s2_dry_yala")["metrics"]["net_income_rs"] > runs("s2_dry_yala", "uncoordinated")["metrics"]["net_income_rs"]
