# CLAUDE.md — Tank Cascade Water-Sharing Multi-Agent System (TankMAS)

This file is the entry point for Claude Code. Read it fully before writing any code,
then read the files in `docs/` **in numeric order**.

## 1. What we are building

A **multi-agent system (MAS)** that helps village tank cascades in Sri Lanka's dry zone
share irrigation water fairly and efficiently across a season (Yala or Maha).

Each tank, each Farmer Organisation (FO), the weather service and the Cascade
Management Committee is represented by an autonomous software agent. The agents
communicate, coordinate and negotiate (FIPA-ACL style messages) to agree on a seasonal
cultivation plan (the digital equivalent of the *kanna* meeting), schedule
irrigation releases, transfer water between tanks, warn each other of spills/floods
and respond to drought (including *bethma* land sharing).

It is an academic project for **CM 3630 – Multi-Agent Systems** (BSc Hons in AI). The
design deliberately demonstrates the course concepts: complex systems (interconnected,
distributed, dynamic, uncertain), agent types (model-based, goal-based, utility-based,
BDI), PEAS, communication / coordination / negotiation, blackboard, contract-net,
ontology-based design, emergent behaviour, the butterfly effect, robustness and
extensibility. Keep those concepts visible in code names, logs and the dashboard.

## 2. Document map (read in this order)

| File | Purpose |
|---|---|
| `docs/01_PROBLEM_AND_SCOPE.md` | Real-world problem, goals, non-goals, glossary, mapping to course concepts |
| `docs/02_DOMAIN_MODEL_AND_ONTOLOGY.md` | Ontology, hydrology (water balance) equations, crop water model, config schemas, demo cascade |
| `docs/03_AGENTS.md` | Every agent: type, PEAS, beliefs, goals, behaviours, decision logic |
| `docs/04_INTERACTION_PROTOCOLS.md` | ACL message format and the 7 protocols with sequence diagrams |
| `docs/05_ARCHITECTURE_AND_TECH.md` | Tech stack, repo layout, transports (in-process + SPADE), clock, logging, dashboard |
| `docs/06_SCENARIOS_AND_EVALUATION.md` | Scenarios, baselines, metrics, experiments, figures for the report |
| `docs/07_BUILD_PLAN.md` | Milestones M0–M10 with acceptance criteria — **implement in this order** |

If two documents disagree, the more specific one wins
(`04` > `03` > `02` > `01` for message details; `02` for equations; `07` for order of work).
Record any deliberate deviation in `docs/DECISIONS.md` (create it if missing) with date + reason.

## 3. Golden rules

1. **Brains are pure.** All agent decision logic lives in `src/tankmas/agents/brains/`
   as plain Python classes with no SPADE / network imports. A brain receives
   percepts and messages and returns messages/actions. Transports (in-process bus,
   SPADE/XMPP) are thin wrappers. This keeps logic testable and deterministic.
2. **The World is not an agent.** True hydrological state lives in `World`
   (`src/tankmas/world/`). Agents only see it through noisy *percepts* (sensors) and
   change it only through *actions* (sluice releases). Never let an agent read `World`
   directly.
3. **Determinism.** Every run takes a `seed`. Same config + seed + transport=`inproc`
   ⇒ identical results. Use `numpy.random.Generator` passed down explicitly; no global RNG.
4. **Units are explicit.** Volumes in m³, areas in ha, depths in mm, time step = 1 day.
   1 mm over 1 ha = 10 m³. Put unit suffixes in names (`storage_m3`, `area_ha`, `rain_mm`).
5. **Mass balance must close.** A test asserts that, for every tank and the whole
   cascade, `ΔS = inflows − outflows` within 1e-6 m³ every day.
6. **Config, not constants.** All physical/crop/economic numbers come from YAML in
   `config/`. Numbers in the docs are *placeholders* unless marked otherwise.
7. **Every message is logged** (JSONL) with tick, conversation id, performative and
   protocol — the dashboard's "message space" and the report depend on it.
8. **Tests first for domain code** (hydrology, crop demand, metrics, protocols).
   Run `pytest -q` and `ruff check .` before declaring a milestone done.
9. Do not add new agent types or protocols without updating `docs/03` / `docs/04`.
10. Keep the optional LLM advisor **advisory only** — it never makes allocation decisions.

## 4. Tech stack (summary — details in docs/05)

- Python 3.11 or 3.12, `uv` (or pip) + `pyproject.toml`
- `pydantic` v2 (ontology + message content), `numpy`, `pandas`, `pyyaml`, `networkx`
- `spade>=4.1,<5` for the real MAS run (has an embedded XMPP server:
  `spade.run(main(), embedded_xmpp_server=True)` or `spade run` CLI)
- `pulp` (or `scipy.optimize`) for the centralised LP baseline
- `streamlit` + `plotly` for the dashboard
- `pytest`, `ruff`
- Optional: `anthropic` SDK for the LLM Advisor agent (milestone M10)

## 5. Commands (create these as you build)

```bash
uv sync                                   # install
pytest -q                                 # tests
ruff check . && ruff format .             # lint/format
python -m tankmas.run --scenario config/scenarios/s1_normal_maha.yaml --strategy mas --transport inproc --seed 1
python -m tankmas.run --scenario config/scenarios/s2_dry_yala.yaml --strategy uncoordinated
python -m tankmas.experiments --suite config/experiments/main_suite.yaml   # Monte Carlo + figures
python -m tankmas.run --scenario config/scenarios/s1_normal_maha.yaml --transport spade   # real XMPP agents
streamlit run src/tankmas/dashboard/app.py
```

## 6. Definition of done for the whole project

- All milestones M0–M9 in `docs/07_BUILD_PLAN.md` pass their acceptance criteria.
- `python -m tankmas.experiments` regenerates every table/figure listed in `docs/06`.
- The SPADE run and the in-process run of the same scenario/seed produce the same
  seasonal outcome (within the tolerance in docs/07, M7).
- README explains how to run a demo in under 5 commands.
