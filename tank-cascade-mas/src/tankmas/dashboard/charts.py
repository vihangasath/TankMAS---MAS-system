"""Plotly chart builders — AgroTech Behance style with Light & Dark mode support."""
from __future__ import annotations

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .data import Run

# Behance AgroTech x Sri Lankan Rural Palette
FOREST = "#0D3318"
LIME = "#8CE06C"
PADDY = "#2E8B47"
OLIVE = "#7A9228"
ORANGE = "#F59C1A"
WEWA = "#1B6B93"
TERRACOTTA = "#D6453A"
LOTUS = "#7D4BB8"
SAND = "#94A396"
INK = "#142419"
GRID = "#E6EAE0"

# Dark mode equivalents
DARK_INK = "#EDF4EE"
DARK_GRID = "#263B2C"
DARK_PADDY = "#6CD958"
DARK_WEWA = "#53B5E0"

# Backwards-compatible aliases
TEAL = PADDY
BLUE = WEWA
AMBER = ORANGE
RED = TERRACOTTA
SLATE = SAND

STRATEGY_COLORS = {
    "uncoordinated": SAND,
    "mas": PADDY,
    "mas-nocnp": ORANGE,
    "mas-nowarn": LOTUS,
}

STRATEGY_NAMES = {
    "uncoordinated": "No coordination",
    "mas": "Smart coordination (MAS)",
    "mas-nocnp": "No water bidding (no CNP)",
    "mas-nowarn": "No storm warnings",
}

PROTOCOL_COLORS = {
    "state-publish": "#94A396",
    "kanna-planning": PADDY,
    "rotation-issue": WEWA,
    "contract-net-transfer": ORANGE,
    "spill-warning": TERRACOTTA,
    "drought": "#B8650B",
    "presence": LOTUS,
}


def _palette(dark: bool) -> dict[str, str]:
    if dark:
        return {
            "ink": DARK_INK,
            "grid": DARK_GRID,
            "paddy": DARK_PADDY,
            "wewa": DARK_WEWA,
            "hover_bg": "#15261A",
            "hover_border": "#395541",
            "template": "plotly_dark",
            "slider_bg": "#1A2E20",
            "slider_active": DARK_PADDY,
            "btn_bg": "#192C1E",
            "btn_border": "#395541",
            "lifeline": "#395541",
            "ann_bg": "rgba(19, 34, 23, 0.92)",
        }
    return {
        "ink": INK,
        "grid": GRID,
        "paddy": PADDY,
        "wewa": WEWA,
        "hover_bg": "#FFFFFF",
        "hover_border": "#D8DFD1",
        "template": "plotly_white",
        "slider_bg": "#EDF1E8",
        "slider_active": FOREST,
        "btn_bg": "#FFFFFF",
        "btn_border": "#D8DFD1",
        "lifeline": "#D0D8CB",
        "ann_bg": "rgba(255, 255, 255, 0.9)",
    }


def _style(fig: go.Figure, h: int = 360, dark: bool = False) -> go.Figure:
    pal = _palette(dark)
    fig.update_layout(
        height=h,
        template=pal["template"],
        font=dict(family="Inter, system-ui, -apple-system, sans-serif", size=12, color=pal["ink"]),
        margin=dict(l=8, r=8, t=36, b=8),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor=pal["hover_bg"], bordercolor=pal["hover_border"], font=dict(color=pal["ink"], size=12)),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=pal["grid"], tickfont=dict(color=pal["ink"]))
    fig.update_yaxes(gridcolor=pal["grid"], gridwidth=1, griddash="dot", zeroline=False, tickfont=dict(color=pal["ink"]))
    return fig


def layout_positions(run: Run) -> dict[str, tuple[float, float]]:
    g = nx.DiGraph()
    for t in run.tanks:
        g.add_node(t["id"])
        if t["downstream_id"]:
            g.add_edge(t["id"], t["downstream_id"])
    depth: dict[str, int] = {}
    for n in nx.topological_sort(g):
        depth[n] = max([depth[p] + 1 for p in g.predecessors(n)], default=0)
    cols: dict[int, list[str]] = {}
    for n, d in depth.items():
        cols.setdefault(d, []).append(n)
    pos: dict[str, tuple[float, float]] = {}
    for d, ns in cols.items():
        ns = sorted(ns)
        for i, n in enumerate(ns):
            pos[n] = (d * 2.2, (len(ns) - 1) / 2 * 1.7 - i * 1.7)
    return pos


def _tank_offline_windows(run: Run) -> dict[str, list[tuple[int, int]]]:
    alerts = sorted(run.metrics.get("alerts", []), key=lambda a: a["tick"])
    open_down: dict[str, int] = {}
    windows: dict[str, list[tuple[int, int]]] = {}
    end_tick = run.n_ticks + 1
    for a in alerts:
        src = str(a.get("source", ""))
        if not src.startswith("tank:"):
            continue
        tid = src.split(":", 1)[1]
        if a["kind"] == "AGENT_DOWN":
            open_down.setdefault(tid, int(a["tick"]))
        elif a["kind"] == "AGENT_UP" and tid in open_down:
            windows.setdefault(tid, []).append((open_down.pop(tid), int(a["tick"])))
    for tid, dt in open_down.items():
        windows.setdefault(tid, []).append((dt, end_tick))
    return windows


def cascade_map(run: Run, dark: bool = False) -> go.Figure:
    pal = _palette(dark)
    pos = layout_positions(run)
    w = run.world
    ticks = sorted(w.tick.unique())
    ids = [t["id"] for t in run.tanks]
    cap = {t["id"]: t["capacity_m3"] for t in run.tanks}
    links = [(t["id"], t["downstream_id"]) for t in run.tanks if t["downstream_id"]]
    byt = {k: v.set_index("tick") for k, v in w.groupby("tank_id")}
    smax = max(cap.values())
    offline_win = _tank_offline_windows(run)
    day_dates = {int(t): str(d) for t, d in w[["tick", "date"]].drop_duplicates().itertuples(index=False)}

    def is_offline(tid: str, t: int) -> bool:
        return any(lo <= t < hi for lo, hi in offline_win.get(tid, []))

    def frame(t: int) -> list[go.Scatter]:
        traces: list[go.Scatter] = []
        for a, b in links:
            r = byt[a].loc[t]
            flow = float(r.spill_m3 + r.return_flow_m3 + r.transfer_out_m3 + r.controlled_out_m3)
            mx = (pos[a][0] + pos[b][0]) / 2
            my = (pos[a][1] + pos[b][1]) / 2
            traces.append(go.Scatter(
                x=[pos[a][0], mx, pos[b][0]],
                y=[pos[a][1], my, pos[b][1]],
                mode="lines",
                line=dict(
                    width=2.5 + min(12.0, flow / 3000.0),
                    color="rgba(83,181,224,0.78)" if (flow > 0 and dark) else (
                        "rgba(27,107,147,0.72)" if flow > 0 else pal["grid"]
                    ),
                ),
                hovertext=f"{run.tank_name(a)} → {run.tank_name(b)}<br>Flow today: {flow:,.0f} m³"
                if flow > 0 else f"{run.tank_name(a)} → {run.tank_name(b)}<br>No downstream flow",
                hoverinfo="text",
                showlegend=False,
            ))

        frac = [float(byt[i].loc[t].storage_end_m3 / cap[i]) for i in ids]
        txt, labels, rings = [], [], []
        for i, f in zip(ids, frac, strict=True):
            r = byt[i].loc[t]
            off = is_offline(i, t)
            if r.spill_m3 > 0:
                status, ring = "Overflowing", TERRACOTTA
            elif off:
                status, ring = "Agent offline (default schedule)", "#E5E7EB" if dark else "#1F2937"
            elif r.storage_end_m3 < r.dead_m3 + r.reserve_m3:
                status, ring = "Below safe reserve", ORANGE
            else:
                status, ring = "Healthy", "#395541" if dark else "#FFFFFF"
            rings.append(ring)
            tag = " [OFFLINE]" if off else (" [SPILL]" if r.spill_m3 > 0 else "")
            labels.append(f"<b>{run.tank_name(i)}</b>{tag}<br>{f:.0%} full")
            txt.append(
                f"<b>{run.tank_name(i)}</b> ({i}) · {status}<br>"
                f"Storage: {r.storage_end_m3:,.0f} / {cap[i]:,.0f} m³ ({f:.0%})<br>"
                f"Rain: {r.rain_mm:.1f} mm · Spill: {r.spill_m3:,.0f} m³<br>"
                f"Irrigation: {r.release_irr_m3:,.0f} m³ · Transfer out: {r.transfer_out_m3:,.0f} m³"
            )

        traces.append(go.Scatter(
            x=[pos[i][0] for i in ids],
            y=[pos[i][1] for i in ids],
            mode="markers+text",
            textposition="bottom center",
            text=labels,
            textfont=dict(size=12, color=pal["ink"]),
            hovertext=txt,
            hoverinfo="text",
            showlegend=False,
            marker=dict(
                size=[32 + 42 * (cap[i] / smax) ** 0.5 for i in ids],
                color=frac,
                cmin=0,
                cmax=1,
                colorscale=[[0.0, "#F9E0A2"], [0.35, "#8ECAE6"], [0.75, WEWA], [1.0, FOREST]],
                line=dict(width=4, color=rings),
                colorbar=dict(
                    title=dict(text="Storage", font=dict(size=12, color=pal["ink"])),
                    thickness=11,
                    len=0.65,
                    tickformat=".0%",
                    tickfont=dict(color=pal["ink"]),
                    outlinecolor=pal["grid"],
                    outlinewidth=1,
                ),
            ),
        ))
        return traces

    t0 = int(run.s0) if int(run.s0) in ticks else int(ticks[0])
    active_idx = ticks.index(t0)
    fig = go.Figure(
        data=frame(t0),
        frames=[
            go.Frame(
                data=frame(t),
                name=str(t),
                layout=dict(title_text=f"<b>{day_dates.get(int(t), '')}</b> · Season day {int(t) - run.s0}"),
            )
            for t in ticks
        ],
    )
    steps = [
        dict(method="animate", label=str(int(t) - run.s0),
             args=[[str(t)], dict(mode="immediate", frame=dict(duration=0, redraw=True))])
        for t in ticks
    ]
    fig.update_layout(
        title_text=f"<b>{day_dates.get(t0, '')}</b> · Season day {t0 - run.s0}",
        sliders=[dict(active=active_idx, steps=steps,
                      currentvalue=dict(prefix="Season day: ", font=dict(color=pal["ink"])),
                      font=dict(color=pal["ink"]),
                      pad=dict(t=26), bgcolor=pal["slider_bg"], activebgcolor=pal["slider_active"],
                      bordercolor=pal["btn_border"])],
        updatemenus=[dict(
            type="buttons", direction="left", x=0.0, y=1.08, xanchor="left", yanchor="bottom",
            bgcolor=pal["btn_bg"], bordercolor=pal["btn_border"], font=dict(color=pal["ink"], size=12),
            buttons=[
                dict(label="▶ Play season", method="animate",
                     args=[None, dict(frame=dict(duration=75, redraw=True), fromcurrent=True)]),
                dict(label="⏸ Pause", method="animate",
                     args=[[None], dict(mode="immediate", frame=dict(duration=0))]),
            ],
        )],
        xaxis=dict(visible=False, range=[-0.9, max(p[0] for p in pos.values()) + 0.9]),
        yaxis=dict(visible=False, scaleanchor=None,
                   range=[min(p[1] for p in pos.values()) - 1.35, max(p[1] for p in pos.values()) + 1.2]),
    )
    return _style(fig, 500, dark=dark)


def tank_condition_chart(run: Run, tid: str, dark: bool = False) -> go.Figure:
    d = run.world[run.world.tank_id == tid].copy()
    x = (d.tick - run.s0).tolist()
    pct = (100.0 * d.storage_end_m3 / d.capacity_m3).tolist()
    safe_pct = float(100.0 * (d.dead_m3.iloc[0] + d.reserve_m3.iloc[0]) / d.capacity_m3.iloc[0])

    split_idx = max(1, len(x) * 2 // 3)
    x_a, y_a = x[: split_idx + 1], pct[: split_idx + 1]
    x_b, y_b = x[split_idx:], pct[split_idx:]
    stroke = DARK_PADDY if dark else "#68C84A"

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=x_a, y=y_a, mode="lines", name="Storage %",
        line=dict(color=stroke, width=2.5, shape="spline"),
        fill="tozeroy", fillcolor="rgba(140, 224, 108, 0.18)",
    ))
    fig.add_trace(go.Scatter(
        x=x_b, y=y_b, mode="lines", name="Late season",
        line=dict(color=stroke, width=2.2, dash="dot", shape="spline"),
        fill="tozeroy", fillcolor="rgba(140, 224, 108, 0.08)",
        showlegend=False,
    ))
    fig.add_hline(y=safe_pct, line=dict(color=ORANGE, dash="dash", width=1.4),
                  annotation_text=f"Safe reserve ({safe_pct:.0f}%)",
                  annotation_font=dict(size=10, color="#FBBF49" if dark else "#8A4804"))
    fig.add_vline(x=x[split_idx], line=dict(color=stroke, width=1.6))
    fig.update_yaxes(range=[0, 105], ticksuffix="%", dtick=25)
    fig.update_xaxes(title_text="Season day")
    fig.update_layout(showlegend=False, hovermode="x unified", margin=dict(l=6, r=6, t=12, b=6))
    return _style(fig, 220, dark=dark)


def rainfall_area_chart(run: Run, dark: bool = False) -> go.Figure:
    r = run.rain[run.rain.tick < run.n_ticks].copy()
    x = r.tick - run.s0
    roll = r.rain_mm.rolling(7, min_periods=1).mean()
    peak_start = int(r.rain_mm.rolling(14, min_periods=1).sum().idxmax())
    lo = max(0, peak_start - 14)
    line_c = DARK_PADDY if dark else "#49B63B"

    fig = go.Figure()
    fig.add_trace(go.Bar(x=x, y=r.rain_mm, name="Daily rain (mm)", marker_color="rgba(140, 224, 108, 0.35)"))
    fig.add_trace(go.Scatter(
        x=x, y=roll, name="7-day trend", mode="lines",
        line=dict(color=line_c, width=2.4, shape="spline"),
        fill="tozeroy", fillcolor="rgba(140, 224, 108, 0.14)",
    ))
    if len(x) > 14:
        fig.add_vrect(x0=int(x.iloc[lo]), x1=int(x.iloc[min(len(x) - 1, peak_start)]),
                      fillcolor="rgba(140, 224, 108, 0.16)", line_width=0)
    fig.update_layout(hovermode="x unified", legend=dict(orientation="h", y=1.15))
    fig.update_xaxes(title_text="Season day")
    fig.update_yaxes(title_text="mm")
    return _style(fig, 260, dark=dark)


def tank_chart(run: Run, tid: str, dark: bool = False) -> go.Figure:
    pal = _palette(dark)
    d = run.world[run.world.tank_id == tid]
    x = d.tick - run.s0
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, row_heights=[0.62, 0.38],
        vertical_spacing=0.07, specs=[[{"secondary_y": True}], [{}]],
    )
    fig.add_trace(go.Scatter(
        x=x, y=d.storage_end_m3, name="Storage (m³)",
        line=dict(color=pal["wewa"], width=2.8, shape="spline"),
        fill="tozeroy", fillcolor="rgba(83,181,224,0.14)" if dark else "rgba(27,107,147,0.12)",
    ), 1, 1)
    fig.add_trace(go.Scatter(
        x=x, y=d.dead_m3 + d.reserve_m3, name="Safe minimum (dead + reserve)",
        line=dict(color=ORANGE, dash="dash", width=2),
    ), 1, 1)
    fig.add_trace(go.Scatter(
        x=x, y=d.capacity_m3, name="Full capacity",
        line=dict(color=SAND, dash="dot", width=1.6),
    ), 1, 1)
    fig.add_trace(go.Bar(
        x=x, y=d.rain_mm, name="Rain (mm)",
        marker_color="rgba(140,224,108,0.55)",
    ), 1, 1, secondary_y=True)
    for col, name, color in [
        ("release_irr_m3", "Irrigation to farms", pal["paddy"]),
        ("release_xfer_m3", "Transfer / pre-release", pal["wewa"]),
        ("spill_m3", "Overflow spill", TERRACOTTA),
        ("inflow_up_m3", "Upstream inflow", OLIVE),
    ]:
        fig.add_trace(go.Bar(x=x, y=d[col], name=name, marker_color=color), 2, 1)
    fig.update_layout(barmode="stack", hovermode="x unified", legend=dict(orientation="h", y=1.13))
    fig.update_yaxes(title_text="Volume (m³)", row=1, col=1, secondary_y=False)
    fig.update_yaxes(title_text="Rain (mm)", showgrid=False, secondary_y=True, row=1, col=1,
                     range=[max(10.0, float(d.rain_mm.max())) * 3, 0])
    fig.update_yaxes(title_text="Flow (m³)", row=2, col=1)
    fig.update_xaxes(title_text="Season day", row=2, col=1)
    return _style(fig, 520, dark=dark)


def fo_chart(run: Run, fid: str, dark: bool = False) -> go.Figure:
    pal = _palette(dark)
    d = run.fo[run.fo.fo_id == fid]
    x = d.tick - run.s0
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(x=x, y=d.need_net_m3, name="Crop need (m³)", marker_color="rgba(148,163,150,0.32)"))
    fig.add_trace(go.Bar(x=x, y=d.used_net_m3, name="Water delivered (m³)", marker_color=pal["paddy"]))
    fig.add_trace(go.Scatter(
        x=x, y=d.rel_et_today.rolling(5, min_periods=1).mean(),
        name="Water satisfaction (5-d avg)",
        line=dict(color=ORANGE, width=2.8, shape="spline"),
    ), secondary_y=True)
    fig.update_layout(barmode="overlay", hovermode="x unified", legend=dict(orientation="h", y=1.14))
    fig.update_yaxes(title_text="m³ / day", secondary_y=False)
    fig.update_yaxes(title_text="ETa / ETc", range=[0, 1.05], secondary_y=True, showgrid=False)
    fig.update_xaxes(title_text="Season day")
    return _style(fig, 350, dark=dark)


def fo_income_chart(run: Run, dark: bool = False) -> go.Figure:
    pal = _palette(dark)
    fo = pd.DataFrame(run.metrics["fo"])
    fo_names = {f["id"]: f["name"] for f in run.fos}
    fo["label"] = fo["fo_id"].map(lambda i: fo_names.get(i, i))
    fig = make_subplots(rows=1, cols=2, subplot_titles=("Yield across command area", "Net profit (Rs)"),
                        horizontal_spacing=0.12)
    fig.add_trace(go.Bar(
        x=fo["label"], y=fo["rel_yield_cmd"], marker_color=pal["paddy"], name="Rel. yield",
        text=[f"{v:.0%}" for v in fo["rel_yield_cmd"]], textposition="outside",
    ), 1, 1)
    fig.add_trace(go.Bar(
        x=fo["label"], y=fo["net_income_rs"],
        marker_color=[pal["wewa"] if v >= 0 else TERRACOTTA for v in fo["net_income_rs"]],
        name="Net profit",
        text=[f"{v / 1e6:.1f}M" if abs(v) >= 1e6 else f"{v / 1e3:.0f}k" for v in fo["net_income_rs"]],
        textposition="outside",
    ), 1, 2)
    fig.update_yaxes(range=[0, 1.15], tickformat=".0%", row=1, col=1)
    fig.update_layout(showlegend=False)
    return _style(fig, 330, dark=dark)


def message_volume(run: Run, dark: bool = False) -> go.Figure:
    m = run.messages
    if not len(m):
        return go.Figure()
    g = m.assign(day=m.tick - run.s0).groupby(["day", "protocol"]).size().reset_index(name="n")
    fig = go.Figure()
    for p, sub in g.groupby("protocol"):
        fig.add_trace(go.Bar(x=sub.day, y=sub.n, name=p, marker_color=PROTOCOL_COLORS.get(str(p), SAND)))
    fig.update_layout(barmode="stack", hovermode="x unified", legend=dict(orientation="h", y=1.16))
    fig.update_xaxes(title_text="Season day (negative = kanna planning)")
    fig.update_yaxes(title_text="Messages")
    return _style(fig, 300, dark=dark)


def sequence_diagram(msgs: pd.DataFrame, dark: bool = False) -> go.Figure:
    pal = _palette(dark)
    parts = list(dict.fromkeys(list(msgs.sender) + [r for rs in msgs.receivers_resolved for r in rs]))
    parts = sorted(parts, key=lambda p: ({"coord": 0, "weather": 1}.get(p, 2 if p.startswith("fo") else 3), p))
    xs = {p: i for i, p in enumerate(parts)}
    n = len(msgs)
    fig = go.Figure()
    for p in parts:
        fig.add_trace(go.Scatter(x=[xs[p]] * 2, y=[0, n + 1], mode="lines",
                                 line=dict(color=pal["lifeline"], dash="dot", width=1.5),
                                 hoverinfo="skip", showlegend=False))
    ann = []
    for i, (_, m) in enumerate(msgs.iterrows(), start=1):
        perf = str(m.performative)
        if perf in ("refuse", "reject-proposal", "failure", "cancel"):
            arrow_c = TERRACOTTA
        elif perf in ("accept-proposal", "confirm", "agree"):
            arrow_c = pal["paddy"]
        elif perf in ("cfp", "request", "query-if"):
            arrow_c = ORANGE
        else:
            arrow_c = pal["wewa"]
        for r in m.receivers_resolved:
            if r not in xs:
                continue
            ann.append(dict(x=xs[r], y=i, ax=xs[m.sender], ay=i, xref="x", yref="y", axref="x", ayref="y",
                            showarrow=True, arrowhead=2, arrowwidth=1.8, arrowcolor=arrow_c, text=""))
        mid = ((xs[m.sender] + xs[m.receivers_resolved[0]]) / 2
               if m.receivers_resolved and m.receivers_resolved[0] in xs else xs[m.sender])
        ann.append(dict(x=mid, y=i - 0.28, xref="x", yref="y", showarrow=False,
                        text=f"<b>{perf}</b> (t{m.tick})", font=dict(size=11, color=pal["ink"]),
                        bgcolor=pal["ann_bg"]))
    fig.update_layout(annotations=ann,
                      xaxis=dict(tickmode="array", tickvals=list(xs.values()), ticktext=parts, side="top"),
                      yaxis=dict(autorange="reversed", visible=False), showlegend=False)
    return _style(fig, max(240, 120 + 40 * n), dark=dark)


def compare_bars(df: pd.DataFrame, metric: str, title: str, colors: dict | None = None, dark: bool = False) -> go.Figure:
    pal = colors or STRATEGY_COLORS
    fig = go.Figure(go.Bar(
        x=[STRATEGY_NAMES.get(s, s) for s in df.strategy],
        y=df[metric],
        marker_color=[pal.get(s, SAND) for s in df.strategy],
        text=[f"{v:,.2f}" if abs(v) < 100 else f"{v:,.0f}" for v in df[metric]],
        textposition="outside",
    ))
    fig.update_layout(title=title, showlegend=False)
    return _style(fig, 310, dark=dark)


def storage_compare(runs: dict[str, Run], tid: str, dark: bool = False) -> go.Figure:
    pal_c = _palette(dark)
    cmap = {**STRATEGY_COLORS, "mas": pal_c["paddy"]}
    fig = go.Figure()
    for st_key, r in runs.items():
        d = r.world[r.world.tank_id == tid]
        is_base = st_key == "uncoordinated"
        fig.add_trace(go.Scatter(
            x=d.tick - r.s0, y=d.storage_end_m3,
            name=STRATEGY_NAMES.get(st_key, st_key),
            line=dict(color=cmap.get(st_key, SAND),
                      width=2.4 if is_base else 3, dash="dash" if is_base else "solid", shape="spline"),
        ))
    r0 = next(iter(runs.values()))
    d0 = r0.world[r0.world.tank_id == tid]
    fig.add_trace(go.Scatter(
        x=d0.tick - r0.s0, y=d0.dead_m3 + d0.reserve_m3, name="Safe minimum (dead + reserve)",
        line=dict(color=TERRACOTTA, dash="dot", width=2),
    ))
    fig.update_layout(hovermode="x unified", legend=dict(orientation="h", y=1.14),
                      xaxis_title="Season day", yaxis_title="Water stored (m³)")
    return _style(fig, 340, dark=dark)


def cumulative_rain(run: Run, dark: bool = False) -> go.Figure:
    return rainfall_area_chart(run, dark=dark)
