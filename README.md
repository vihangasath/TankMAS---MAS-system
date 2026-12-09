# TankMAS — Tank-Cascade Water-Sharing Multi-Agent System

**TankMAS** is a Multi-Agent System (MAS) built for **CM 3630 – Multi-Agent Systems** (BSc Hons in Artificial Intelligence) that coordinates seasonal crop planning, rotational irrigation, inter-tank water transfers, flood early warnings, and drought response across Sri Lanka's dry-zone village tank cascades (*ellangawa*).

In an *ellangawa*, upstream tank drainage and spills feed downstream reservoirs. When Farmer Organisations (FOs) plan in isolation during scarce seasons, blind paddy planting exhausts storage, violates drinking-water reserves, starves tail-end villages, and amplifies unwarned monsoon spills. TankMAS models each physical and institutional stakeholder as an autonomous software agent communicating over FIPA-ACL style protocols and a shared blackboard.

- **Demo Video:** [Watch on YouTube](https://youtu.be/4GlR3GRRlkU)
- **Demo Script:** [TankMAS_Demo_Script_235535N.md](TankMAS_Demo_Script_235535N.md)
- **Package README:** [tank-cascade-mas/README.md](tank-cascade-mas/README.md)

---

## Architecture

![TankMAS Architecture Diagram](TankMAS_Architecture_Diagram_235535N.png)

TankMAS enforces a clean separation between physical hydrology and agent cognition:

- **Isolated Physical World (`World`)** — Tracks daily tank water balances (rainfall, catchment runoff, evaporation, seepage, irrigation releases, spills, and downstream routing with link losses and lag days). Agents never access `World` directly; they receive noisy sensor percepts and act only through sluice release actions.
- **Pure, Deterministic Agent Brains** — All decision logic lives in [`tank-cascade-mas/src/tankmas/agents/brains/`](tank-cascade-mas/src/tankmas/agents/brains/) with seeded RNGs (`ΔS = inflows − outflows` verified per tank per day).
- **FIPA-ACL Message Bus & Blackboard** — Every message is logged to JSONL (`messages.jsonl`) with tick, performative, protocol, and conversation ID, alongside daily blackboard snapshots (`blackboard.jsonl`).

### Agents

| Agent | Role | Agent Type | Key Behaviour |
|---|---|---|---|
| `TankAgent` | Village tank & sluice operator (1 per tank) | Model-based + Goal-based | Kalman-style level smoothing, 50-sample Monte Carlo `Q75` dependable supply, reserve protection, rotational releases, Contract-Net transfers, spill alerts |
| `FarmerOrgAgent` | Command-area Farmer Organisation (1 per FO) | Utility-based (BDI-flavoured) | Evaluates crop mixes (paddy + drought-tolerant OFCs: green gram, cowpea, big onion) and *bethma* extents, relaxes preferences on rejection, abandons failing plots early |
| `CascadeCoordinatorAgent` | Cascade Management Committee | Coordinator / Blackboard | Runs the digital *kanna* meeting, enforces reserve & equity constraints, publishes cascade mode (`NORMAL`, `FLOOD`, `DROUGHT`), handles agent failure/join |
| `WeatherAgent` | Forecast & climate outlook source | Information provider | Broadcasts 7-day noisy rainfall forecasts and seasonal outlook (`BELOW` / `NORMAL` / `ABOVE`) |

### Interaction Protocols (`P1–P7`)

| Protocol | Name | Mechanism |
|---|---|---|
| **P1** | State Publish & Perception | Daily `INFORM` broadcasts of weather forecasts, tank state estimates, and FO crop status to the blackboard |
| **P2** | Digital *Kanna* Planning | Iterated `CFP → PROPOSE → QUERY-IF → ACCEPT/REJECT → CONFIRM` negotiation (up to 8 rounds) with equity rebalancing and fallback *bethma* |
| **P3** | Rotational Issue | Periodic `REQUEST → AGREE / PROPOSE / REFUSE` sluice irrigation deliveries |
| **P4** | Contract-Net Water Transfer | Upstream `CFP → PROPOSE (risk score) → ACCEPT-PROPOSAL → INFORM` surplus transfers with multi-hop pass-through accounting |
| **P5** | Spill / Flood Early Warning | Downstream `INFORM SpillWarning` cascade triggering pre-releases and `FLOOD` mode |
| **P6** | Drought Response (*Bethma*) | `DROUGHT` mode declaration + mid-season `CFP → PROPOSE → CONFIRM` extent scaling |
| **P7** | Presence, Failure & Join | Heartbeat monitoring (`k = 3` ticks), default sluice schedules during outages, and new tank registration |

---

## Cascade, Scenarios & Strategies

The default cascade ([`demo_cascade.yaml`](tank-cascade-mas/config/cascades/demo_cascade.yaml)) models a 5-tank *ellangawa* covering **135 ha** of command area:

`T1 Ihala Wewa (12 ha)` & `T2 Kuda Wewa (8 ha)` → `T3 Meda Wewa (30 ha)` → `T4 Pahala Wewa (25 ha)` → `T5 Maha Wewa (60 ha)`

### Scenarios (`S1–S5`)

- **S1 — Normal Maha:** Baseline rainy season (`rain_scale: 1.0`).
- **S2 — Dry Yala:** Scarce dry season (`rain_scale: 0.6`, `BELOW` outlook), triggering crop switching, *bethma* scaling, and equity balancing.
- **S3 — Extreme Rain:** Maha season with a 320 mm 3-day storm at day 20, demonstrating downstream spill-warning propagation and pre-release (`P5`).
- **S4 — Agent Failure:** Dry Yala where `T3 Meda Wewa` goes offline from day 40 to day 60, demonstrating graceful degradation and recovery (`P7`).
- **S5 — New Tank Joins:** Normal Maha where a restored sixth tank (`T6 Gal Wewa`, +10 ha) joins upstream of `T4` at planning (`145 ha` total).

### Strategies

- `uncoordinated` (`B0`): Every FO plants 100% `paddy_105` with no inter-tank coordination, transfers, or warnings.
- `mas`: Full TankMAS with protocols `P1–P7`.
- `mas-nocnp` / `mas-nowarn`: Ablation variants disabling Contract-Net transfers (`P4`) or spill warnings (`P5`).

### Experiment Highlights (6-Seed Suite)

From [`runs/experiments/main_suite/results.md`](tank-cascade-mas/runs/experiments/main_suite/results.md) (mean across 6 seeds):

- **S2 Dry Yala:** `mas` achieves **Rs 18.24 M** net income with **0.0 ha** crop failure (vs. **Rs 0.73 M** and **50.5 ha** crop failure under `uncoordinated`) and cuts reserve violation days from **104.7** to **30.2**.
- **S3 Extreme Rain:** Enabling `P5` spill warnings cuts uncontrolled spill volume by **58%** (`3.38 M m³` → `1.41 M m³`) and bund-risk tank-days by **81%** (`237.3` → `45.7`) compared to `mas-nowarn`.
- **S4 Agent Failure:** A 20-day outage on `T3` reduces mean net income by only **1.5%** (`Rs 18.24 M` → `Rs 17.96 M`), maintaining **0.0 ha** crop failure.
- **S5 New Tank Joins:** Seamlessly scales to **145.0 ha** cultivated with **0.0 ha** failure and **Rs 56.41 M** net income.

---

## Quick Start

All project code lives inside [`tank-cascade-mas/`](tank-cascade-mas). Requires Python `3.11` or `3.12` and [`uv`](https://docs.astral.sh/uv/).

```bash
cd tank-cascade-mas

# 1. Install dependencies
uv sync --extra dev

# 2. Run a single MAS simulation vs. uncoordinated baseline
uv run python -m tankmas.run --scenario config/scenarios/s2_dry_yala.yaml --strategy mas --seed 1
uv run python -m tankmas.run --scenario config/scenarios/s2_dry_yala.yaml --strategy uncoordinated --seed 1

# 3. Run the Monte-Carlo experiment suite & generate figures
uv run python -m tankmas.experiments --seeds 5

# 4. Launch the interactive Streamlit dashboard
uv run streamlit run src/tankmas/dashboard/app.py
```

Run tests and linter:

```bash
cd tank-cascade-mas
uv run pytest -q && uv run ruff check .
```

---

## Dashboard

The Streamlit web interface (`src/tankmas/dashboard/app.py`) provides:

- **Overview:** Season KPIs vs. uncoordinated baseline, tank health, rainfall trends, and *kanna* plan outcomes.
- **Water Map:** Animated daily cascade topology showing rainfall, tank fullness, releases, and transfers.
- **Village Tanks & Farmer Groups:** Per-tank water balance trajectories, crop plans, *bethma* extents, and head-vs-tail equity.
- **Compare:** Side-by-side comparison across `mas`, `uncoordinated`, `mas-nocnp`, and `mas-nowarn`.
- **Technical Inspector:** Filterable FIPA-ACL message log with sequence diagrams, time-scrubbable Blackboard state, and multi-seed experiment charts.

---

## Repository Layout & Docs

```text
.
├── README.md
├── TankMAS_Architecture_Diagram_235535N.png
├── TankMAS_Demo_Script_235535N.md
├── TankMAS_Demo_Video_235535N.mp4
└── tank-cascade-mas/
    ├── CLAUDE.md                 # Project guidelines & golden rules
    ├── README.md                 # Package quick-start
    ├── pyproject.toml
    ├── config/                   # Cascade, climate, crop, scenario & suite YAMLs
    ├── docs/                     # Design specs (01–07), DECISIONS.md, PROGRESS.md
    ├── runs/                     # Simulation & experiment outputs + figures
    ├── src/tankmas/              # Core simulation, agents, messaging, metrics, dashboard
    └── tests/                    # Unit & protocol test suite
```

For full design specifications and scope notes, see [`tank-cascade-mas/docs/DECISIONS.md`](tank-cascade-mas/docs/DECISIONS.md) and [`tank-cascade-mas/docs/PROGRESS.md`](tank-cascade-mas/docs/PROGRESS.md).
