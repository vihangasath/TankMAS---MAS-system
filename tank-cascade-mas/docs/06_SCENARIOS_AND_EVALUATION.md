# 06 — Scenarios, Baselines and Evaluation

The evaluation must show *why* a MAS helps, using the course's language: performance
measure (rationality), emergent behaviour, robustness, extensibility.

## 6.1 Scenarios (`config/scenarios/*.yaml`)

| ID | Name | Setup | What it demonstrates |
|---|---|---|---|
| S1 | Normal Maha | season MAHA, rain_scale 1.0, initial storage per demo config | Baseline negotiation, few rounds |
| S2 | Dry Yala | season YALA, rain_scale 0.6, outlook BELOW | Scarcity, crop switching, bethma, transfers, equity |
| S3 | Extreme rain (Ditwah-like) | MAHA, inject event 320 mm over 3 days at day 20 of season | Spill warnings propagate downstream (butterfly effect), pre-release |
| S4 | Agent failure | S2 + TankAgent T3 crashes day 40, rejoins day 60 | Loosely coupled resilience (P7) |
| S5 | New tank joins | S1 + tank T6 (restored abandoned tank) joins upstream of T4 at planning | Extensibility |

Scenario YAML fields: `season`, `cascade`, `climate`, `rain_scale`, `extreme_events`,
`outlook_override`, `failures: [{agent, down_day, up_day}]`, `joins: [{tank_spec, day}]`,
`noise` overrides, `strategy_params`.

## 6.2 Strategies compared

| Code | Strategy | Description |
|---|---|---|
| B0 | Uncoordinated | Every FO plants 100% `paddy_105` at season start; each tank serves its own FO first-come, no transfers, no warnings. Represents status quo without cascade coordination. |
| B1 | Central LP (oracle) | Perfect knowledge of the realised rainfall; LP chooses crop areas per FO and releases/transfers per day to maximise total net income subject to water balance, reserves and equity floor. **Upper bound**, not realistic (needs perfect info + one owner). |
| MAS | This system | Agents with noisy percepts, forecasts and protocols P1–P7. |
| MAS-noCNP | Ablation | MAS without contract-net transfers (P4 disabled). |
| MAS-noWarn | Ablation | MAS without spill warnings (P5 disabled). |

B1 formulation (PuLP): decision vars `area[fo,crop] ≥ 0`, `rel[tank,day] ≥ 0`,
`xfer[tank,day] ≥ 0`, `S[tank,day]`; linearise yield as `delivered ≤ demand` with income
proportional to delivered water fraction per crop (piecewise or linear Ky approximation);
document simplifications in the report.

## 6.3 Metrics (`metrics/metrics.py`)

| Metric | Definition | Course link |
|---|---|---|
| Cultivated area (ha) | Σ agreed area actually kept to harvest | Performance measure |
| Crop failure area (ha) | area with Ya/Ym < 0.4 | Performance measure |
| Total net income (Rs) | Σ FO net income | Utility |
| Water productivity (Rs/m³) | net income / Σ irrigation released | Rationality |
| Spill loss (%) | Σ spill leaving cascade outlet / Σ inflow | Coordination value |
| Reserve violation days | days with S < dead + reserve at any tank | Global constraint |
| Equity — Jain index | J = (Σx)² / (n·Σx²), x = relative yield or income per ha per FO | Emergent fairness |
| Head–tail gap | mean rel. yield (T1,T2) − (T5) | Butterfly effect |
| Negotiation rounds | P2 rounds to agreement | Communication cost |
| Messages | total and per protocol | Communication cost |
| Robustness drop (%) | (metric_no_failure − metric_failure)/metric_no_failure | Complex-system resilience |
| Runtime (s) | wall-clock per run | Efficiency |

## 6.4 Experimental protocol

- `config/experiments/main_suite.yaml`: scenarios S1–S5 × strategies {B0, B1, MAS, ablations}
  × seeds 1..30 (B1 only needs the realised rain per seed).
- Report mean ± std and 95% CI; paired comparison MAS vs B0 per seed (Wilcoxon signed-rank).
- Sensitivity: `rotation_days ∈ {3,4,7}`, `equity_floor ∈ {0.3,0.4,0.5}`,
  `sensor σ ∈ {0, 3%, 10%}`, `outlook_skill ∈ {0.33, 0.6, 0.9}`.

## 6.5 Figures and tables to generate (`runs/experiments/<suite>/figures/`)

1. Cascade diagram with tank capacities and command areas (report Fig. 1).
2. Agent/interaction architecture diagram (export the mermaid from docs/03–04).
3. Storage trajectories T1..T5 for S2, B0 vs MAS (one seed).
4. Bar chart: net income, cultivated area, failure area — B0 / MAS / B1 per scenario.
5. Jain equity index and head–tail gap per strategy (S2).
6. S3 spill wave: downstream spill volumes over days with and without P5.
7. S4 robustness: metric over time with failure window shaded.
8. Message counts per protocol (stacked) and negotiation rounds histogram.
9. Sensitivity heatmap (equity_floor × outlook_skill → net income).
10. Table: PEAS for each agent (from docs/03) and task-environment table (docs/01).

## 6.6 Expected qualitative results (hypotheses to test, not to fake)

- H1: MAS > B0 on net income and failure area in S2 (scarcity), similar in S1.
- H2: MAS improves equity (Jain ↑, head–tail gap ↓) vs B0 in S2.
- H3: P5 reduces downstream spill and bund-risk days in S3 (ablation MAS-noWarn).
- H4: MAS reaches a large share of B1's income with only local, noisy information.
- H5: Performance degrades gracefully in S4 and the system re-organises after rejoin.

If results contradict a hypothesis, report it honestly and analyse why.
