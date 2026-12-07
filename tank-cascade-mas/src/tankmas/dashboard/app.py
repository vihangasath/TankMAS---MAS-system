"""TankMAS dashboard — Behance AgroTech web app layout adapted for Sri Lankan Tank Cascades."""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tankmas.dashboard import charts  # noqa: E402
from tankmas.dashboard.data import RUNS, Run, load_run  # noqa: E402
from tankmas.runner import run_id, run_scenario  # noqa: E402

LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="TankMAS logo" '
    'width="40" height="40" viewBox="0 0 44 44" fill="none">'
    '<rect width="44" height="44" rx="12" fill="#8CE06C"/>'
    '<circle cx="22" cy="24" r="9.5" stroke="#0D3318" stroke-width="3.2"/>'
    '<path d="M22 14.5C22 10.5 25.5 8 28.5 8.5C28 11.5 25.5 14 22 14.5Z" fill="#0D3318"/>'
    '<path d="M16 24.5C18 23 20 23 22 24.5C24 26 26 26 28 24.5" '
    'stroke="#0D3318" stroke-width="2.2" stroke-linecap="round"/>'
    "</svg>"
)

SPARKLE_SVG = (
    '<svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" '
    'stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z"/>'
    '<path d="M5 19l1-2.5L8.5 15.5 6 14.5 5 12l-1 2.5L1.5 15.5 4 16.5 5 19z"/>'
    "</svg>"
)

st.set_page_config(
    page_title="TankMAS · Village Tank Cascade Dashboard",
    page_icon=LOGO_SVG,
    layout="wide",
    initial_sidebar_state="expanded",
)

# Initialize shared navigation & theme state
st.session_state.setdefault("dark_mode", False)
st.session_state.setdefault("nav_view", "Summary")
st.session_state.setdefault("tech_view", "Agent messages")

SCENARIO_DIR = Path(__file__).resolve().parents[3] / "config" / "scenarios"

SITUATIONS = {
    "s1_normal_maha": (
        "🌧️ Normal rainy season (Maha)",
        "Typical North-East monsoon rains keep village tanks well supplied.",
    ),
    "s2_dry_yala": (
        "☀️ Dry season scarcity (Yala)",
        "Low rainfall forces crop switching, bethma land sharing, and water transfers.",
    ),
    "s3_extreme_rain": (
        "⛈️ Extreme monsoon storm",
        "A 320 mm storm hits in 3 days; early warnings help downstream tanks pre-release.",
    ),
    "s4_agent_failure": (
        "⚠️ Tank control goes offline",
        "Dry Yala season where Meda Wewa's control agent fails for 20 days and rejoins.",
    ),
    "s5_new_tank_joins": (
        "➕ Restored tank joins cascade",
        "Restored Gal Wewa (T6) connects upstream of Pahala Wewa at season start.",
    ),
}

APPROACHES = {
    "mas": "Smart coordination (MAS)",
    "uncoordinated": "No coordination (alone)",
}

VARIANTS = {
    "mas": "Full smart coordination (all protocols)",
    "mas-nocnp": "Without water bidding (Contract-Net off)",
    "mas-nowarn": "Without storm early warnings (P5 off)",
    "uncoordinated": "No coordination (alone)",
}

PAGES = ["Summary", "Water map", "Tanks", "Farmer groups", "Compare", "Technical"]
NAV_LABELS = {
    "Summary": "📊  Overview",
    "Water map": "🗺️  Water Map",
    "Tanks": "🏞️  Village Tanks",
    "Farmer groups": "🌾  Farmer Groups",
    "Compare": "⚖️  Compare",
    "Technical": "⚙️  Technical",
}

CROP_LABELS = {
    "paddy_105": "🌾 Paddy (105 d)",
    "paddy_90": "🌾 Paddy (90 d)",
    "green_gram": "🌱 Green gram",
    "cowpea": "🫘 Cowpea",
    "big_onion": "🧅 Big onion",
}

OUTLOOK_LABELS = {
    "BELOW": "Below-normal outlook",
    "NORMAL": "Normal outlook",
    "ABOVE": "Above-normal outlook",
}

ALERT_TEXT = {
    "FLOOD": ("bad", "🚨", "Flood watch declared across cascade", "High"),
    "DROUGHT": ("warn", "☀️", "Drought mode — bethma adjustment", "High"),
    "SPILL_RISK": ("warn", "🌊", "Upstream spill risk warning", "Medium"),
    "SPILL": ("bad", "⚠️", "Uncontrolled spillway overflow", "High"),
    "AGENT_DOWN": ("bad", "🔌", "Tank control agent offline", "High"),
    "AGENT_UP": ("ok", "✅", "Tank control agent reconnected", "Low"),
}

METRIC_LABELS = {
    "net_income_rs": "Total farmer net profit (Rs)",
    "cultivated_ha": "Cultivated farmland (ha)",
    "failure_ha": "Failed crop area (ha)",
    "jain_equity": "Fairness across villages (Jain index)",
    "head_tail_gap": "Head-to-tail yield gap",
    "total_spill_m3": "Uncontrolled overflow spill (m³)",
    "bund_risk_tank_days": "Bund flood-risk tank-days",
    "messages_total": "Agent messages exchanged",
    "water_productivity_rs_m3": "Water productivity (Rs / m³)",
}

TANK_COLORS = ["#32A846", "#2B8CBE", "#D97724", "#7D4BB8", "#C94A38", "#0D8A72"]


def _goto(view: str) -> None:
    st.session_state["nav_view"] = view


def _goto_tech(sub: str) -> None:
    st.session_state["nav_view"] = "Technical"
    st.session_state["tech_view"] = sub


def _select_tank(tid: str) -> None:
    st.session_state["selected_tank"] = tid


def _toggle_theme() -> None:
    st.session_state["dark_mode"] = not bool(st.session_state.get("dark_mode", False))


def _theme_css(dark: bool) -> str:
    if dark:
        vars_block = """
        :root {
          color-scheme: dark;
          --bg: #0B150E;
          --surface: #132217;
          --surface-soft: #182B1D;
          --sidebar-bg: #0E1B12;
          --header-bg: rgba(11, 21, 14, 0.88);
          --active-bg: #8CE06C;
          --active-ink: #0B150E;
          --paddy: #6CD958;
          --orange-text: #FBBF49;
          --red: #FCA5A5;
          --ink: #EDF4EE;
          --muted: #A7B8AA;
          --border: #253A2B;
          --border-strong: #395541;
          --tick-off: #223527;
          --row-hover: #182C1E;
          --insight-bg: #142B1A;
          --insight-border: #4FA83C;
          --hero-box: radial-gradient(circle at 85% 20%, rgba(140, 224, 108, 0.25), transparent 55%),
                      linear-gradient(145deg var(--in-oklab), #194726 0%, #0E2915 100%);
          --hero-box-border: #3B7A4A;
          --pill-ok-bg: #16331E; --pill-ok-ink: #8CE06C;
          --pill-info-bg: #132A3E; --pill-info-ink: #7CC4FA;
          --pill-warn-bg: #35250B; --pill-warn-ink: #FBBF49;
          --pill-bad-bg: #3B1818; --pill-bad-ink: #FCA5A5;
          --scroll-track: #0E1B12; --scroll-thumb: #395541;
        }
        """
    else:
        vars_block = """
        :root {
          color-scheme: light;
          --bg: #F7F8F3;
          --surface: #FFFFFF;
          --surface-soft: #EFF2EA;
          --sidebar-bg: #F3F5EE;
          --header-bg: rgba(247, 248, 243, 0.88);
          --active-bg: #0D3318;
          --active-ink: #FFFFFF;
          --paddy: #1B6B2E;
          --orange-text: #8A4804;
          --red: #B42318;
          --ink: #142419;
          --muted: #556358;
          --border: #E2E7DB;
          --border-strong: #C5CEBC;
          --tick-off: #E3E7DD;
          --row-hover: #F4F9F2;
          --insight-bg: #F1F8EE;
          --insight-border: #7AD658;
          --hero-box: radial-gradient(circle at 85% 20%, rgba(140, 224, 108, 0.34), transparent 55%),
                      linear-gradient(145deg var(--in-oklab), #134420 0%, #0A2712 100%);
          --hero-box-border: #0D3318;
          --pill-ok-bg: #E7F6E7; --pill-ok-ink: #14532D;
          --pill-info-bg: #E6F1FD; --pill-info-ink: #134E6F;
          --pill-warn-bg: #FEF3DC; --pill-warn-ink: #8A4804;
          --pill-bad-bg: #FCE8E8; --pill-bad-ink: #991B1B;
          --scroll-track: #EEF1E8; --scroll-thumb: #9AA89B;
        }
        """

    return f"""
    <style>
    :root {{ --in-oklab: ; }}
    @supports (background: linear-gradient(in oklab, white, black)) {{
      :root {{ --in-oklab: in oklab; }}
    }}
    {vars_block}

    html, body, [class*="css"] {{
      font-family: Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--ink);
      accent-color: var(--active-bg);
      scrollbar-color: var(--scroll-thumb) var(--scroll-track);
    }}

    .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
      background: var(--bg) !important;
      color: var(--ink) !important;
    }}

    [data-testid="stMain"] p, [data-testid="stMain"] label, [data-testid="stMain"] span,
    [data-testid="stMain"] h1, [data-testid="stMain"] h2, [data-testid="stMain"] h3,
    [data-testid="stMain"] li, [data-testid="stMain"] div {{
      color: var(--ink);
    }}

    [data-testid="stHeader"] {{
      background: var(--header-bg) !important;
      backdrop-filter: blur(6px);
      border-bottom: 1px solid var(--border);
    }}

    [data-testid="stDecoration"], #MainMenu, footer {{
      display: none !important;
    }}

    [data-testid="stExpandSidebarButton"] button,
    [data-testid="stSidebarCollapseButton"] button {{
      background: var(--surface) !important;
      color: var(--ink) !important;
      border: 1px solid var(--border-strong) !important;
      border-radius: 10px !important;
    }}

    /* Remove excess left & right margins completely while aligning cleanly with sidebar */
    [data-testid="stMainBlockContainer"],
    .block-container {{
      max-width: 100% !important;
      width: 100% !important;
      padding-left: 0.5rem !important;
      padding-right: 0.5rem !important;
      padding-top: 3.1rem !important;
      padding-bottom: 1.5rem !important;
      margin: 0 !important;
    }}

    /* Sidebar */
    section[data-testid="stSidebar"],
    section[data-testid="stSidebar"] > div:first-child {{
      background: var(--sidebar-bg) !important;
      border-right: 1px solid var(--border) !important;
    }}

    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{
      padding: 1rem 0.9rem 1.5rem !important;
    }}

    section[data-testid="stSidebar"] label,
    section[data-testid="stSidebar"] p,
    section[data-testid="stSidebar"] span,
    section[data-testid="stSidebar"] li {{
      color: var(--ink);
    }}

    section[data-testid="stSidebar"] div[data-baseweb="select"] > div,
    section[data-testid="stSidebar"] input,
    [data-testid="stMain"] div[data-baseweb="select"] > div,
    [data-testid="stMain"] input {{
      background: var(--surface) !important;
      border: 1px solid var(--border-strong) !important;
      border-radius: 11px !important;
      color: var(--ink) !important;
    }}

    div[data-baseweb="popover"] > div,
    ul[data-baseweb="menu"],
    [data-testid="stPopoverBody"] {{
      background: var(--surface) !important;
      color: var(--ink) !important;
      border: 1px solid var(--border-strong) !important;
    }}

    [data-testid="stExpander"] {{
      background: var(--surface) !important;
      border: 1px solid var(--border) !important;
      border-radius: 12px !important;
    }}

    /* Buttons & Popover triggers */
    .stButton > button,
    [data-testid="stPopover"] > div > button,
    .stDownloadButton > button {{
      background: var(--surface) !important;
      color: var(--ink) !important;
      border: 1px solid var(--border-strong) !important;
      border-radius: 11px !important;
      font-weight: 620 !important;
      min-height: 36px !important;
      transition: border-color 0.15s ease, background-color 0.15s ease;
    }}

    .stButton > button:hover,
    [data-testid="stPopover"] > div > button:hover,
    .stDownloadButton > button:hover {{
      border-color: var(--active-bg) !important;
      background: var(--surface-soft) !important;
    }}

    /* Sidebar Navigation & Approach Radio Pills */
    section[data-testid="stSidebar"] div[data-testid="stRadio"] > div[role="radiogroup"] {{
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}

    section[data-testid="stSidebar"] div[data-testid="stRadio"] label[data-baseweb="radio"] {{
      background: transparent;
      border: 1px solid transparent;
      border-radius: 11px;
      padding: 7px 11px;
      min-height: 38px;
      margin: 0 !important;
      width: 100%;
      cursor: pointer;
      display: flex;
      align-items: center;
    }}

    section[data-testid="stSidebar"] div[data-testid="stRadio"] label[data-baseweb="radio"] > div:first-child {{
      display: none !important;
    }}

    section[data-testid="stSidebar"] div[data-testid="stRadio"] label[data-baseweb="radio"]:hover {{
      background: var(--surface);
      border-color: var(--border);
    }}

    section[data-testid="stSidebar"] div[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked),
    section[data-testid="stSidebar"] div[data-testid="stRadio"] label[data-baseweb="radio"][aria-checked="true"] {{
      background: var(--active-bg) !important;
      border-color: var(--active-bg) !important;
    }}

    section[data-testid="stSidebar"] div[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) *,
    section[data-testid="stSidebar"] div[data-testid="stRadio"] label[data-baseweb="radio"][aria-checked="true"] * {{
      color: var(--active-ink) !important;
      font-weight: 700 !important;
    }}

    /* Main Area Horizontal Radio Pills (Technical sub-views) */
    [data-testid="stMain"] div[data-testid="stRadio"] > div[role="radiogroup"] {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      background: var(--surface-soft);
      padding: 5px;
      border-radius: 14px;
      border: 1px solid var(--border);
    }}

    [data-testid="stMain"] div[data-testid="stRadio"] label[data-baseweb="radio"] {{
      background: transparent;
      padding: 7px 14px;
      min-height: 38px;
      border-radius: 10px;
      margin: 0 !important;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      border: 1px solid transparent;
    }}

    [data-testid="stMain"] div[data-testid="stRadio"] label[data-baseweb="radio"] > div:first-child {{
      display: none !important;
    }}

    [data-testid="stMain"] div[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked),
    [data-testid="stMain"] div[data-testid="stRadio"] label[data-baseweb="radio"][aria-checked="true"] {{
      background: var(--active-bg) !important;
      border-color: var(--active-bg) !important;
    }}

    [data-testid="stMain"] div[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) *,
    [data-testid="stMain"] div[data-testid="stRadio"] label[data-baseweb="radio"][aria-checked="true"] * {{
      color: var(--active-ink) !important;
      font-weight: 700 !important;
    }}

    .brand-row {{
      display: flex;
      align-items: center;
      gap: 10px;
      padding-bottom: 10px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 8px;
    }}

    .brand-name {{ font-size: 1.15rem; font-weight: 780; letter-spacing: -0.02em; color: var(--ink); line-height: 1.15; }}
    .brand-sub {{ font-size: 0.74rem; color: var(--muted); margin-top: 2px; }}
    .side-lbl {{ font-size: 0.71rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); font-weight: 720; margin: 12px 0 5px; }}
    .side-hint {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 8px 10px;
      font-size: 0.79rem;
      line-height: 1.4;
      color: var(--muted);
      margin-top: 6px;
    }}

    .crumb-bar {{
      font-size: 0.88rem;
      color: var(--muted);
      font-weight: 560;
      padding: 6px 0;
    }}
    .crumb-bar b {{ color: var(--ink); font-weight: 700; }}

    .top-pill {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 6px 12px;
      font-size: 0.79rem;
      font-weight: 600;
      color: var(--ink);
    }}

    .page-title h1 {{
      font-size: clamp(1.55rem, 2.3vw, 2rem);
      font-weight: 780;
      letter-spacing: -0.025em;
      margin: 0;
      line-height: 1.2;
      color: var(--ink);
    }}
    .page-title p {{ font-size: 0.9rem; color: var(--muted); margin: 4px 0 0; line-height: 1.42; }}

    .kpi-box {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 12px 14px 10px;
      margin-bottom: 6px;
    }}

    .kpi-box.hero-dark {{
      background: var(--hero-box);
      border-color: var(--hero-box-border);
    }}
    .kpi-box.hero-dark .kl {{ color: #D7E8D9 !important; }}
    .kpi-box.hero-dark .kv {{ color: #FFFFFF !important; }}
    .kpi-box.hero-dark .ks {{ color: #A8E890 !important; }}

    .kl {{ font-size: 0.78rem; font-weight: 600; color: var(--muted); }}
    .kv {{ font-size: clamp(1.15rem, 1.8vw, 1.5rem); font-weight: 780; letter-spacing: -0.02em; color: var(--ink); margin: 5px 0 2px; line-height: 1.15; }}
    .ks {{ font-size: 0.75rem; font-weight: 550; color: var(--muted); }}
    .ks.good {{ color: var(--paddy) !important; }}
    .ks.bad {{ color: var(--red) !important; }}

    /* Bento Cards */
    .bento-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 16px 18px;
      margin-bottom: 12px;
    }}

    .card-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; margin-bottom: 10px; }}
    .card-title {{ font-size: 1.02rem; font-weight: 730; color: var(--ink); line-height: 1.25; }}
    .card-sub {{ font-size: 0.79rem; color: var(--muted); margin-top: 2px; }}

    /* Behance Segmented Block Column Chart */
    .block-chart {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(54px, 1fr));
      gap: 10px;
      align-items: end;
      padding-top: 6px;
    }}
    .bc-col {{ display: flex; flex-direction: column; align-items: center; gap: 3px; }}
    .bc-pct {{ font-size: 0.74rem; font-weight: 700; color: var(--ink); margin-bottom: 2px; }}
    .bc-seg {{ width: 100%; height: 15px; border-radius: 4px; background: var(--tick-off); }}
    .bc-seg.on {{ background: #82DC62; }}
    .bc-seg.warn {{ background: #F5A623; }}
    .bc-seg.over {{ background: #E05A4E; }}
    .bc-lbl {{ font-size: 0.73rem; color: var(--muted); font-weight: 600; margin-top: 5px; text-align: center; }}

    /* Vertical-Tick Progress Bars */
    .tick-row {{ margin-bottom: 10px; }}
    .tick-head {{ display: flex; justify-content: space-between; align-items: baseline; font-size: 0.82rem; margin-bottom: 4px; }}
    .tick-name {{ font-weight: 650; color: var(--ink); }}
    .tick-val {{ font-weight: 700; font-size: 0.79rem; }}
    .ticks {{ display: flex; gap: 2.5px; align-items: center; height: 14px; }}
    .tk {{ flex: 1; height: 100%; border-radius: 2px; background: var(--tick-off); }}

    /* Coordinator Insight Dashed Card */
    .insight-box {{
      background: var(--insight-bg);
      border: 1.5px dashed var(--insight-border);
      border-radius: 15px;
      padding: 13px 15px;
      display: flex;
      gap: 13px;
      align-items: flex-start;
      margin-top: 8px;
    }}
    .insight-ico {{
      width: 42px; height: 42px; border-radius: 11px;
      background: #0D3318;
      display: flex; align-items: center; justify-content: center;
      flex-shrink: 0;
    }}
    .insight-h {{ font-size: 0.95rem; font-weight: 740; color: var(--ink); }}
    .insight-p {{ font-size: 0.83rem; color: var(--muted); margin-top: 3px; line-height: 1.45; }}

    /* Status Pills */
    .pill {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 650;
      white-space: nowrap;
    }}
    .pill.ok {{ background: var(--pill-ok-bg); color: var(--pill-ok-ink) !important; }}
    .pill.info {{ background: var(--pill-info-bg); color: var(--pill-info-ink) !important; }}
    .pill.warn {{ background: var(--pill-warn-bg); color: var(--pill-warn-ink) !important; }}
    .pill.bad {{ background: var(--pill-bad-bg); color: var(--pill-bad-ink) !important; }}

    /* Directory Table */
    .dir-table {{ width: 100%; border-collapse: collapse; }}
    .dir-table th {{
      text-align: left; font-size: 0.75rem; font-weight: 650; color: var(--muted);
      padding: 8px 7px; background: var(--surface-soft); border-bottom: 1px solid var(--border);
    }}
    .dir-table td {{
      padding: 9px 7px; border-bottom: 1px solid var(--border); font-size: 0.82rem; vertical-align: middle; color: var(--ink);
    }}
    .dir-table tr.active-row {{ background: var(--row-hover); }}
    .dir-table tr:last-child td {{ border-bottom: none; }}

    /* Detail Hero Card */
    .detail-hero {{
      border-radius: 16px;
      padding: 16px;
      min-height: 215px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      background:
        radial-gradient(circle at 82% 20%, rgba(232, 185, 72, 0.35), transparent 36%),
        radial-gradient(circle at 25% 40%, rgba(140, 224, 108, 0.25), transparent 50%),
        linear-gradient(165deg var(--in-oklab), #1F5C33 0%, #123D22 50%, #165B7D 100%);
      color: #FFFFFF;
      margin-bottom: 12px;
    }}
    .dh-title {{ font-size: 1.12rem; font-weight: 760; color: #FFFFFF !important; }}
    .dh-sub {{ font-size: 0.8rem; color: #D7E8D9 !important; margin-top: 2px; }}
    .dh-badge {{
      background: rgba(255,255,255,0.2); border: 1px solid rgba(255,255,255,0.35);
      color: #FFFFFF !important; border-radius: 999px; padding: 2px 10px; font-size: 0.74rem; font-weight: 650;
    }}
    .dh-float {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 13px;
      padding: 10px 13px;
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 8px;
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.16);
    }}
    .dh-stat-v {{ font-size: 0.95rem; font-weight: 760; color: var(--ink); line-height: 1.2; }}
    .dh-stat-l {{ font-size: 0.7rem; color: var(--muted); margin-top: 2px; }}

    /* List Rows */
    .list-row {{
      display: flex; justify-content: space-between; align-items: center; gap: 10px;
      padding: 8px 0; border-bottom: 1px solid var(--border);
    }}
    .list-row:last-child {{ border-bottom: none; }}
    .list-left {{ display: flex; align-items: center; gap: 9px; min-inline-size: 0; }}
    .ico-badge {{
      width: 32px; height: 32px; border-radius: 9px;
      display: inline-flex; align-items: center; justify-content: center;
      font-size: 0.92rem; flex-shrink: 0;
    }}
    .list-main {{ font-size: 0.84rem; font-weight: 660; color: var(--ink); line-height: 1.2; }}
    .list-sub {{ font-size: 0.74rem; color: var(--muted); margin-top: 2px; }}

    /* Compare Table */
    .cmp-table {{
      width: 100%; border-collapse: collapse; background: var(--surface);
      border-radius: 15px; overflow: hidden; border: 1px solid var(--border); margin-bottom: 12px;
    }}
    .cmp-table th, .cmp-table td {{ padding: 11px 14px; text-align: left; border-bottom: 1px solid var(--border); font-size: 0.88rem; color: var(--ink); }}
    .cmp-table th {{ background: var(--surface-soft); font-weight: 700; }}
    .cmp-table tr:last-child td {{ border-bottom: none; }}

    @media (prefers-reduced-motion: reduce) {{
      * {{ transition: none !important; animation: none !important; }}
    }}
    @media (forced-colors: active) {{
      .bento-card, .kpi-box, .insight-box, .cmp-table {{ border: 1px solid CanvasText; }}
    }}
    </style>
    """


# --------------------------------------------------------------------------- helpers
@st.cache_data(show_spinner=False)
def _load(path: str, mtime: float) -> Run:
    return load_run(path)


def ensure_run(scenario: str, strategy: str, seed: int) -> Run:
    out = RUNS / run_id(scenario, strategy, seed)
    if not (out / "metrics.json").exists():
        with st.spinner("Simulating the village season…"):
            run_scenario(SCENARIO_DIR / f"{scenario}.yaml", strategy, seed, out)
    return _load(str(out), (out / "metrics.json").stat().st_mtime)


def money(v: float) -> str:
    sign = "−" if v < 0 else ""
    v = abs(v)
    return f"{sign}Rs {v / 1e6:,.1f} M" if v >= 1e6 else f"{sign}Rs {v:,.0f}"


def day_label(tick: int, s0: int) -> str:
    d = tick - s0
    return f"Pre-season (d{d})" if d < 0 else f"Day {d}"


def total_ha(run: Run) -> float:
    return float(sum(t["command_ha"] for t in run.tanks))


def tank_summary(run: Run, tid: str) -> dict:
    spec = next(t for t in run.tanks if t["id"] == tid)
    d = run.world[run.world.tank_id == tid]
    floor = spec["dead_storage_m3"] + spec["reserve_m3"]
    low_days = int((d.storage_end_m3 < floor).sum())
    spilled = float(d.spill_m3.sum())
    if spilled > 0:
        status = ("bad", "! Overflowed")
    elif low_days > 0:
        status = ("warn", "⚠ Ran low")
    else:
        status = ("ok", "✓ Healthy")
    return {
        "spec": spec,
        "end_frac": float(d.storage_end_m3.iloc[-1] / spec["capacity_m3"]),
        "min_frac": float(d.storage_end_m3.min() / spec["capacity_m3"]),
        "low_days": low_days,
        "spilled": spilled,
        "status": status,
    }


def tick_bar_html(label: str, pct: float, color: str, right_text: str | None = None, n_ticks: int = 26) -> str:
    filled = round(max(0.0, min(1.0, pct)) * n_ticks)
    ticks = "".join(
        f'<span class="tk" style="{"background:" + color if i < filled else ""}"></span>'
        for i in range(n_ticks)
    )
    rtxt = right_text or f"{pct:.0%}"
    return (
        f'<div class="tick-row">'
        f'<div class="tick-head"><span class="tick-name">{html.escape(label)}</span>'
        f'<span class="tick-val" style="color:{color}">{html.escape(rtxt)}</span></div>'
        f'<div class="ticks" aria-label="{html.escape(label)}: {html.escape(rtxt)}">{ticks}</div>'
        f"</div>"
    )


def inline_ticks(pct: float, color: str, n_ticks: int = 18) -> str:
    filled = round(max(0.0, min(1.0, pct)) * n_ticks)
    ticks = "".join(
        f'<span class="tk" style="height:11px;{"background:" + color if i < filled else ""}"></span>'
        for i in range(n_ticks)
    )
    return (
        f'<div style="font-size:0.74rem;font-weight:700;color:{color};margin-bottom:2px">{pct:.0%}</div>'
        f'<div class="ticks" style="height:11px;min-width:85px">{ticks}</div>'
    )


def paddock_shape_svg(color: str, idx: int) -> str:
    shapes = [
        "M4 7 L14 3 L23 8 L20 20 L7 21 Z",
        "M5 4 L21 5 L22 17 L13 22 L4 15 Z",
        "M3 9 L15 3 L22 12 L17 21 L6 19 Z",
        "M6 4 L20 4 L23 14 L12 21 L4 14 Z",
    ]
    d = shapes[idx % len(shapes)]
    return (
        f'<svg aria-hidden="true" width="26" height="24" viewBox="0 0 26 24">'
        f'<path d="{d}" fill="{color}" fill-opacity="0.24" stroke="{color}" stroke-width="1.7"/></svg>'
    )


def insight_text(run: Run, base: Run | None) -> tuple[str, str]:
    m = run.metrics
    if run.meta["strategy"] == "uncoordinated":
        return (
            "Coordinator Insight · Uncoordinated Mode",
            f"Acting alone caused {m['failure_ha']:.0f} ha of crop loss out of {total_ha(run):.0f} ha. "
            "Switch to Smart coordination (MAS) in the sidebar to see how a shared kanna plan and transfers protect villages.",
        )
    if base is None:
        return ("Coordinator Insight", "Explore Compare to see how MAS outperforms uncoordinated farming.")

    inc = m["net_income_rs"] - base.metrics["net_income_rs"]
    lost = base.metrics["failure_ha"] - m["failure_ha"]
    spill_saved = base.metrics["total_spill_m3"] - m["total_spill_m3"]
    bits = []
    if inc > 0:
        bits.append(f"farmers earned <b>{money(inc)} more</b>")
    if lost > 0.5:
        bits.append(f"<b>{lost:.0f} ha</b> of crops were saved from failure")
    if spill_saved > 1000:
        bits.append(f"<b>{spill_saved / 1000:,.0f}k m³</b> less water spilled downstream")
    if not bits:
        return (
            "Coordinator Insight · Cascade Balanced",
            "Water availability met all planned paddy and OFC needs with reserves kept safe across the cascade.",
        )
    return (
        "Coordinator Insight · Smart Sharing Impact",
        "Coordinated planning and operations worked: " + ", and ".join(bits) + " compared with acting alone.",
    )


# --------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown(
        f'<div class="brand-row">{LOGO_SVG}'
        '<div><div class="brand-name">TankMAS</div>'
        '<div class="brand-sub">Ellangawa Water Sharing</div></div></div>',
        unsafe_allow_html=True,
    )

    dark = st.toggle("🌙 Dark mode", key="dark_mode")

    st.markdown('<div class="side-lbl">Workspace</div>', unsafe_allow_html=True)
    page = st.radio(
        "View",
        PAGES,
        format_func=lambda p: NAV_LABELS.get(p, p),
        label_visibility="collapsed",
        key="nav_view",
    )

    st.markdown('<div class="side-lbl">Season Situation</div>', unsafe_allow_html=True)
    ids = [p.stem for p in sorted(SCENARIO_DIR.glob("*.yaml"))]
    scenario = st.selectbox(
        "Situation",
        ids,
        format_func=lambda s: SITUATIONS.get(s, (s.replace("_", " ").title(), ""))[0],
        label_visibility="collapsed",
    )
    st.markdown(f'<div class="side-hint">{SITUATIONS.get(scenario, ("", ""))[1]}</div>', unsafe_allow_html=True)

    st.markdown('<div class="side-lbl">Coordination Mode</div>', unsafe_allow_html=True)
    approach = st.radio("Approach", list(APPROACHES), format_func=APPROACHES.get, label_visibility="collapsed")

    with st.expander("Simulation options"):
        seed = int(
            st.number_input(
                "Weather seed",
                1,
                9999,
                1,
                help="Same seed keeps weather identical so strategies compare fairly.",
            )
        )
        if approach == "mas":
            approach = st.selectbox(
                "Coordination variant",
                ["mas", "mas-nocnp", "mas-nowarn"],
                format_func=VARIANTS.get,
            )

    with st.expander("Sri Lankan village terms"):
        st.markdown(
            "- **Wewa**: Village reservoir tank\n"
            "- **Ellangawa**: Connected tank cascade\n"
            "- **Kanna meeting**: Pre-season community crop plan\n"
            "- **Bethma**: Shared reduced farming in drought\n"
            "- **Sorowwa**: Controlled irrigation sluice\n"
            "- **Maha / Yala**: Rainy monsoon / Dry season"
        )

st.markdown(_theme_css(dark), unsafe_allow_html=True)

strategy = approach
run = ensure_run(scenario, strategy, seed)
base = ensure_run(scenario, "uncoordinated", seed) if strategy != "uncoordinated" else None
m, meta = run.metrics, run.meta

# Keep selected tank valid across scenario switches (e.g., T6 in S5 -> S1)
tank_ids = [t["id"] for t in run.tanks]
if st.session_state.get("selected_tank") not in tank_ids:
    st.session_state["selected_tank"] = tank_ids[0]

# --------------------------------------------------------------------------- topbar (every button works!)
sit_name, sit_desc = SITUATIONS.get(scenario, (scenario, ""))
season_text = "Yala · Dry" if "YALA" in meta["season"] else "Maha · Rainy"
outlook_text = OUTLOOK_LABELS.get(meta.get("outlook", ""), meta.get("outlook", ""))
alerts_list = sorted(m.get("alerts", []), key=lambda x: x["tick"])

tb_left, tb_mid, tb_a, tb_b, tb_c = st.columns([1.8, 2.2, 0.9, 1.0, 0.8], gap="small")
with tb_left:
    if page != "Summary":
        st.button("← Back to Overview", on_click=_goto, args=("Summary",), key="top_back", width="stretch")
    else:
        st.markdown(
            f'<div class="crumb-bar">🌾 Ellangawa / <b>Overview</b> · {html.escape(sit_name)}</div>',
            unsafe_allow_html=True,
        )
with tb_mid:
    st.markdown(
        f'<div style="text-align:right;padding-top:2px">'
        f'<span class="top-pill">🗓️ {html.escape(season_text)} · {html.escape(outlook_text)} · Seed #{seed}</span>'
        f"</div>",
        unsafe_allow_html=True,
    )
with tb_a:
    with st.popover(f"🔔 {len(alerts_list)} Alerts", width="stretch"):
        st.markdown(f"**Cascade Alerts ({len(alerts_list)})**")
        if not alerts_list:
            st.caption("No alerts in this season.")
        else:
            seen_p: set[tuple[str, str]] = set()
            for a in alerts_list:
                key = (a["kind"], a["source"])
                if a["kind"] in ("SPILL_RISK", "DROUGHT") and key in seen_p:
                    continue
                seen_p.add(key)
                _, ico, txt, _ = ALERT_TEXT.get(a["kind"], ("warn", "⚠️", a["kind"], "Medium"))
                src = f" ({a['source'].split(':')[-1].upper()})" if a["source"] not in ("coord", "weather") else ""
                st.markdown(f"- {ico} **{day_label(a['tick'], run.s0)}**: {txt}{src}")
        st.button("Open Notice Board →", on_click=_goto_tech, args=("Shared notice board",), key="pop_bb", width="stretch")
with tb_b:
    with st.popover("✨ Season Brief", width="stretch"):
        ih, ip = insight_text(run, base)
        st.markdown(f"**{ih}**")
        st.markdown(ip, unsafe_allow_html=True)
        st.divider()
        st.button("Compare vs Acting Alone →", on_click=_goto, args=("Compare",), key="pop_cmp", width="stretch")
        st.button("Open Water Map →", on_click=_goto, args=("Water map",), key="pop_map", width="stretch")
with tb_c:
    st.button("☀️ Light" if dark else "🌙 Dark", on_click=_toggle_theme, key="top_theme", width="stretch")

# --------------------------------------------------------------------------- Page Title + Working 3-Card KPI Tray
PAGE_TITLES = {
    "Summary": ("Cascade Overview", "Monitor village tanks, seasonal crops, rainfall, and coordinated water sharing."),
    "Water map": ("Cascade Water Map", "Watch daily rainfall, storage fullness, and downstream water flow across the ellangawa."),
    "Tanks": ("Village Tanks (Wewa)", "Inspect individual reservoir levels, safe reserves, spills, and agent status."),
    "Farmer groups": ("Farmer Organisations", "Explore village crop plans, water satisfaction, bethma sharing, and profits."),
    "Compare": ("Strategy Comparison", "Measure smart MAS coordination against acting alone and protocol ablations."),
    "Technical": ("MAS Technical Inspector", "Trace FIPA-ACL agent conversations, blackboard snapshots, and experiment suites."),
}
page_h, page_sub = PAGE_TITLES.get(page, ("Cascade Overview", sit_desc))

inc_delta = (m["net_income_rs"] - base.metrics["net_income_rs"]) if base else None
inc_sub = (
    f"▲ {money(inc_delta)} vs acting alone"
    if inc_delta is not None and inc_delta > 0
    else (f"▼ {money(-inc_delta)} vs acting alone" if inc_delta is not None and inc_delta < 0 else "Net seasonal return")
)
lost_sub = (
    f"▼ {base.metrics['failure_ha'] - m['failure_ha']:.0f} ha saved"
    if base and base.metrics["failure_ha"] - m["failure_ha"] > 0.5
    else f"{m['failure_ha']:.0f} ha lost"
)

ph_l, ph_k1, ph_k2, ph_k3 = st.columns([1.85, 1, 1.05, 1], gap="small")
with ph_l:
    st.markdown(
        f'<div class="page-title"><h1>{html.escape(page_h)}</h1><p>{html.escape(page_sub)}</p></div>',
        unsafe_allow_html=True,
    )
with ph_k1:
    st.markdown(
        f'<div class="kpi-box"><div class="kl">Harvested Area</div>'
        f'<div class="kv">{m["productive_ha"]:.0f} <span style="font-size:0.84rem;font-weight:600;color:var(--muted)">/ {total_ha(run):.0f} ha</span></div>'
        f'<div class="ks {"good" if m["failure_ha"] == 0 else "bad"}">{html.escape(lost_sub)}</div></div>',
        unsafe_allow_html=True,
    )
    st.button("Farmer Groups ↗", on_click=_goto, args=("Farmer groups",), key="kpi_fo_btn", width="stretch")
with ph_k2:
    st.markdown(
        f'<div class="kpi-box hero-dark"><div class="kl">Farmers\' Net Profit</div>'
        f'<div class="kv">{html.escape(money(m["net_income_rs"]))}</div>'
        f'<div class="ks">{html.escape(inc_sub)}</div></div>',
        unsafe_allow_html=True,
    )
    st.button("Compare Plans ↗", on_click=_goto, args=("Compare",), key="kpi_cmp_btn", width="stretch")
with ph_k3:
    st.markdown(
        f'<div class="kpi-box"><div class="kl">Village Fairness</div>'
        f'<div class="kv">{m["jain_equity"]:.0%}</div>'
        f'<div class="ks">Jain equity · {len(run.tanks)} tanks</div></div>',
        unsafe_allow_html=True,
    )
    st.button("Inspect Tanks ↗", on_click=_goto, args=("Tanks",), key="kpi_tank_btn", width="stretch")

st.write("")

# --------------------------------------------------------------------------- pages
if page == "Summary":
    c_left, c_right = st.columns([1.35, 1], gap="medium")
    with c_left:
        tank_sums = [(t, tank_summary(run, t["id"])) for t in run.tanks]
        healthy_n = sum(1 for _, s in tank_sums if s["status"][0] == "ok")
        badge_cls = "ok" if healthy_n == len(tank_sums) else ("warn" if healthy_n >= len(tank_sums) // 2 else "bad")
        badge_txt = "Good" if badge_cls == "ok" else ("Watch" if badge_cls == "warn" else "Alert")

        cols_html = []
        for t, s in tank_sums:
            filled = round(max(0.0, min(1.0, s["end_frac"])) * 8)
            cls = "over" if s["status"][0] == "bad" else ("warn" if s["status"][0] == "warn" else "on")
            segs = "".join(f'<div class="bc-seg {cls if i < filled else ""}"></div>' for i in range(7, -1, -1))
            short = t["name"].replace(" Wewa", "").replace(" (restored)", "")
            cols_html.append(
                f'<div class="bc-col"><div class="bc-pct">{s["end_frac"]:.0%}</div>'
                f'{segs}<div class="bc-lbl">{html.escape(short)}<br>({t["id"]})</div></div>'
            )

        st.markdown(
            f"""
            <div class="bento-card">
              <div class="card-head">
                <div>
                  <div class="card-title">Cascade Tank Storage</div>
                  <div class="card-sub">{healthy_n} of {len(tank_sums)} village tanks stayed above safe reserve</div>
                </div>
                <span class="pill {badge_cls}">{badge_txt}</span>
              </div>
              <div class="block-chart">{"".join(cols_html)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c_right:
        bars_html = [
            tick_bar_html(
                f'{t["name"]} ({t["capacity_m3"] / 1000:,.0f}k m³)',
                s["end_frac"],
                TANK_COLORS[idx % len(TANK_COLORS)],
                right_text=f'{s["end_frac"]:.0%} · {s["status"][1]}',
            )
            for idx, (t, s) in enumerate(tank_sums)
        ]
        st.markdown(
            f"""
            <div class="bento-card">
              <div class="card-head">
                <div>
                  <div class="card-title">Tank Water Status</div>
                  <div class="card-sub">End-of-season fullness &amp; reserve safety</div>
                </div>
                <span class="pill info">{len(run.tanks)} wewas</span>
              </div>
              {"".join(bars_html)}
            </div>
            """,
            unsafe_allow_html=True,
        )

    r_left, r_right = st.columns([1.45, 1], gap="medium")
    with r_left:
        tot_rain = float(run.rain[run.rain.tick < run.n_ticks].rain_mm.sum())
        st.markdown(
            f"""
            <div class="bento-card" style="margin-bottom:6px;padding-bottom:6px">
              <div class="card-head" style="margin-bottom:0">
                <div>
                  <div class="card-title">Rainfall ({html.escape(season_text)})</div>
                  <div class="card-sub">{tot_rain:,.0f} mm total seasonal rainfall across catchment</div>
                </div>
                <span class="pill ok">{html.escape(outlook_text)}</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.plotly_chart(charts.rainfall_area_chart(run, dark=dark), width="stretch")

    with r_right:
        ih, ip = insight_text(run, base)
        spill_k = m["total_spill_m3"] / 1000
        xfer_k = m.get("transfers_m3", 0.0) / 1000
        st.markdown(
            f"""
            <div class="bento-card">
              <div class="card-head">
                <div>
                  <div class="card-title">Season Summary &amp; Water Balance</div>
                  <div class="card-sub">Key cascade performance indicators</div>
                </div>
              </div>
              {tick_bar_html("Crops harvested safely", m["productive_ha"] / max(1.0, total_ha(run)), "#2E8B47", f'{m["productive_ha"]:.0f} / {total_ha(run):.0f} ha')}
              {tick_bar_html("Water productivity", min(1.0, m["water_productivity_rs_m3"] / 60.0), "#1B6B93", f'Rs {m["water_productivity_rs_m3"]:.1f} / m³')}
              {tick_bar_html("Inter-tank transfers", min(1.0, xfer_k / 100.0) if xfer_k > 0 else 0.0, "#F59C1A", f"{xfer_k:,.1f}k m³ shared")}
              {tick_bar_html("Uncontrolled spill loss", min(1.0, spill_k / 500.0) if spill_k > 0 else 0.0, "#D6453A", f"{spill_k:,.1f}k m³ spilled")}
              <div class="insight-box">
                <div class="insight-ico">{SPARKLE_SVG}</div>
                <div>
                  <div class="insight-h">{html.escape(ih)}</div>
                  <div class="insight-p">{ip}</div>
                </div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    b1, b2, b3 = st.columns(3, gap="medium")
    with b1:
        ev_items = []
        if "agreed_tick" in m:
            fb = f" · Bethma: {', '.join(m['fallback_fos'])}" if m.get("fallback_fos") else ""
            ev_items.append(("🤝", "var(--pill-ok-bg)", "Kanna Plan Agreed", f"{day_label(m['agreed_tick'], run.s0)}{fb}", "ok", "Agreed"))
        for t in m.get("transfers", [])[:3]:
            ev_items.append((
                "💧", "var(--pill-info-bg)",
                f"Transfer {t['from_tank']} → {t['to_tank']}",
                f"{day_label(t['release_day'], run.s0)} · {t['volume_m3']:,.0f} m³",
                "info", "Transfer",
            ))
        if strategy == "uncoordinated":
            ev_items.append(("⚠️", "var(--pill-warn-bg)", "No Kanna Meeting", "Every village planted full paddy alone", "warn", "High"))
        if not ev_items:
            ev_items.append(("🌾", "var(--pill-ok-bg)", "Routine Rotations", "Standard 4-day sluice releases", "ok", "Normal"))

        rows_h = "".join(
            f'<div class="list-row"><div class="list-left">'
            f'<span class="ico-badge" style="background:{bg}">{ico}</span>'
            f'<div><div class="list-main">{html.escape(title)}</div>'
            f'<div class="list-sub">{html.escape(sub)}</div></div></div>'
            f'<span class="pill {pcls}">{html.escape(ptxt)}</span></div>'
            for ico, bg, title, sub, pcls, ptxt in ev_items[:5]
        )
        st.markdown(
            f'<div class="bento-card"><div class="card-head"><div><div class="card-title">Key Actions &amp; Transfers</div>'
            f'<div class="card-sub">Kanna plan &amp; water sharing</div></div></div>{rows_h}</div>',
            unsafe_allow_html=True,
        )
        st.button("Open Water Map →", on_click=_goto, args=("Water map",), key="sum_map_btn", width="stretch")

    with b2:
        fo_rows = []
        for idx, fo in enumerate(m["fo"][:5]):
            fid = fo["fo_id"]
            name = next((f["name"] for f in run.fos if f["id"] == fid), fid)
            ag = run.agreements.get(fid)
            crops_txt = " + ".join(CROP_LABELS.get(i["crop_id"], i["crop_id"]).split(" ", 1)[-1] for i in ag["plan"]["items"]) if ag else "Paddy 105d"
            if ag and ag["plan"].get("bethma"):
                crops_txt += " (bethma)"
            ptone = "var(--paddy)" if fo["net_income_rs"] >= 0 else "var(--red)"
            fo_rows.append(
                f'<div class="list-row"><div class="list-left">'
                f'<span class="ico-badge" style="background:var(--surface-soft)">{paddock_shape_svg(TANK_COLORS[idx % len(TANK_COLORS)], idx)}</span>'
                f'<div><div class="list-main">{html.escape(name)}</div>'
                f'<div class="list-sub">{html.escape(crops_txt)} · {fo["productive_ha"]:.0f}/{fo["command_ha"]:.0f} ha</div></div></div>'
                f'<div style="font-weight:730;font-size:0.84rem;color:{ptone}">{html.escape(money(fo["net_income_rs"]))}</div></div>'
            )
        st.markdown(
            f'<div class="bento-card"><div class="card-head"><div><div class="card-title">Farmer Groups Overview</div>'
            f'<div class="card-sub">Harvested land &amp; net profit</div></div></div>{"".join(fo_rows)}</div>',
            unsafe_allow_html=True,
        )
        st.button("Inspect Farmer Groups →", on_click=_goto, args=("Farmer groups",), key="sum_fo_btn", width="stretch")

    with b3:
        seen: set[tuple[str, str]] = set()
        alert_rows = []
        for a in alerts_list:
            key = (a["kind"], a["source"])
            if a["kind"] in ("SPILL_RISK", "DROUGHT") and key in seen:
                continue
            seen.add(key)
            pcls, ico, msg_txt, sev = ALERT_TEXT.get(a["kind"], ("warn", "⚠️", a["kind"], "Medium"))
            bg = f"var(--pill-{pcls}-bg)"
            src = f" ({a['source'].split(':')[-1].upper()})" if a["source"] not in ("coord", "weather") else ""
            alert_rows.append(
                f'<div class="list-row"><div class="list-left">'
                f'<span class="ico-badge" style="background:{bg}">{ico}</span>'
                f'<div><div class="list-main">{html.escape(msg_txt + src)}</div>'
                f'<div class="list-sub">{html.escape(day_label(a["tick"], run.s0))}</div></div></div>'
                f'<span class="pill {pcls}">{sev}</span></div>'
            )
        if not alert_rows:
            alert_rows.append(
                '<div class="list-row"><div class="list-left">'
                '<span class="ico-badge" style="background:var(--pill-ok-bg)">✅</span>'
                '<div><div class="list-main">No critical alerts</div>'
                '<div class="list-sub">Cascade operated smoothly</div></div></div>'
                '<span class="pill ok">Good</span></div>'
            )
        st.markdown(
            f'<div class="bento-card"><div class="card-head"><div><div class="card-title">Recent Alerts</div>'
            f'<div class="card-sub">Spill, drought &amp; agent events</div></div></div>{"".join(alert_rows[:5])}</div>',
            unsafe_allow_html=True,
        )
        st.button("Open Notice Board →", on_click=_goto_tech, args=("Shared notice board",), key="sum_bb_btn", width="stretch")

elif page == "Water map":
    st.markdown(
        """
        <div class="bento-card" style="padding:12px 16px">
          <div style="display:flex;flex-wrap:wrap;gap:14px;font-size:0.84rem;font-weight:580">
            <span>🔵 <b>Circle size &amp; shade</b> = Tank capacity &amp; storage %</span>
            <span>🔴 <b>Red ring</b> = Overflowing</span>
            <span>🟠 <b>Amber ring</b> = Below safe reserve</span>
            <span>⚫ <b>Dark/White ring</b> = Control agent offline</span>
            <span>━━ <b>Blue line width</b> = Downstream flow</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.plotly_chart(charts.cascade_map(run, dark=dark), width="stretch")

    c1, c2 = st.columns([3, 2], gap="medium")
    with c1:
        st.markdown('<div class="bento-card"><div class="card-title">Daily Rainfall Across Cascade</div>', unsafe_allow_html=True)
        st.plotly_chart(charts.rainfall_area_chart(run, dark=dark), width="stretch")
        st.markdown("</div>", unsafe_allow_html=True)
    with c2:
        st.markdown("### Contract-Net Water Transfers")
        xfers = m.get("transfers", [])
        if xfers:
            df_x = pd.DataFrame(xfers)[["from_tank", "to_tank", "volume_m3", "release_day", "arrival_day"]]
            df_x["from_tank"] = df_x["from_tank"].map(run.tank_name)
            df_x["to_tank"] = df_x["to_tank"].map(run.tank_name)
            df_x["release_day"] = df_x["release_day"].map(lambda t: day_label(int(t), run.s0))
            df_x["arrival_day"] = df_x["arrival_day"].map(lambda t: day_label(int(t), run.s0))
            st.dataframe(
                df_x.rename(columns={"from_tank": "From", "to_tank": "To", "volume_m3": "Volume (m³)",
                                     "release_day": "Released", "arrival_day": "Arrives"}),
                hide_index=True, width="stretch",
            )
        else:
            st.info("No inter-tank transfers occurred in this run.")

elif page == "Tanks":
    f1, f2, f3 = st.columns([1.4, 1, 1.4])
    q = f1.text_input("Search tanks", placeholder="Search by tank name or ID…", label_visibility="collapsed")
    status_filter = f2.selectbox("Status filter", ["All statuses", "✓ Healthy", "⚠ Ran low", "! Overflowed"], label_visibility="collapsed")
    tid = f3.selectbox(
        "Inspect tank",
        tank_ids,
        key="selected_tank",
        format_func=lambda i: f"Inspect: {run.tank_name(i)} ({i})",
        label_visibility="collapsed",
    )

    # Interactive quick-select buttons for every tank in the cascade
    qcols = st.columns(len(run.tanks), gap="small")
    for col, t in zip(qcols, run.tanks, strict=True):
        active_mark = "● " if t["id"] == tid else ""
        col.button(f"{active_mark}{t['id']} · {t['name'].replace(' Wewa', '')}", on_click=_select_tank, args=(t["id"],), key=f"qt_{t['id']}", width="stretch")

    left_col, right_col = st.columns([1.35, 1], gap="large")
    with left_col:
        offline_tids = {
            a["source"].split(":", 1)[1]
            for a in alerts_list
            if a["kind"] == "AGENT_DOWN" and str(a.get("source", "")).startswith("tank:")
        }
        table_rows = []
        for idx, t in enumerate(run.tanks):
            s = tank_summary(run, t["id"])
            if q and q.lower() not in t["name"].lower() and q.lower() not in t["id"].lower():
                continue
            if status_filter != "All statuses" and s["status"][1] != status_filter:
                continue
            pcls, ptxt = s["status"]
            ctrl = '<span class="pill warn">Had offline</span>' if t["id"] in offline_tids else '<span class="pill ok">✓ Online</span>'
            row_cls = "active-row" if t["id"] == tid else ""
            col_hex = TANK_COLORS[idx % len(TANK_COLORS)]
            table_rows.append(
                f'<tr class="{row_cls}">'
                f'<td style="color:var(--muted);font-weight:600">{idx + 1:02d}.</td>'
                f'<td><div style="display:flex;align-items:center;gap:8px">{paddock_shape_svg(col_hex, idx)}'
                f'<div><div style="font-weight:700">{html.escape(t["id"])}</div>'
                f'<div style="font-size:0.75rem;color:var(--muted)">{html.escape(t["name"])}</div></div></div></td>'
                f'<td>{t["capacity_m3"] / 1000:,.0f}k m³</td>'
                f'<td><span class="pill {pcls}">{html.escape(ptxt)}</span></td>'
                f'<td>{inline_ticks(s["end_frac"], col_hex)}</td>'
                f'<td>{t["command_ha"]} ha</td>'
                f'<td>{ctrl}</td></tr>'
            )

        st.markdown(
            f"""
            <div class="bento-card" style="padding:12px 14px">
              <table class="dir-table">
                <thead>
                  <tr><th>No</th><th>Tank (Wewa)</th><th>Capacity</th><th>Status</th><th>Storage</th><th>Fields</th><th>Control</th></tr>
                </thead>
                <tbody>{"".join(table_rows) if table_rows else '<tr><td colspan="7">No tanks match filter.</td></tr>'}</tbody>
              </table>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with right_col:
        s = tank_summary(run, tid)
        spec = s["spec"]
        d = run.world[run.world.tank_id == tid]
        ds_txt = run.tank_name(spec["downstream_id"]) if spec["downstream_id"] else "Outlet"
        _, ptxt = s["status"]
        fo_name = next((f["name"] for f in run.fos if f["tank_id"] == tid), tid)

        st.markdown(
            f"""
            <div class="detail-hero">
              <div>
                <div class="dh-title">{html.escape(tid)} · {html.escape(spec["name"])} <span class="dh-badge">{html.escape(ptxt)}</span></div>
                <div class="dh-sub">Catchment {spec["catchment_ha"]} ha · Feeds → {html.escape(ds_txt)}</div>
              </div>
              <div class="dh-float">
                <div><div class="dh-stat-v">{s["end_frac"]:.0%}</div><div class="dh-stat-l">End Fullness</div></div>
                <div><div class="dh-stat-v">{s["min_frac"]:.0%}</div><div class="dh-stat-l">Lowest Level</div></div>
                <div><div class="dh-stat-v">{d.release_irr_m3.sum() / 1000:,.0f}k</div><div class="dh-stat-l">Irrig. (m³)</div></div>
                <div><div class="dh-stat-v">{s["spilled"] / 1000:,.0f}k</div><div class="dh-stat-l">Spilled (m³)</div></div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        safe_pct = (spec["dead_storage_m3"] + spec["reserve_m3"]) / spec["capacity_m3"]
        margin = s["min_frac"] - safe_pct
        badge_txt = f"+{margin:.0%} above safe min" if margin >= 0 else f"{margin:.0%} below safe min"
        badge_c = "ok" if margin >= 0 else "warn"
        st.markdown(
            f'<div class="bento-card" style="padding:14px 16px;margin-bottom:8px">'
            f'<div class="card-head" style="margin-bottom:4px"><div class="card-title">Tank Storage Condition</div>'
            f'<span class="pill {badge_c}">{badge_txt}</span></div>',
            unsafe_allow_html=True,
        )
        st.plotly_chart(charts.tank_condition_chart(run, tid, dark=dark), width="stretch")
        st.markdown("</div>", unsafe_allow_html=True)

        tank_note = (
            f"{spec['name']} serves {fo_name} ({spec['command_ha']} ha). "
            + (f"It spilled {s['spilled']:,.0f} m³ during high inflows. " if s["spilled"] > 0 else "No water was lost to uncontrolled overflow. ")
            + (f"Storage dipped below safe reserve on {s['low_days']} days." if s["low_days"] > 0 else "Safe drinking and ecological reserve stayed intact all season.")
        )
        st.markdown(
            f'<div class="insight-box"><div class="insight-ico">{SPARKLE_SVG}</div>'
            f'<div><div class="insight-h">Coordinator Insight · {html.escape(spec["name"])}</div>'
            f'<div class="insight-p">{html.escape(tank_note)}</div></div></div>',
            unsafe_allow_html=True,
        )

    with st.expander("Full daily water balance chart & raw data"):
        st.plotly_chart(charts.tank_chart(run, tid, dark=dark), width="stretch")
        clean_df = d.drop(columns=["tank_id"]).round(1)
        st.dataframe(clean_df, hide_index=True, width="stretch")
        st.download_button("Download CSV", clean_df.to_csv(index=False), f"{scenario}_{strategy}_{tid}.csv", "text/csv")

elif page == "Farmer groups":
    fid = st.selectbox(
        "Choose a Farmer Organisation",
        [f["id"] for f in run.fos],
        format_func=lambda i: next(f["name"] for f in run.fos if f["id"] == i),
    )
    fo_meta = next(f for f in run.fos if f["id"] == fid)
    fo = next(f for f in m["fo"] if f["fo_id"] == fid)
    ag = run.agreements.get(fid)
    ofc = CROP_LABELS.get(fo_meta.get("preferred_ofc", ""), fo_meta.get("preferred_ofc", "OFC"))

    st.markdown(
        f"""
        <div class="bento-card">
          <div class="card-head" style="margin-bottom:8px">
            <div>
              <div class="card-title">{html.escape(fo_meta["name"])} ({html.escape(fid)})</div>
              <div class="card-sub">Irrigated by {html.escape(run.tank_name(fo["tank_id"]))} ({fo["tank_id"]}) · {fo_meta.get("n_farmers", "?")} farmers · Preferred OFC: {html.escape(ofc)}</div>
            </div>
            <span class="pill {'warn' if ag and ag['plan'].get('bethma') else 'ok'}">{'🤝 Bethma land sharing' if ag and ag['plan'].get('bethma') else '🌾 Full cultivation plan'}</span>
          </div>
          <div class="dh-float" style="box-shadow:none">
            <div><div class="dh-stat-v">{fo["productive_ha"]:.1f} / {fo["command_ha"]:.0f} ha</div><div class="dh-stat-l">Harvested Land</div></div>
            <div><div class="dh-stat-v">{fo["rel_yield_cmd"]:.0%}</div><div class="dh-stat-l">Crop Health</div></div>
            <div><div class="dh-stat-v">{html.escape(money(fo["net_income_rs"]))}</div><div class="dh-stat-l">Net Profit</div></div>
            <div><div class="dh-stat-v">{fo["rel_et_mean"]:.0%}</div><div class="dh-stat-l">Water Needs Met</div></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        st.markdown('<div class="bento-card"><div class="card-title">Daily Water Need vs Delivered</div><div class="card-sub">Sand = crop demand · Green = water received · Orange = satisfaction</div>', unsafe_allow_html=True)
        st.plotly_chart(charts.fo_chart(run, fid, dark=dark), width="stretch")
        st.markdown("</div>", unsafe_allow_html=True)
    with c2:
        st.markdown('<div class="bento-card"><div class="card-title">Head vs Tail Fairness Across Villages</div><div class="card-sub">Comparing relative yield and net income across all FOs</div>', unsafe_allow_html=True)
        st.plotly_chart(charts.fo_income_chart(run, dark=dark), width="stretch")
        st.markdown("</div>", unsafe_allow_html=True)

    left_c, right_c = st.columns(2, gap="medium")
    with left_c:
        st.markdown("### Seasonal Crop Plan")
        if ag:
            plan = pd.DataFrame(ag["plan"]["items"]).copy()
            plan["crop_id"] = plan["crop_id"].map(lambda c: CROP_LABELS.get(c, c))
            st.dataframe(plan.rename(columns={"crop_id": "Crop", "area_ha": "Area (ha)", "start_day": "Start day"}),
                         hide_index=True, width="stretch")
        else:
            st.warning("No coordinated kanna plan — planted 100% paddy rice alone.")
    with right_c:
        st.markdown("### Harvest Outcome")
        if len(run.items):
            it = run.items[run.items.fo_id == fid].copy()
            it["crop_id"] = it["crop_id"].map(lambda c: CROP_LABELS.get(c, c))
            it["Result"] = it.abandoned.map({True: "✗ Abandoned", False: "✓ Harvested"})
            st.dataframe(it[["crop_id", "area_ha", "Result", "rel_yield"]]
                         .rename(columns={"crop_id": "Crop", "area_ha": "Area (ha)", "rel_yield": "Yield"}).round(2),
                         hide_index=True, width="stretch")

elif page == "Compare":
    show_all = st.toggle("Compare all 4 coordination variants (including ablations)", value=False)
    smart = run if strategy != "uncoordinated" else ensure_run(scenario, "mas", seed)
    alone = base or run

    if not show_all:
        rows = [
            ("Farmers' net profit", "net_income_rs", True, money),
            ("Harvested successfully", "productive_ha", True, lambda v: f"{v:.1f} ha"),
            ("Crops lost", "failure_ha", False, lambda v: f"{v:.1f} ha"),
            ("Village fairness (Jain)", "jain_equity", True, lambda v: f"{v:.0%}"),
            ("Head-to-tail yield gap", "head_tail_gap", False, lambda v: f"{v:.1%}"),
            ("Uncontrolled spill", "total_spill_m3", False, lambda v: f"{v / 1000:,.1f}k m³"),
            ("Reserve-shortage days", "reserve_violation_days_season", False, lambda v: f"{v:.0f} days"),
        ]
        table_rows = []
        for label, key, hi, fmt in rows:
            a, b = alone.metrics[key], smart.metrics[key]
            win = (b > a) == hi if abs(a - b) > 1e-9 else None
            a_cell = f'<span class="pill ok">✓ {html.escape(fmt(a))}</span>' if win is False else html.escape(fmt(a))
            b_cell = f'<span class="pill ok">✓ {html.escape(fmt(b))}</span>' if win is True else html.escape(fmt(b))
            table_rows.append(f"<tr><th scope='row'>{html.escape(label)}</th><td>{a_cell}</td><td>{b_cell}</td></tr>")

        smart_lbl = VARIANTS.get(smart.meta["strategy"], "Smart coordination")
        st.markdown(
            f"""
            <table class="cmp-table">
              <thead><tr><th scope="col">Metric</th><th scope="col">No coordination</th><th scope="col">{html.escape(smart_lbl)}</th></tr></thead>
              <tbody>{"".join(table_rows)}</tbody>
            </table>
            """,
            unsafe_allow_html=True,
        )
        runs_to_plot = {"uncoordinated": alone, smart.meta["strategy"]: smart}
    else:
        runs_to_plot = {st_k: ensure_run(scenario, st_k, seed) for st_k in ["uncoordinated", "mas", "mas-nocnp", "mas-nowarn"]}
        comp_rows = [
            {
                "Strategy": VARIANTS[st_k],
                "Profit": money(r.metrics["net_income_rs"]),
                "Harvested (ha)": round(r.metrics["productive_ha"], 1),
                "Failed (ha)": round(r.metrics["failure_ha"], 1),
                "Fairness": f"{r.metrics['jain_equity']:.0%}",
                "Overflow (k m³)": round(r.metrics["total_spill_m3"] / 1000, 1),
                "Messages": r.metrics.get("messages_total", 0),
            }
            for st_k, r in runs_to_plot.items()
        ]
        st.dataframe(pd.DataFrame(comp_rows), hide_index=True, width="stretch")

    tid = st.selectbox("Compare tank water trajectory in", tank_ids,
                       index=len(tank_ids) - 1, format_func=lambda i: f"{run.tank_name(i)} ({i})")
    st.plotly_chart(charts.storage_compare(runs_to_plot, tid, dark=dark), width="stretch")

else:  # Technical
    tech = st.radio("Technical view", ["Agent messages", "Shared notice board", "Experiments"],
                    horizontal=True, label_visibility="collapsed", key="tech_view")

    if tech == "Agent messages":
        if not len(run.messages):
            st.info("No agent messages — in the uncoordinated baseline, villages act independently.")
        else:
            msgs = run.messages
            a, b, c = st.columns(3)
            protos = a.multiselect("Protocol", sorted(msgs.protocol.unique()))
            perfs = b.multiselect("Performative", sorted(msgs.performative.unique()))
            senders = c.multiselect("Sender", sorted(msgs.sender.unique()))
            lo_d, hi_d = int(msgs.tick.min() - run.s0), int(msgs.tick.max() - run.s0)
            lo, hi = st.slider("Season-day range", lo_d, hi_d, (lo_d, hi_d)) if hi_d > lo_d else (lo_d, hi_d)
            f = msgs[(msgs.tick - run.s0).between(lo, hi)]
            for col, vals in (("protocol", protos), ("performative", perfs), ("sender", senders)):
                if vals:
                    f = f[f[col].isin(vals)]
            st.caption(f"Showing {len(f):,} of {len(msgs):,} FIPA-ACL messages")
            st.plotly_chart(charts.message_volume(run, dark=dark), width="stretch")
            st.dataframe(
                f[["tick", "protocol", "performative", "sender", "receivers_txt", "conversation_id", "summary"]]
                .rename(columns={"receivers_txt": "receivers"}),
                hide_index=True, width="stretch", height=320,
            )
            counts = f.groupby("conversation_id").size()
            counts = counts[(counts >= 2) & (counts <= 40)]
            if len(counts):
                conv = st.selectbox("Follow a conversation (sequence diagram)", list(counts.index),
                                    format_func=lambda c_: f"{c_} ({counts[c_]} messages)")
                st.plotly_chart(charts.sequence_diagram(msgs[msgs.conversation_id == conv].sort_values("seq"), dark=dark),
                                width="stretch")

    elif tech == "Shared notice board":
        if not run.blackboard:
            st.info("No shared blackboard in the uncoordinated baseline.")
        else:
            day = st.slider("Inspect blackboard at season day", int(-run.s0), int(run.n_ticks - run.s0 - 1), 0)
            bb = run.blackboard[min(len(run.blackboard) - 1, day + run.s0)]
            alive = sum(1 for v in bb["directory"].values() if v.get("alive"))
            bcols = st.columns(4, gap="small")
            bcols[0].markdown(f'<div class="kpi-box"><div class="kl">Cascade Mode</div><div class="kv">{html.escape(bb["mode"])}</div></div>', unsafe_allow_html=True)
            bcols[1].markdown(f'<div class="kpi-box hero-dark"><div class="kl">Phase</div><div class="kv">{html.escape(bb["phase"])}</div></div>', unsafe_allow_html=True)
            bcols[2].markdown(f'<div class="kpi-box"><div class="kl">Agents Online</div><div class="kv">{alive} / {len(bb["directory"])}</div></div>', unsafe_allow_html=True)
            bcols[3].markdown(f'<div class="kpi-box"><div class="kl">Transfers</div><div class="kv">{len(bb["transfers"])}</div></div>', unsafe_allow_html=True)

            t1, t2, t3, t4 = st.tabs(["Tank states", "Kanna agreements", "Alerts & transfers", "Directory & JSON"])
            with t1:
                ts = pd.DataFrame(bb["tank_states"].values())
                if len(ts):
                    st.dataframe(ts.round(2), hide_index=True, width="stretch")
            with t2:
                for fid, ag in bb["agreements"].items():
                    items_txt = ", ".join(f"{i['crop_id']} ({i['area_ha']:.1f} ha)" for i in ag["plan"]["items"])
                    st.markdown(f"**{fid}** → {ag['tank_id']} · {ag['committed_volume_m3']:,.0f} m³ · {items_txt}")
                if not bb["agreements"]:
                    st.caption("No agreements posted yet at this day.")
            with t3:
                st.dataframe(pd.DataFrame(bb["alerts"]), hide_index=True, width="stretch") if bb["alerts"] else st.caption("No alerts.")
                st.dataframe(pd.DataFrame(bb["transfers"]), hide_index=True, width="stretch") if bb["transfers"] else st.caption("No transfers.")
            with t4:
                st.json(bb["directory"], expanded=False)
                st.download_button("Download blackboard snapshot", json.dumps(bb, indent=1), f"blackboard_day{day}.json")

    else:
        exp = RUNS / "experiments"
        suites = sorted(p for p in exp.glob("*") if (p / "results.csv").exists()) if exp.exists() else []
        if not suites:
            st.info("No experiment suite found. Run `python -m tankmas.experiments --seeds 5` first.")
        else:
            s = st.selectbox("Experiment suite", suites, format_func=lambda p: p.name)
            df = pd.read_csv(s / "results.csv")
            st.caption(f"{df.seed.nunique()} seeds × {df.scenario.nunique()} scenarios × {df.strategy.nunique()} strategies")
            c_s, c_m = st.columns(2)
            scen = c_s.selectbox("Scenario", sorted(df.scenario.unique()),
                                 format_func=lambda x: SITUATIONS.get(x, (x, ""))[0])
            metric = c_m.selectbox("Metric", list(METRIC_LABELS.keys()), format_func=lambda k: METRIC_LABELS.get(k, k))
            sub = df[df.scenario == scen].drop(columns=["scenario"]).groupby("strategy").agg(["mean", "std"])
            order = [st_k for st_k in ["uncoordinated", "mas", "mas-nocnp", "mas-nowarn"] if st_k in sub.index]
            sub = sub.loc[order]
            err_c = charts.DARK_INK if dark else charts.INK
            fig = go.Figure(go.Bar(
                x=[charts.STRATEGY_NAMES.get(st_k, st_k) for st_k in sub.index],
                y=sub[(metric, "mean")],
                error_y=dict(type="data", array=sub[(metric, "std")].fillna(0), color=err_c),
                marker_color=[charts.STRATEGY_COLORS.get(st_k, charts.SAND) for st_k in sub.index],
            ))
            fig.update_layout(title=f"{METRIC_LABELS[metric]} (mean ± std, {df.seed.nunique()} seeds)", showlegend=False)
            st.plotly_chart(charts._style(fig, 360, dark=dark), width="stretch")
            with st.expander("Full statistical results report"):
                st.markdown((s / "results.md").read_text())
