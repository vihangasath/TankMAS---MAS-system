# Decisions and deviations from the spec

| # | Date | Decision | Reason |
|---|---|---|---|
| D1 | 2026-12-06 | **SPADE/XMPP runtime (M7) not implemented.** `--transport spade` exits with a clear message. Brains are transport-free (golden rule 1), so a SPADE shell can be added without touching logic. | Scope: the in-process runtime is the deterministic reference; SPADE needs an XMPP server + parity tests. |
| D2 | 2026-12-06 | **B1 central-LP oracle (M6) and MonitorAgent/AdvisorAgent (M10) not implemented.** Strategies available: `uncoordinated`, `mas`, `mas-nocnp`, `mas-nowarn`. | Scope; `pulp` is an optional extra (`lp`). |
| D3 | 2026-12-06 | FOs carry a **subsistence preference** `min_paddy_frac` (default 0.75): candidate plans below it are only considered after rejections widen the allowed set by 0.25 per round. | With the placeholder prices OFC out-earns paddy per ha, so a pure utility maximiser would never plant rice. Paddy preference models the real kanna. |
| D4 | 2026-12-06 | Candidate extents include **0.2** (deep bethma) in addition to {1.0,.8,.6,.4}. | Without it a rejected FO can run out of relaxations (deadlock observed in S2). |
| D5 | 2026-12-06 | Message content is plain `dict` with documented keys rather than one pydantic model per (protocol, performative). The envelope (`AclMessage`) is a pydantic model. | Keeps brains compact; keys are exercised by tests. |
| D6 | 2026-12-06 | Planning negotiation runs inside one tick (tick 1) as several message rounds; `negotiation_rounds` counts P2 rounds, not ticks. | Simplest faithful reading of docs/04 §4.2. |
| D7 | 2026-12-06 | `dependable_supply` ignores upstream spill/return flows (local catchment only); transfers (P4) cover the rest. Conservative by design. | Upstream flows are unknown to a tank at planning time. |
| D8 | 2026-12-06 | Forecast noise is an **unbiased** LogNormal (μ = −σ²/2). Dry days stay dry in the forecast. | Avoid systematic bias in the 7-day forecast. |
| D9 | 2026-12-06 | Drought (P6) is a single CFP→PROPOSE→ACCEPT→CONFIRM round (re-triggerable every 20 ticks, max 3), not a 3-round negotiation. | Simplification; FOs only scale area down. |
| D10 | 2026-12-06 | Joins (S5) are supported at `day` ≤ planning window (agents register before P2 starts at tick 1). Mid-season joins are not implemented. | Scope. |
| D11 | 2026-12-06 | Metric `spill_loss_pct` counts **all water leaving the outlet** (spill + controlled releases). Uncontrolled spill (`total_spill_m3`) and `bund_risk_tank_days` (storage ≥ 98 % of capacity) are reported separately. | P5 pre-release trades uncontrolled spill for controlled outflow; both must be visible. |
| D12 | 2026-12-06 | Equity (Jain) is computed on relative yield **over the whole command area** (uncultivated land counts as 0). Note it can be high when everybody fails equally (B0 in S2) — read it with the head–tail gap. | Honest reporting. |
