"""CLI: single run.  python -m tankmas.run --scenario ... --strategy mas --seed 1"""
from __future__ import annotations

from pathlib import Path

import typer

from .runner import RUNS_DIR, STRATEGIES, run_id, run_scenario

app = typer.Typer(add_completion=False, help="Run one TankMAS simulation.")


@app.command()
def main(
    scenario: Path = typer.Option("config/scenarios/s1_normal_maha.yaml", help="Scenario YAML"),
    strategy: str = typer.Option("mas", help=f"One of {STRATEGIES}"),
    transport: str = typer.Option("inproc", help="inproc (default). 'spade' is not implemented yet."),
    seed: int = typer.Option(1),
    out: Path = typer.Option(None, help="Output dir (default runs/<scenario>__<strategy>__s<seed>)"),
) -> None:
    if transport != "inproc":
        typer.echo("Only --transport inproc is implemented (see docs/DECISIONS.md D1).", err=True)
        raise typer.Exit(2)
    from .config import load_bundle

    b = load_bundle(scenario)
    out = out or RUNS_DIR / run_id(b.scenario.id, strategy, seed)
    res = run_scenario(scenario, strategy, seed, out, bundle=b)
    m = res["metrics"]
    typer.echo(f"run: {out}")
    typer.echo(
        f"net income Rs {m['net_income_rs']:,.0f} | cultivated {m['cultivated_ha']:.1f} ha | "
        f"failure {m['failure_ha']:.1f} ha | Jain {m['jain_equity']:.3f} | "
        f"spill {m['spill_loss_pct']:.1f}% | msgs {m.get('messages_total', 0)} | {m['runtime_s']:.1f}s"
    )


if __name__ == "__main__":
    app()
