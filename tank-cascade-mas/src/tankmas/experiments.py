"""CLI: Monte-Carlo experiment suite + figures + results table (docs/06 §6.4–6.5)."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd
import typer
import yaml

from .config import resolve
from .runner import RUNS_DIR, run_id, run_scenario

app = typer.Typer(add_completion=False, help="Run an experiment suite (scenarios × strategies × seeds).")

KPI = ["net_income_rs", "cultivated_ha", "failure_ha", "water_productivity_rs_m3", "spill_loss_pct",
       "total_spill_m3", "bund_risk_tank_days", "reserve_violation_days_season", "jain_equity",
       "head_tail_gap", "messages_total", "negotiation_rounds", "transfers_m3", "runtime_s"]


def _job(a):
    scen, strat, seed, outdir = a
    out = Path(outdir) / run_id(Path(scen).stem, strat, seed) if outdir else None
    m = run_scenario(scen, strat, seed, out)["metrics"]
    row = {"scenario": Path(scen).stem, "strategy": strat, "seed": seed}
    row.update({k: m.get(k) for k in KPI})
    return row


def run_suite(suite: Path, seeds: int | None = None, workers: int | None = None, save_runs: int = 1) -> Path:
    cfg = yaml.safe_load(open(resolve(suite)))
    n = seeds or cfg.get("seeds", 5)
    out = RUNS_DIR / "experiments" / cfg["name"]
    (out / "figures").mkdir(parents=True, exist_ok=True)
    jobs = []
    for sc in cfg["scenarios"]:
        for st in cfg["strategies"]:
            for seed in range(1, n + 1):
                jobs.append((f"config/scenarios/{sc}.yaml", st, seed, str(out / "runs") if seed <= save_runs else None))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(_job, jobs))
    df = pd.DataFrame(rows)
    df.to_parquet(out / "results.parquet")
    df.to_csv(out / "results.csv", index=False)
    (out / "results.md").write_text(results_markdown(df))
    from .figures import make_figures

    make_figures(df, out)
    return out


def results_markdown(df: pd.DataFrame) -> str:
    from scipy import stats

    lines = ["# Experiment results\n", f"Seeds per cell: {df.seed.nunique()}\n"]
    agg = df.groupby(["scenario", "strategy"])[KPI].agg(["mean", "std"])
    for sc, sub in agg.groupby(level=0):
        lines.append(f"\n## {sc}\n")
        t = pd.DataFrame({k: sub[(k, "mean")].round(2).astype(str) + " ± " + sub[(k, "std")].fillna(0).round(2).astype(str)
                          for k in KPI}).droplevel(0)
        lines.append(t.to_markdown())
    lines.append("\n## Paired comparison MAS vs uncoordinated (Wilcoxon signed-rank, net income)\n")
    for sc, sub in df.groupby("scenario"):
        a = sub[sub.strategy == "mas"].sort_values("seed").net_income_rs.to_numpy()
        b = sub[sub.strategy == "uncoordinated"].sort_values("seed").net_income_rs.to_numpy()
        if len(a) == len(b) and len(a) >= 5 and (a != b).any():
            p = stats.wilcoxon(a, b).pvalue
            lines.append(f"- {sc}: mean Δ = {(a - b).mean():,.0f} Rs, p = {p:.3g}")
        else:
            lines.append(f"- {sc}: mean Δ = {(a - b).mean():,.0f} Rs (need ≥5 seeds for a test)")
    return "\n".join(lines) + "\n"


@app.command()
def main(
    suite: Path = typer.Option("config/experiments/main_suite.yaml"),
    seeds: int = typer.Option(None, help="Seeds per cell (default from suite)"),
    workers: int = typer.Option(None),
) -> None:
    out = run_suite(suite, seeds, workers)
    typer.echo(f"experiment results: {out}")
    typer.echo((out / "results.md").read_text()[:1500])


if __name__ == "__main__":
    app()
