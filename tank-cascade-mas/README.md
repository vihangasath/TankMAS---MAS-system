# TankMAS — Tank-Cascade Water-Sharing Multi-Agent System

CM 3630 Multi-Agent Systems project. Autonomous agents for each village **tank**, **Farmer Organisation**, the **weather
service** and the **Cascade Management Committee** negotiate a seasonal cultivation plan (a digital *kanna* meeting),
run rotational irrigation, transfer water by contract-net, warn each other of spills and respond to drought (*bethma*).
Read `CLAUDE.md` and `docs/` for the full design; deviations are in `docs/DECISIONS.md`.

**Demo Video:** [Watch on YouTube](https://youtu.be/4GlR3GRRlkU)

## Demo in 5 commands

```bash
uv sync --extra dev                                   # 1. install (Python 3.11/3.12)
python -m tankmas.run --scenario config/scenarios/s2_dry_yala.yaml --strategy mas --seed 1      # 2. one run
python -m tankmas.run --scenario config/scenarios/s2_dry_yala.yaml --strategy uncoordinated     # 3. baseline
python -m tankmas.experiments --seeds 5               # 4. Monte-Carlo suite + figures (runs/experiments/main_suite)
streamlit run src/tankmas/dashboard/app.py            # 5. dashboard
```

(Prefix with `.venv/bin/` or `uv run` if the venv is not activated.)

## Dashboard
Overview (KPIs vs. baseline, seasonal plans, key events) · **animated cascade map** · tank water balance · FO crop status ·
**message space** (filters + per-conversation sequence diagram) · blackboard at any day · strategy comparison · experiment results.
You can launch new simulations from the sidebar.

## Scenarios and strategies
S1 normal Maha · S2 dry Yala · S3 extreme rain · S4 agent failure + rejoin · S5 new tank joins.
Strategies: `uncoordinated` (B0), `mas`, `mas-nocnp` (no contract-net), `mas-nowarn` (no spill warnings).

## Layout
`src/tankmas/{domain,world,messaging,coordination,agents,baselines,metrics,dashboard}` · `config/` YAML · `tests/` · `runs/` outputs.
Rules: brains are pure; the World is not an agent; seeded determinism; explicit units; mass balance tested.

```bash
pytest -q && ruff check .
```
