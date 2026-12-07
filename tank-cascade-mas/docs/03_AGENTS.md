# 03 — Agents

Six agent classes. Four are core (M3–M5); two are optional extensions (M10).
Every agent has a **brain** (pure logic, `agents/brains/`) and a **shell** per transport
(`agents/inproc/`, `agents/spade/`).

Brain interface (implement exactly; see docs/05 for types):

```python
class Brain(Protocol):
    agent_id: str
    def on_start(self, ctx: AgentContext) -> list[Outgoing]: ...
    def on_percept(self, tick: int, percept: Percept) -> list[Outgoing]: ...
    def on_message(self, tick: int, msg: AclMessage) -> list[Outgoing]: ...
    def on_tick_end(self, tick: int) -> list[Action]: ...   # actions applied by World
    def snapshot(self) -> dict: ...                          # beliefs for dashboard/logs
```

`Outgoing` = `AclMessage`; `Action` = e.g. `ReleaseAction(tank_id, irrigation_m3, transfer_m3, transfer_to)`.

---

## 3.1 TankAgent (one per tank) — model-based + goal-based

Represents the tank and its sluice operator.

**PEAS**

| P | Committed allocations delivered; reserve never breached; uncontrolled spill minimised; water lost to spill/evaporation minimised |
|---|---|
| E | Tank, catchment, upstream/downstream links, rainfall |
| A | Sluice release (irrigation, transfer), alerts/messages |
| S | Level gauge, rain gauge, upstream inflow estimate, forecasts (from WeatherAgent), FO requests |

**Beliefs (internal model):** estimated storage (Kalman-style smoothing of noisy readings:
`S_hat = S_pred + 0.5·(reading − S_pred)`), own rating curve, inflow history, forecast,
season commitments, pending transfers in/out, downstream spill capacity (from neighbours' states).

**Goals (priority order):**
1. Keep `S ≥ dead_storage + reserve` (drinking/livestock/environment).
2. Avoid dangerous spills (bund safety) → pre-release when forecast says spill.
3. Deliver committed seasonal allocations (pro-rata if short).
4. Serve extra requests / transfers only from verified surplus.

**Key computations**
- `dependable_supply(horizon)`: `S_hat − dead − reserve + Q75(inflow over horizon)
  − expected evap/seepage + pledged_transfers_in − pledged_transfers_out`.
  `Q75` = 25th-percentile (75% exceedance) inflow from a small Monte Carlo
  (K=50) of the rainfall ensemble through its own water-balance model.
- `feasibility(plan)` = `dependable_supply(season) / seasonal_GIR(plan)`.
- `surplus = dependable_supply − 1.1 · committed_demand` (> 0 ⇒ can offer transfers).
- `spill_risk`: forecast 7-day inflow + `S_hat` > capacity ⇒ alert with expected volume and ETA.

**Behaviours:** publish state every tick (P1), answer feasibility queries (P2), serve
rotational requests (P3), act as contract-net *initiator* when short and *participant*
when it has surplus (P4), issue spill warnings and pre-release (P5), apply drought rules (P6).

---

## 3.2 FarmerOrgAgent (one per FO / command area) — utility-based, BDI-flavoured

Represents the farmers of one command area. Self-interested but socially constrained.

**PEAS**

| P | Net income of members; crop failure avoided; equity among members (bethma) |
|---|---|
| E | Command area fields, crops, its tank, market prices |
| A | Propose/accept crop plans, request water, propose bethma, abandon area |
| S | Field water status reports, tank allocations, weather outlook, prices (config) |

**BDI mapping**
- *Beliefs:* field state per crop item, received allocations, tank feasibility replies, outlook.
- *Desires:* maximise expected net income; cultivate as many members as possible; avoid failure.
- *Intentions:* the adopted `CropPlan` + current irrigation requests.
- *Plan library:* candidate plans (below), relaxation steps, mid-season abandonment rule.

**Candidate plan generation** (deterministic order):
`crop_mix ∈ {100% paddy, 75/25 paddy/OFC, 50/50, 100% OFC}`
× `variety ∈ {paddy_105, paddy_90}` × `extent ∈ {1.0, 0.8, 0.6, 0.4}` (extent < 1 ⇒ bethma)
× `start_offset ∈ {0, 7, 14} days`. OFC = the FO's preferred OFC from config.

**Utility**

```
U(plan) = E[net_income | feasibility f] − λ · income_at_risk
E[net_income] ≈ Σ items area·(Ym·Ya/Ym(f)·price·1000 − cost)
Ya/Ym(f) = 1 − Ky·(1 − min(1, f))
income_at_risk = Σ items area·cost · P(f < 0.6)          (from tank's ensemble, or 0/1 if not provided)
social bonus: + μ · cultivated_fraction (μ from config, default 0.1·max_income)
```

**Relaxation (negotiation strategy)** — on `REJECT_PROPOSAL(deficit_m3)`, choose the
highest-utility candidate whose estimated demand ≤ `previous_demand − deficit_m3`.
Order of preference when ties: shorter variety → later/earlier start aligned with outlook
→ more OFC → lower extent (bethma). Never propose a plan with utility < 0 unless all
others are worse (then propose minimal bethma at extent 0.4).

**Mid-season rule:** if cumulative relative ET for an item < 0.5 and the tank reports no
improvement for 2 rotations, abandon the least valuable item (notify tank: `INFORM abandon`).

---

## 3.3 CascadeCoordinatorAgent (one) — goal-based mediator, owns the blackboard

Represents the Cascade Management Committee. **Not a central optimiser**: it convenes,
mediates and enforces global constraints, falling back to simple rules on deadlock
(hybrid architecture: orchestration for planning, peer-to-peer for operations).

**PEAS**

| P | Agreement reached before season start; equity floor satisfied; reserves protected cascade-wide; few negotiation rounds |
|---|---|
| E | All agents, blackboard, season calendar |
| A | Broadcast CFPs/decisions, post to blackboard, trigger drought/flood mode, apply fallback rules |
| S | Messages from all agents, blackboard, alerts, agent presence |

**Responsibilities**
- Run the seasonal planning protocol (P2) with `max_rounds` (default 8).
- Maintain the **blackboard** (`season, agreements, deficits, surpluses, alerts, transfers`).
  Advertise deficits/surpluses (contracting coordination) so tanks can contract (P4).
- Enforce **global constraints** before finalising:
  - each tank keeps reserve;
  - **equity floor:** no FO's cultivated fraction < `equity_floor` (default 0.4) while another
    > 0.9 if a transfer route (`upstreamOf`) exists → trigger a rebalancing round asking
    surplus tanks to pledge transfers.
- Detect cascade drought (`Σ S_hat / Σ capacity < drought_threshold`, default 0.3, during
  season) → P6. Detect multiple spill alerts → flood mode (P5 escalation).
- Detect agent failure (presence lost / no state for `k` ticks) → P7 fallback.
- **Fallback rule on deadlock:** proportional bethma — each FO gets
  `extent = min(1, dependable_supply_i / demand_i(full paddy_90))`, rounded down to 0.2 steps.

---

## 3.4 WeatherAgent (one) — simple reflex / information provider

| P | Forecasts delivered on time; (evaluation only) forecast error |
|---|---|
| E | Forecast data source (generator/CSV via World) |
| A | Broadcast forecasts and outlooks |
| S | Forecast feed (noisy future rain from World) |

Every tick: broadcast 7-day forecast (P1). At planning start: broadcast seasonal outlook +
ensemble handle (P2). Raise `HEAVY_RAIN` alert when any forecast day > `heavy_rain_mm` (default 100).

---

## 3.5 MonitorAgent (optional, M10) — mobile agent

Demonstrates Topic 6. Itinerary: visits each tank "gateway host" (a separate SPADE
container/process or, in inproc mode, a simulated host), carrying its code state
(itinerary, collected readings) via serialisation; at each host it reads the local
sensor log, flags anomalies (sensor drift: reading vs. water-balance prediction > 15% for
3 days) and returns a report to the Coordinator. Implement security model (signed state
hash), lifecycle (create → dispatch → migrate/execute → report → terminate) and
navigation model (route = BFS over cascade graph, skip unreachable hosts).

## 3.6 AdvisorAgent (optional, M10) — LLM-powered "agentic AI" helper

Uses an LLM (Anthropic API, key from env `ANTHROPIC_API_KEY`) to turn blackboard facts into
short farmer advisories in **Sinhala, Tamil or English** and to answer questions such as
"Why did our tank get less water this week?". Strict rules:
- Grounded only in blackboard/agreement data passed in the prompt; cite numbers it was given.
- Advisory only: may send `INFORM` to humans/dashboard; **never** sends `PROPOSE`,
  `ACCEPT_PROPOSAL` or actions.
- Must work (degrade gracefully to template text) when no API key is set.

---

## 3.7 Agent type summary (for the report)

| Agent | Agent program type (Topic 2) | Coordination role |
|---|---|---|
| TankAgent | Model-based reflex + goal-based | Resource agent; CNP initiator/participant |
| FarmerOrgAgent | Utility-based (BDI-flavoured) | Request agent; negotiator |
| CascadeCoordinatorAgent | Goal-based | Message/coordinator agent; blackboard owner |
| WeatherAgent | Simple reflex | Information/service agent (broadcast) |
| MonitorAgent | Goal-based mobile agent | Data collection across hosts |
| AdvisorAgent | LLM agent (agentic AI) | Human interface |

This maps directly onto the lecture's **Request / Resource / Coordinator** architecture:
FOs = request agents, Tanks = resource agents, Coordinator = message agent, with the
ontology in docs/02 as the common ontology and each agent's beliefs as personal ontology.
