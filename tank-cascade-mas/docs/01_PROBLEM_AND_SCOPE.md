# 01 — Problem and Scope

## 1.1 The real-world problem

Sri Lanka's dry zone (North Central, North Western, parts of Eastern/Uva provinces) is
irrigated by thousands of small village tanks (*wewa*) linked into **tank cascades**
(*ellangawa*): chains of tanks along a small watershed where the spill and drainage of an
upstream tank feed the next tank downstream. Roughly 18,000 tanks survive, of which
around 10,000–14,000 are still used for irrigation.

Recurring problems that this project targets:

- **Unreliable Yala-season water.** Many village tanks fill only in Maha (NE monsoon);
  farmers frequently cannot cultivate in Yala or inter-seasons because storage is
  insufficient or allocated badly.
- **Uncoordinated decisions.** Each tank's Farmer Organisation (FO) plans its season in
  isolation. Upstream use and releases change what downstream tanks receive, but nobody
  plans for the cascade as a whole. Head-end tanks/farmers tend to do well, tail-end ones
  suffer.
- **Spills and floods.** Intense rainfall (e.g., Cyclone Ditwah, Nov 2025) fills upstream
  tanks quickly; uncoordinated spills cascade downstream, breach bunds and damage newly
  planted crops, while useful water is lost.
- **Drought response is manual and late.** Traditional mechanisms such as *bethma*
  (temporarily sharing a reduced cultivable area among all landholders) are decided late
  or not at all.
- **Institutional push:** recent climate-resilience programmes are creating **Cascade
  Management Committees** and cascade management plans — i.e., there is now an
  institutional "coordinator" that a decision-support MAS can serve.

## 1.2 Why a Multi-Agent System (justification for the report)

A tank cascade is a textbook **complex system** (CM 3630, Topic 1):

| Complex-system feature | How it appears in a cascade |
|---|---|
| Interconnected | Tanks linked by spill/drainage channels; FOs share the same water |
| Distributed | Tanks, FOs, officials and sensors are spread across villages |
| Dynamic | Storage, rainfall, crop stage and demand change every day |
| Uncertain | Rainfall, evaporation, farmer behaviour and sensor readings are uncertain |

Consequences we must design for and *demonstrate*:

- **Butterfly effect** — a release or spill decision at a head tank changes outcomes at the tail.
- **Emergent property** — cascade-level fairness and water productivity emerge from local
  negotiation; no agent computes them directly.
- **Self-organisation / robustness** — if one agent fails, the rest re-organise (loosely
  coupled network); new tanks can join (extensibility).
- **Multiple ways to reach the goal** — crop switching, staggered planting, transfers, bethma.

A single centralised optimiser needs perfect information and one owner — neither exists
in reality (FOs are autonomous; information is local). The MAS keeps decisions local,
uses message passing instead of a monolithic algorithm, and still lets a coordinator
enforce global constraints (hybrid architecture, Topic 3/5).

## 1.3 Goals

G1. Simulate a configurable tank cascade (daily water balance, rainfall, crops) for a full season.
G2. Implement agents for tanks, FOs, weather and the cascade coordinator that negotiate a
    seasonal plan and run daily/rotational irrigation operations.
G3. Implement the interaction protocols in `docs/04` (planning negotiation, contract-net
    water transfer, spill warning, drought/bethma, agent failure handling).
G4. Compare the MAS against (a) an **uncoordinated** baseline and (b) a **centralised
    optimiser** baseline across normal, drought, flood and failure scenarios.
G5. Run the same agents on a real agent platform (**SPADE / XMPP**) to show genuine
    distributed agents, not just a simulation loop.
G6. Provide a dashboard: cascade map, storage curves, crop status and a live
    "message space" (blackboard + message log).

## 1.4 Non-goals

- Not a calibrated hydrological model of a specific real cascade (parameters are
  plausible placeholders; a real cascade can be plugged in via config later).
- No real sensor hardware; sensors are simulated with noise.
- Not a farmer-facing production app; the LLM advisor (optional) is a demo.
- No financial transactions or legal water rights adjudication.

## 1.5 Users / stakeholders modelled

| Stakeholder | Represented by |
|---|---|
| Village tank (physical asset + sluice operator) | `TankAgent` |
| Farmer Organisation of a tank's command area | `FarmerOrgAgent` |
| Cascade Management Committee / Agrarian Development officer | `CascadeCoordinatorAgent` |
| Department of Meteorology / forecast source | `WeatherAgent` |
| Field monitoring (optional mobile agent) | `MonitorAgent` |
| Farmer helpdesk (optional LLM) | `AdvisorAgent` |

## 1.6 Task-environment classification (Topic 2)

| Dimension | Value | Reason |
|---|---|---|
| Observability | Partially observable | Noisy level sensors, uncertain forecasts, FO-private crop info |
| Determinism | Stochastic | Rainfall and evaporation are random |
| Episodic/Sequential | Sequential | Today's release affects storage for the rest of the season |
| Static/Dynamic | Dynamic | Rain and crops change while agents deliberate |
| Discrete/Continuous | Continuous (discretised to daily ticks) | Volumes and areas are continuous |
| Agents | Multi-agent, cooperative with self-interest | Shared cascade goal, but FOs compete for water (CMAS + SMAS elements) |

## 1.7 Glossary

| Term | Meaning |
|---|---|
| Wewa | Tank / small reservoir |
| Ellangawa | Tank cascade |
| Sorowwa | Sluice (controlled outlet for irrigation) |
| Pitawana / vana | Spillway |
| Command area | Paddy/OFC land irrigated by a tank |
| Dead storage | Volume below the sluice sill; cannot be released |
| Maha | Main season, NE monsoon, ~Oct–Mar |
| Yala | Minor season, ~Apr–Sep, usually water-scarce in the dry zone |
| Kanna meeting | Pre-season cultivation meeting deciding dates, extent, crops and water issues |
| Bethma | Temporary sharing of a reduced cultivable area (usually nearest the tank) among all landholders during shortage |
| FO | Farmer Organisation |
| OFC | Other Field Crops (e.g., green gram, cowpea, big onion, chilli) |
| ASC / ADC | Agrarian Service / Development Centre |
| CMC | Cascade Management Committee |
| Rotation | Water issued to fields in turns every N days |
| Return flow | Drainage from an upstream command area that reaches the downstream tank |

## 1.8 References (for the report; verify before citing)

- World Bank (2023) feature on rehabilitating tank cascades / CSIAP and Cascade Management Committees.
- IFAD (2026) *Water Surface Maps to Manage Ancient Tank Cascade Systems in Sri Lanka* (technical note).
- IWMI (2023) *Governance Issues for Sustainable Management of Village Irrigation in the Dry Zone of Sri Lanka*.
- Somaratne et al. (2005) *Small tank cascade systems in Walawe River Basin*, IWMI Working Paper 92.
- FAO Irrigation & Drainage Paper 56 (crop evapotranspiration) and Paper 33 (yield response to water).
- Wooldridge (2004) *An Introduction to MultiAgent Systems*; Russell & Norvig (2020) *AIMA* 4th ed.
- FIPA ACL / Contract Net Interaction Protocol specifications (fipa.org).
- SPADE documentation (spade-mas.readthedocs.io).
