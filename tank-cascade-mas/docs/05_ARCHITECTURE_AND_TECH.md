# 05 — Architecture and Technology

## 5.1 Layered architecture

```
┌──────────────────────────────────────────────────────────────┐
│ Dashboard (Streamlit)  — reads runs/<id>/*.jsonl, parquet      │
├──────────────────────────────────────────────────────────────┤
│ Runner / Experiments  — scenarios, strategies, Monte Carlo     │
├───────────────────────────┬──────────────────────────────────┤
│ Transport: InProcBus      │ Transport: SPADE (XMPP)            │
│ (deterministic, tests)    │ (real distributed agents)          │
├───────────────────────────┴──────────────────────────────────┤
│ Agent shells  (inproc/*, spade/*)                              │
├──────────────────────────────────────────────────────────────┤
│ Agent brains (pure): Tank, FarmerOrg, Coordinator, Weather...  │
│ Protocol helpers: kanna, contract_net, spill, drought, presence │
├──────────────────────────────────────────────────────────────┤
│ Domain: ontology, hydrology, crops, rainfall, forecasts         │
├──────────────────────────────────────────────────────────────┤
│ World (true state, applies actions, emits noisy percepts)       │
└──────────────────────────────────────────────────────────────┘
```

Architecture style (for the report): **hybrid** — orchestration by the Coordinator during
planning; peer-to-peer contract-net and warnings during operations; blackboard for shared
state (Topic 3 implementation architectures).

## 5.2 Repository layout

```
tank-cascade-mas/
├── CLAUDE.md
├── README.md
├── pyproject.toml
├── config/
│   ├── cascades/demo_cascade.yaml
│   ├── crops.yaml
│   ├── climate/dry_zone_placeholder.yaml
│   ├── scenarios/
│   │   ├── s1_normal_maha.yaml
│   │   ├── s2_dry_yala.yaml
│   │   ├── s3_extreme_rain.yaml
│   │   ├── s4_agent_failure.yaml
│   │   └── s5_new_tank_joins.yaml
│   └── experiments/main_suite.yaml
├── src/tankmas/
│   ├── __init__.py
│   ├── run.py                    # CLI: single run
│   ├── experiments.py            # CLI: Monte Carlo suite + figures
│   ├── config.py                 # YAML → pydantic settings
│   ├── domain/
│   │   ├── ontology.py
│   │   ├── hydrology.py          # tank water balance, area-capacity
│   │   ├── crops.py              # Kc curve, NIR/GIR, yield response
│   │   ├── rainfall.py           # Markov-gamma generator, CSV loader, events
│   │   └── forecast.py
│   ├── world/
│   │   ├── world.py              # true state, step(), apply(actions), percepts()
│   │   └── sensors.py            # noise models
│   ├── messaging/
│   │   ├── acl.py
│   │   ├── content.py
│   │   ├── bus.py                # InProcBus
│   │   └── logger.py             # JSONL message log
│   ├── coordination/
│   │   ├── blackboard.py
│   │   ├── kanna.py              # P2 state machine helpers
│   │   ├── contract_net.py       # P4 initiator/participant helpers
│   │   ├── alerts.py             # P5/P6
│   │   └── presence.py           # P7
│   ├── agents/
│   │   ├── brains/{base,tank,farmer_org,coordinator,weather,monitor,advisor}.py
│   │   ├── inproc/runtime.py     # tick loop over InProcBus
│   │   └── spade/{shells,runtime}.py
│   ├── baselines/
│   │   ├── uncoordinated.py      # B0
│   │   └── central_lp.py         # B1 (perfect-information LP)
│   ├── metrics/{metrics.py,report.py}
│   └── dashboard/app.py
├── tests/
│   ├── test_hydrology.py  test_crops.py  test_rainfall.py
│   ├── test_world_mass_balance.py
│   ├── test_bus_determinism.py
│   ├── test_kanna_protocol.py  test_contract_net.py  test_spill_warning.py
│   ├── test_drought_bethma.py  test_presence_failure.py
│   └── test_spade_parity.py      # marked slow
├── runs/                          # outputs (gitignored)
└── docs/
```

## 5.3 Dependencies (`pyproject.toml`)

```toml
[project]
name = "tankmas"
requires-python = ">=3.11,<3.13"
dependencies = [
  "pydantic>=2.6", "numpy>=1.26", "pandas>=2.2", "pyyaml>=6", "networkx>=3.2",
  "pulp>=2.8", "plotly>=5.20", "streamlit>=1.35", "typer>=0.12", "pyarrow>=15",
  "spade>=4.1,<5",
]
[project.optional-dependencies]
llm = ["anthropic>=0.40"]
dev = ["pytest>=8", "pytest-asyncio>=0.23", "ruff>=0.5"]
```

Notes:
- Pin SPADE to 4.x (5.x is in beta). SPADE 4 ships an embedded XMPP server
  (`spade.run(main(), embedded_xmpp_server=True)`, or run `spade run` in a separate terminal).
  Check the installed version's docs if the API differs and record it in `docs/DECISIONS.md`.
- Use `typer` for CLIs.

## 5.4 Runtime A — InProcBus (default)

- Single process, synchronous tick loop described in docs/04 §4.2.
- Each agent has a FIFO mailbox; `bus.send(msg)` enqueues to receivers; broadcast `*`
  expands to the directory.
- Deterministic ordering, no threads. This is what tests and Monte Carlo use.

## 5.5 Runtime B — SPADE (real agents)

- One `spade.agent.Agent` per brain; JID `tank_T3@localhost`, password from config.
- Behaviours:
  - `CyclicBehaviour` *Inbox*: receive → `brain.on_message` → send outgoing.
  - Template filters by `protocol` metadata where useful.
- A `ClockAgent` drives ticks: broadcast `TICK t` (+ percepts from `World`, which lives in the
  runner process), collect `tick-done` from all agents, then apply actions and step World.
- Start with `spade.run(main(), embedded_xmpp_server=True)`.
- Optional: enable SPADE's web interface on each agent for the demo (`agent.web.start(port=...)`).
- **Parity requirement:** with the same seed, SPADE run outcomes must match InProc (docs/07 M7).
  To achieve this, SPADE shells must buffer messages per tick and hand them to the brain in the
  same sorted order as InProcBus.

## 5.6 Outputs per run (`runs/<run_id>/`)

| File | Content |
|---|---|
| `config_resolved.yaml` | full config + seed + git hash |
| `world_daily.parquet` | per tank per day: all water-balance terms |
| `fo_daily.parquet` | per FO per day: demand, delivered, relative ET, status |
| `messages.jsonl` | every ACL message |
| `blackboard.jsonl` | blackboard snapshot per tick |
| `agreements.json` | final SeasonAgreements |
| `metrics.json` | KPIs from docs/06 |

## 5.7 Dashboard (`streamlit run src/tankmas/dashboard/app.py`)

Pages:
1. **Cascade map** — networkx graph; node colour = storage fraction, size = capacity; edge
   width = flow; animated by a day slider; icons for alerts (spill / drought / agent down).
2. **Tanks** — storage vs. dead+reserve lines, inflow/spill/release stacked bars.
3. **Farmer Organisations** — crop plan, relative ET, estimated yield, net income; head vs tail.
4. **Message space** — filterable table of `messages.jsonl` (protocol, performative, sender),
   per-conversation sequence view (render the conversation as a mermaid sequence diagram),
   message counts per protocol per day.
5. **Blackboard** — current snapshot at selected day.
6. **Compare strategies** — load an experiment suite and show docs/06 figures.

## 5.8 Coding conventions

- Type hints everywhere; `ruff` default rules + `I` (isort).
- No print statements in library code — use `logging` with agent id in the logger name.
- Pure functions for physics (`hydrology.step_tank(state, inputs, spec) -> (state, terms)`).
- Config validated at load; fail fast with clear errors.
- Keep each module < ~400 lines; split otherwise.
