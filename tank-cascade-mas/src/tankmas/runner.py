"""Run one scenario with one strategy and write all outputs (docs/05 §5.6)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import yaml

from .agents.inproc.runtime import STRATEGY_FLAGS, InProcRuntime
from .baselines.uncoordinated import run_uncoordinated
from .config import PROJECT_ROOT, load_bundle
from .metrics.metrics import compute_metrics, mass_balance_errors

STRATEGIES = ["uncoordinated", *STRATEGY_FLAGS]
RUNS_DIR = PROJECT_ROOT / "runs"


def run_id(scenario_id: str, strategy: str, seed: int) -> str:
    return f"{scenario_id}__{strategy}__s{seed}"


def run_scenario(scenario_path, strategy: str = "mas", seed: int = 1, out_dir: Path | None = None,
                 progress=None, bundle=None) -> dict:
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}; choose from {STRATEGIES}")
    b = bundle or load_bundle(scenario_path)
    t0 = time.time()
    rt = None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    if strategy == "uncoordinated":
        w = run_uncoordinated(b, seed, progress)
        counts, extra = {}, {}
    else:
        rt = InProcRuntime(b, seed, strategy, out_dir / "messages.jsonl" if out_dir else None, progress)
        w = rt.run()
        coord = rt.brains["coord"]
        counts = dict(rt.bus.counts)
        alerts = coord.bb.alerts
        extra = {
            **coord.stats, "alerts": alerts,
            "agent_down_events": [a for a in alerts if a["kind"] == "AGENT_DOWN"],
            "agent_up_events": [a for a in alerts if a["kind"] == "AGENT_UP"],
            "transfers": coord.bb.transfers,
            "tank_stats": {a.split(":")[1]: br.snapshot() for a, br in rt.brains.items() if a.startswith("tank:")},
            "fo_stats": {a.split(":")[1]: br.snapshot() for a, br in rt.brains.items() if a.startswith("fo:")},
            "agreements": coord.bb.agreements,
        }
    metrics = compute_metrics(w, b, counts, extra)
    metrics["runtime_s"] = time.time() - t0
    metrics["mass_balance"] = mass_balance_errors(w)
    metrics["meta"] = {"scenario": b.scenario.id, "strategy": strategy, "seed": seed, "outlook": w.outlook,
                       "season": b.cal.season_id, "start_date": str(b.cal.start_date),
                       "season_start_tick": b.cal.season_start_tick, "end_tick": b.cal.end_tick}
    if out_dir:
        _write(out_dir, b, w, rt, metrics, strategy, seed)
    return {"metrics": metrics, "world": w, "runtime": rt, "bundle": b}


def _write(out: Path, b, w, rt, metrics, strategy, seed) -> None:
    cfg = {"scenario": b.scenario.model_dump(), "strategy": strategy, "seed": seed,
           "cascade": b.cascade.model_dump(), "founding_ids": b.founding_ids}
    (out / "config_resolved.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
    pd.DataFrame(w.rows).to_parquet(out / "world_daily.parquet")
    pd.DataFrame(w.fo_rows).to_parquet(out / "fo_daily.parquet")
    pd.DataFrame({"tick": range(len(w.rain)), "rain_mm": w.rain}).to_parquet(out / "rain.parquet")
    items = [{"fo_id": f.fo_id, "idx": i, **{k: getattr(it, k) for k in (
        "crop_id", "area_ha", "max_area_ha", "start_tick", "abandoned", "abandon_tick", "rel_yield")}}
        for f in w.fields.values() for i, it in enumerate(f.items)]
    pd.DataFrame(items).to_parquet(out / "field_items.parquet") if items else None
    if rt:
        rt.dump_blackboard(out / "blackboard.jsonl")
        (out / "agreements.json").write_text(json.dumps(rt.agreements(), indent=1))
    else:
        (out / "messages.jsonl").write_text("")
        (out / "blackboard.jsonl").write_text("")
        (out / "agreements.json").write_text("{}")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=1, default=float))
