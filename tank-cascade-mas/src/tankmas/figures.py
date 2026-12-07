"""Plotly figures for the report (docs/06 §6.5, figures 4–9). HTML always; PNG if kaleido exists."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

PALETTE = {"uncoordinated": "#9aa5b1", "mas": "#0f766e", "mas-nocnp": "#d97706", "mas-nowarn": "#7c3aed"}


def _save(fig: go.Figure, path: Path) -> None:
    fig.update_layout(template="plotly_white", font=dict(family="Inter, system-ui, sans-serif"))
    fig.write_html(path.with_suffix(".html"), include_plotlyjs="cdn")
    try:
        fig.write_image(path.with_suffix(".png"))
    except Exception:
        pass


def make_figures(df: pd.DataFrame, out: Path) -> None:
    fd = out / "figures"
    fd.mkdir(exist_ok=True, parents=True)
    g = df.groupby(["scenario", "strategy"]).mean(numeric_only=True).reset_index()
    for k, title, name in [("net_income_rs", "Net income (Rs)", "fig4a_net_income"),
                           ("cultivated_ha", "Cultivated area (ha)", "fig4b_cultivated"),
                           ("failure_ha", "Crop failure area (ha)", "fig4c_failure")]:
        _save(px.bar(g, x="scenario", y=k, color="strategy", barmode="group", title=title,
                     color_discrete_map=PALETTE), fd / name)
    s2 = g[g.scenario.str.contains("s2")]
    if len(s2):
        m = s2.melt(id_vars="strategy", value_vars=["jain_equity", "head_tail_gap"])
        _save(px.bar(m, x="variable", y="value", color="strategy", barmode="group",
                     title="Equity (S2): Jain index & head–tail gap", color_discrete_map=PALETTE), fd / "fig5_equity")
    s3 = g[g.scenario.str.contains("s3")]
    if len(s3):
        m = s3.melt(id_vars="strategy", value_vars=["total_spill_m3", "bund_risk_tank_days"])
        _save(px.bar(m, x="strategy", y="value", facet_col="variable", color="strategy", title="S3 spill wave: P5 on/off",
                     color_discrete_map=PALETTE).update_yaxes(matches=None), fd / "fig6_spill")
    s4 = df[df.scenario.str.contains("s4|s2")]
    if len(s4):
        r = s4[s4.strategy == "mas"].groupby("scenario").net_income_rs.mean()
        if len(r) == 2:
            drop = 100 * (r.filter(like="s2").iloc[0] - r.filter(like="s4").iloc[0]) / abs(r.filter(like="s2").iloc[0])
            _save(px.bar(x=["Robustness drop (%)"], y=[drop], title="S4: net-income drop vs. no failure (MAS)"),
                  fd / "fig7_robustness")
    mm = df[df.strategy != "uncoordinated"].groupby(["scenario", "strategy"]).messages_total.mean().reset_index()
    _save(px.bar(mm, x="scenario", y="messages_total", color="strategy", barmode="group", title="Messages per run",
                 color_discrete_map=PALETTE), fd / "fig8_messages")
    rr = df[df.strategy == "mas"]
    if len(rr):
        _save(px.histogram(rr, x="negotiation_rounds", color="scenario", title="Negotiation rounds to agreement"),
              fd / "fig8b_rounds")
