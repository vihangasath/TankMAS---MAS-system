"""Run loading for the dashboard (reads runs/<id>/* — the dashboard never imports agent code)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from ..config import PROJECT_ROOT

RUNS = PROJECT_ROOT / "runs"


@dataclass
class Run:
    path: Path
    metrics: dict
    config: dict
    world: pd.DataFrame
    fo: pd.DataFrame
    rain: pd.DataFrame
    items: pd.DataFrame
    messages: pd.DataFrame
    blackboard: list[dict]
    agreements: dict

    @property
    def meta(self) -> dict:
        return self.metrics["meta"]

    @property
    def tanks(self) -> list[dict]:
        return self.config["cascade"]["tanks"]

    @property
    def fos(self) -> list[dict]:
        return self.config["cascade"]["fos"]

    @property
    def s0(self) -> int:
        return self.meta["season_start_tick"]

    @property
    def n_ticks(self) -> int:
        return int(self.world.tick.max()) + 1

    def tank_name(self, tid: str) -> str:
        return next((t["name"] for t in self.tanks if t["id"] == tid), tid)


def list_runs() -> list[Path]:
    return sorted(p.parent for p in RUNS.glob("**/metrics.json"))


def label(p: Path) -> str:
    return str(p.relative_to(RUNS)).replace("/runs/", " › ")


def load_run(path: str) -> Run:
    p = Path(path)
    msgs = [json.loads(line) for line in (p / "messages.jsonl").read_text().splitlines() if line]
    mdf = pd.DataFrame(msgs)
    if len(mdf):
        mdf["receivers_txt"] = mdf["receivers_resolved"].map(lambda r: ", ".join(r) if len(r) < 4 else f"{len(r)} agents")
        mdf["summary"] = mdf["content"].map(lambda c: json.dumps(c, default=str)[:140])
    bb = [json.loads(line) for line in (p / "blackboard.jsonl").read_text().splitlines() if line]
    items = pd.read_parquet(p / "field_items.parquet") if (p / "field_items.parquet").exists() else pd.DataFrame()
    return Run(
        p, json.loads((p / "metrics.json").read_text()), yaml.safe_load((p / "config_resolved.yaml").read_text()),
        pd.read_parquet(p / "world_daily.parquet"), pd.read_parquet(p / "fo_daily.parquet"),
        pd.read_parquet(p / "rain.parquet"), items, mdf, bb, json.loads((p / "agreements.json").read_text()),
    )


def kpis(m: dict) -> dict:
    return {k: m[k] for k in ("net_income_rs", "cultivated_ha", "failure_ha", "jain_equity", "spill_loss_pct",
                              "water_productivity_rs_m3", "reserve_violation_days_season", "bund_risk_tank_days",
                              "head_tail_gap")}
