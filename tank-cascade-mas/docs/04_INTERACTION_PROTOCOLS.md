# 04 — Messages and Interaction Protocols

## 4.1 ACL message model (`src/tankmas/messaging/acl.py`)

FIPA-ACL inspired; pydantic model, JSON-serialisable.

```python
class Performative(StrEnum):
    INFORM = "inform"; REQUEST = "request"; QUERY_IF = "query-if"
    CFP = "cfp"; PROPOSE = "propose"; ACCEPT_PROPOSAL = "accept-proposal"
    REJECT_PROPOSAL = "reject-proposal"; AGREE = "agree"; REFUSE = "refuse"
    FAILURE = "failure"; CONFIRM = "confirm"; CANCEL = "cancel"

class AclMessage(BaseModel):
    performative: Performative
    sender: str                    # agent id, e.g. "tank:T3", "fo:FO3", "coord", "weather"
    receivers: list[str]           # or ["*"] for broadcast
    protocol: str                  # "state-publish" | "kanna-planning" | "rotation-issue" |
                                   # "contract-net-transfer" | "spill-warning" | "drought" | "presence"
    conversation_id: str
    reply_with: str | None = None
    in_reply_to: str | None = None
    ontology: str = "tank-cascade-v1"
    language: str = "json"
    content: dict                  # validated by a per-protocol pydantic content model
    tick: int
```

- Content models live in `messaging/content.py`, one per (protocol, performative), e.g.
  `PlanProposal`, `FeasibilityReply`, `TransferBid`, `SpillWarning`.
- **SPADE mapping:** `Message.set_metadata("performative", ...)`, `"protocol"`, `"ontology"`,
  `"conversation_id"`, `"in_reply_to"`; body = JSON of the rest. Receivers in SPADE are JIDs
  `<agent_id with ':' → '_'>@localhost`. Broadcast = loop over the directory from the Coordinator.
- **Logging:** every send is appended to `runs/<run_id>/messages.jsonl`.

## 4.2 Message rounds within a tick (synchronous simulation semantics)

```
tick t:
  1. World → percepts to all agents            (on_percept)
  2. deliver queued messages; agents reply     (on_message) — repeat until no messages
     in flight or max_message_rounds (default 20) reached
  3. on_tick_end → actions (releases)          → World.apply(actions)
  4. World.step()  (water balance for day t)   → t+1
```

Messages are delivered in deterministic order: sorted by `(sender, conversation_id, seq)`.
In SPADE mode the Clock (part of the runner) broadcasts `TICK t`, waits for every agent's
`INFORM tick-done` (timeout 5 s → agent flagged as unresponsive for P7).

## 4.3 Protocols

### P1 — State publish & perception (every tick)

- `WeatherAgent → *`: `INFORM {forecast_7d, outlook?}`
- `TankAgent → coord, downstream tank`: `INFORM {tank_state_estimate, dependable_supply_30d, surplus_m3}`
- `FarmerOrgAgent → coord, own tank`: `INFORM {crop_status, relative_et_to_date}`
- Coordinator writes all to the **blackboard**.

### P2 — Seasonal planning ("Digital Kanna meeting") — iterated negotiation

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant F as FarmerOrg (each)
    participant T as Tank (own)
    participant U as Upstream Tanks
    C->>F: CFP {season, start_window, outlook, rounds_left}
    C->>T: REQUEST {compute dependable supply for season}
    T-->>C: INFORM {dependable_supply_m3, q75_inflow, ensemble_summary}
    F->>C: PROPOSE {CropPlan, est_demand_m3}
    C->>T: QUERY-IF {feasible(plan)}
    T-->>C: INFORM {feasibility_ratio, deficit_m3}
    alt ratio >= 1.0
        C-->>F: ACCEPT-PROPOSAL (provisional)
    else ratio < 1.0
        C->>U: CFP (via blackboard advert) {deficit of tank T}
        U-->>C: PROPOSE {pledge_m3} or REFUSE
        C-->>F: REJECT-PROPOSAL {deficit_after_pledges_m3, hints}
        F->>C: PROPOSE {relaxed plan}
    end
    C->>C: check global constraints (reserve, equity floor)
    C-->>F: CONFIRM {SeasonAgreement}
    C-->>T: INFORM {commitments, transfer pledges}
```

Rules:
- `max_rounds` default 8. Each FO must re-propose within the round or its last provisional
  plan stands.
- Pledges are tentative until `CONFIRM`; a tank may pledge the same surplus only once.
- After round 8 any FO without acceptance gets the **fallback proportional bethma** (docs/03 §3.3).
- Equity check failure → one extra rebalancing round where the coordinator explicitly asks
  surplus tanks (`upstreamOf` the disadvantaged tank) for pledges.
- Outputs: `SeasonAgreement` per FO, transfer schedule, all posted on blackboard.

### P3 — Rotational issue (operations, every `rotation_days`)

```
FO   → Tank : REQUEST {volume_m3 for next rotation, by item}
Tank → FO   : AGREE {volume_m3} | PROPOSE {partial_m3, reason} | REFUSE {reason}
FO   → Tank : ACCEPT-PROPOSAL | REJECT-PROPOSAL (then may abandon area / escalate to coord)
```

Tank priority: reserve > committed agreements (pro-rata if short) > extra requests.
If short of committed volume and transfer pledges exist → call P4 immediately.

### P4 — Contract-Net water transfer (FIPA CNP)

```mermaid
sequenceDiagram
    participant D as Deficit Tank (initiator)
    participant U1 as Upstream Tank A
    participant U2 as Upstream Tank B
    D->>U1: CFP {volume_m3, needed_by_day}
    D->>U2: CFP {volume_m3, needed_by_day}
    U1-->>D: PROPOSE {offer_m3, cost=risk_score}
    U2-->>D: REFUSE {reason: no surplus}
    D->>U1: ACCEPT-PROPOSAL {accepted_m3}
    U1-->>D: INFORM {transfer released day t, arrival t+lag, net after loss}
    Note over D,U1: Coordinator receives cc of the INFORM → blackboard
```

- Participants = all tanks for which the initiator is `downstream` (transitively).
- `risk_score = accepted_after / own_dependable_supply` (lower is better); ties → nearest tank.
- Partial awards allowed; initiator may award several bids until volume met.
- Net volume = offer × (1 − link_loss)^(links on path); arrival after Σ lags. Intermediate
  tanks pass the water through (it is added to their inflow and immediately re-released as
  transfer — log as `pass_through`).
- Timeout: bids not received in the same tick are treated as REFUSE.

### P5 — Spill / flood early warning (butterfly-effect demo)

```
Tank (spill risk) → downstream tanks, coord : INFORM SpillWarning {expected_spill_m3, eta_day}
Downstream tank : if its free capacity < expected incoming → pre-release (irrigation fields
                  that can take water, else controlled transfer/spill) and forward warning
                  downstream with updated volume
Coordinator     : ≥ 2 warnings or HEAVY_RAIN alert → broadcast INFORM {mode: FLOOD}
                  (FOs delay land preparation / planting; tanks lower target storage by 10%)
```

### P6 — Drought response and bethma

```
Coord → *       : INFORM {mode: DROUGHT, cascade_storage_frac}
Tanks           : recompute dependable supply; reserve becomes hard constraint
Coord → FOs     : CFP {mid-season adjustment, max_demand_m3 per FO}
FOs   → Coord   : PROPOSE {bethma: reduced extent / abandon item / switch remaining days}
Coord           : ACCEPT/REJECT as in P2 (max 3 rounds), then CONFIRM new agreements
```

### P7 — Presence, failure and join (loosely coupled network)

- Agents send heartbeat via P1 state; SPADE presence is also used when available.
- If an agent is silent for `k=3` ticks: coordinator broadcasts `INFORM AgentDown`.
  - Tank down → its sluice follows a **default schedule** (release committed volume pro-rata
    from last known state); neighbours treat its states as unknown (use own predictions).
  - FO down → its tank keeps issuing the last agreed schedule.
- A new tank/FO can join mid-run: sends `REQUEST {join, TankSpec}` → coordinator updates
  directory/graph, triggers a short P2 for the affected sub-cascade.

## 4.4 Blackboard schema (`coordination/blackboard.py`)

```python
class Blackboard(BaseModel):
    season: Season | None
    mode: Literal["NORMAL", "FLOOD", "DROUGHT"]
    tank_states: dict[str, TankStatePost]
    fo_status: dict[str, FoStatusPost]
    adverts: list[Advert]            # deficits & surpluses (contracting coordination)
    agreements: dict[str, SeasonAgreement]
    transfers: list[WaterTransfer]
    alerts: list[Alert]
    directory: dict[str, AgentInfo]  # who is alive, role, tank links
```

Persist a snapshot each tick to `runs/<run_id>/blackboard.jsonl` for the dashboard.
