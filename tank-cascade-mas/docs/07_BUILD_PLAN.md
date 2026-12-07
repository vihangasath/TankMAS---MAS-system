# 07 — Build Plan (implement in this order)

Each milestone: build → tests → `ruff check .` → short summary appended to
`docs/PROGRESS.md` (what was built, decisions, known gaps). Do not start the next
milestone until acceptance criteria pass. Suggested prompts to paste into Claude Code are
given for each milestone.

---

## M0 — Scaffold
- `pyproject.toml` (docs/05 §5.3), package layout (docs/05 §5.2), `README.md`, `.gitignore`
  (`runs/`, `.venv/`), `ruff` config, empty `docs/DECISIONS.md` and `docs/PROGRESS.md`.
- Typer CLI stubs `tankmas.run` and `tankmas.experiments`.

**Accept:** `uv sync` (or `pip install -e .[dev]`) works; `pytest -q` runs (0 tests ok);
`python -m tankmas.run --help` prints usage.

> Prompt: "Read CLAUDE.md and docs/05. Do milestone M0 from docs/07."

## M1 — Domain models and physics
- `domain/ontology.py` (docs/02 §2.1), `config.py` loaders for cascade/crops/climate/scenario.
- `domain/hydrology.py`: area–capacity, `step_tank()` with all terms.
- `domain/crops.py`: Kc curve, NIR/GIR, relative ET accumulation, yield response.
- `domain/rainfall.py`: Markov-gamma generator, scale, extreme events, CSV loader.
- `domain/forecast.py`: 7-day noisy forecast, tercile outlook, ensemble.
- Config files from docs/02 (demo cascade, crops, climate).

**Accept:**
- `test_hydrology.py`: mass balance closes (1e-6 m³); release never breaches dead storage;
  spill only when over capacity.
- `test_rainfall.py`: over 200 simulated years, monthly means within ±10% of config;
  same seed ⇒ same series.
- `test_crops.py`: Kc piecewise correct; paddy_105 GIR for a full season in the 11,000–19,000 m³/ha
  range with placeholder climate in Yala (sanity check, not a truth claim).

> Prompt: "Do M1 in docs/07 using docs/02 as the spec. Tests first."

## M2 — World, runner and uncoordinated baseline (B0)
- `world/world.py` (true state, percepts with noise from `sensors.py`, `apply(actions)`, `step()`).
- `baselines/uncoordinated.py` (B0 rules in docs/06 §6.2), run loop without messaging.
- `metrics/metrics.py` (all metrics in docs/06 §6.3 that don't need messages).
- `run.py` writes outputs in docs/05 §5.6.

**Accept:** `python -m tankmas.run --scenario config/scenarios/s2_dry_yala.yaml --strategy uncoordinated --seed 1`
produces all output files; `test_world_mass_balance.py` passes for whole cascade incl. links,
lags and losses.

## M3 — Messaging + Tank, FarmerOrg, Weather brains + rotational operations (P1, P3)
- `messaging/acl.py`, `content.py`, `bus.py` (InProcBus), `logger.py`.
- `agents/brains/base.py` (Brain protocol, AgentContext), `tank.py`, `farmer_org.py`, `weather.py`.
- `agents/inproc/runtime.py` (tick loop docs/04 §4.2).
- Temporary: each FO uses a fixed plan (100% paddy_90) so P3 can be tested before P2 exists.

**Accept:** `test_bus_determinism.py` (two runs same seed ⇒ identical messages.jsonl hash);
P3 test: when tank is short, allocations are pro-rata to commitments and reserve is never breached.

## M4 — Coordinator, blackboard and Digital Kanna planning (P2)
- `coordination/blackboard.py`, `coordination/kanna.py`, `agents/brains/coordinator.py`.
- FarmerOrg candidate-plan generation, utility, relaxation (docs/03 §3.2).
- Tank `dependable_supply` with Q75 Monte Carlo and `feasibility`.
- Equity-floor check and fallback proportional bethma.

**Accept:** `test_kanna_protocol.py`:
- S1 reaches agreement in ≤ 3 rounds for seed 1.
- S2: at least one FO adopts OFC or bethma; no agreement violates reserve;
  deadlock case (forced by tiny storage fixture) ends with fallback after `max_rounds`.
- `--strategy mas` runs end-to-end for S1 and S2.

## M5 — Contract-net transfers, spill warnings, drought (P4, P5, P6)
- `coordination/contract_net.py`, `alerts.py`; brain behaviours per docs/04.
- Pass-through accounting for intermediate tanks.

**Accept:**
- `test_contract_net.py`: deficit T5 receives a transfer from a surplus upstream tank; net
  volume = offer × (1 − loss)^links; arrival delayed by Σ lags; no double-pledging.
- `test_spill_warning.py`: in S3, warning reaches T5 before the flood wave; downstream
  pre-release occurs; spill-induced reserve/bund metrics improve vs MAS-noWarn for seed 1.
- `test_drought_bethma.py`: drought mode triggers below threshold, FOs reduce demand.

## M6 — Baseline B1, ablations, experiment runner and figures
- `baselines/central_lp.py` (PuLP), strategies `mas-nocnp`, `mas-nowarn`.
- `experiments.py`: run suite from `config/experiments/main_suite.yaml`, parallel with
  `concurrent.futures.ProcessPoolExecutor`, aggregate to parquet, generate figures 3–9 of
  docs/06 §6.5 (plotly → PNG via kaleido if available, else HTML) and a markdown results table.

**Accept:** `python -m tankmas.experiments --suite config/experiments/main_suite.yaml --seeds 5`
completes and writes figures + `results.md`. B1 income ≥ MAS income for every seed (sanity;
if not, investigate and document).

## M7 — SPADE runtime (real distributed agents)
- `agents/spade/shells.py`, `agents/spade/runtime.py`, ClockAgent; embedded XMPP server.
- `--transport spade` flag in `run.py`.

**Accept:** `test_spade_parity.py` (marked `slow`): S1 seed 1 via SPADE vs InProc —
identical agreements; net income within 0.1%; message counts equal (excluding SPADE
presence/clock messages). Document any SPADE-version quirks in DECISIONS.md.

## M8 — Dashboard
- Pages in docs/05 §5.7 including the message-space conversation view.

**Accept:** `streamlit run src/tankmas/dashboard/app.py` opens; selecting a run shows the
animated cascade map, tank and FO charts, message table and blackboard for any day.

## M9 — Resilience and extensibility (P7, S4, S5)
- Presence/heartbeat, AgentDown handling, default schedules, join protocol.

**Accept:** `test_presence_failure.py`: in S4 the season completes, reserve never breached,
coordinator logs AgentDown and recovery; S5 run shows T6 in directory and agreements.
Experiment figure 7 generated.

## M10 — Optional extensions
- **AdvisorAgent** (docs/03 §3.6): `pip install -e .[llm]`; dashboard "Ask the advisor" box;
  Sinhala/Tamil/English advisories; template fallback without API key. Add unit test that it
  never emits PROPOSE/ACCEPT or actions.
- **MonitorAgent** (docs/03 §3.5): mobile agent with lifecycle, navigation, security; in SPADE
  run hosts as separate agent containers/processes; inject sensor drift at T4 and show detection.
- Real-data hook: load a CHIRPS rainfall CSV and a real cascade YAML.

---

## Report support checklist (for the CM 3630 write-up)

- [ ] Problem + complex-system justification (docs/01 §1.2)
- [ ] PEAS tables (docs/03) and task-environment table (docs/01 §1.6)
- [ ] Ontology diagram (docs/02 §2.1)
- [ ] Architecture: Request/Resource/Coordinator + hybrid (docs/03 §3.7, docs/05 §5.1)
- [ ] Protocol sequence diagrams (docs/04)
- [ ] Communication / coordination / negotiation each with an example from `messages.jsonl`
- [ ] Emergent behaviour + butterfly effect evidence (S2 equity, S3 spill wave)
- [ ] Robustness + extensibility evidence (S4, S5)
- [ ] MAS vs B0 vs B1 results + honest limitations (placeholder parameters, simplified crop model)
