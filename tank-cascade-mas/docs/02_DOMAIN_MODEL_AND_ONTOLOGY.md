# 02 — Domain Model, Ontology and Physical Models

All numbers here are **placeholders** chosen to be plausible for a North Central Province
village cascade. They live in YAML so they can be replaced with measured data later.

## 2.1 Ontology (shared knowledge of all agents)

The ontology is the common vocabulary used in message content (`ontology = "tank-cascade-v1"`).
Implement as pydantic v2 models in `src/tankmas/domain/ontology.py`.

```mermaid
classDiagram
    Cascade "1" o-- "many" Tank
    Tank "1" --> "0..1" Tank : feedsInto
    Tank "1" --> "1" CommandArea : irrigates
    CommandArea "1" --> "1" FarmerOrganisation : managedBy
    FarmerOrganisation "1" --> "many" CropPlanItem : proposes
    CropPlanItem --> Crop
    Season "1" --> "many" SeasonAgreement
    SeasonAgreement --> FarmerOrganisation
    SeasonAgreement --> Tank
    Tank --> TankState : hasState
    WaterTransfer --> Tank : from
    WaterTransfer --> Tank : to
    Forecast --> Cascade
```

### Entities (key fields)

| Entity | Fields |
|---|---|
| `Cascade` | `id, name, tanks: list[TankSpec], graph edges (from_tank → to_tank)` |
| `TankSpec` | `id, name, capacity_m3, dead_storage_m3, full_area_ha, catchment_ha, runoff_coeff, seepage_mm_day, downstream_id \| None, reserve_m3 (drinking/livestock/environment), sluice_max_m3_day, return_flow_frac, link_loss_frac, link_lag_days` |
| `TankState` | `tank_id, day, storage_m3, water_area_ha, inflow_m3, spill_m3, release_m3, evap_m3, seepage_m3` |
| `CommandArea` | `tank_id, total_ha, irrigation_efficiency` |
| `FarmerOrganisation` | `id, name, tank_id, n_farmers, risk_aversion (λ), min_area_frac_social` |
| `Crop` | `id, name, duration_days, kc_stages [(days, kc)], land_prep_mm, percolation_mm_day, ky, potential_yield_t_ha, price_rs_kg, cost_rs_ha` |
| `CropPlanItem` | `crop_id, area_ha, start_day` |
| `CropPlan` | `fo_id, season_id, items: list[CropPlanItem], bethma: bool` |
| `Season` | `id ("YALA-2027"), kind ("YALA"\|"MAHA"), start_date, end_date, planning_window_days` |
| `SeasonAgreement` | `season_id, fo_id, tank_id, plan: CropPlan, committed_volume_m3, schedule: list[(day, m3)]` |
| `WaterTransfer` | `id, from_tank, to_tank, volume_m3, release_day, arrival_day, status` |
| `Forecast` | `issued_day, horizon_days, daily_rain_mm_mean: list, tercile_outlook: "BELOW"\|"NORMAL"\|"ABOVE", ensemble: optional list[list]` |
| `Alert` | `kind ("SPILL_RISK"\|"DROUGHT"\|"AGENT_DOWN"), source, severity 1–3, eta_day, volume_m3` |

Relations used in reasoning: `feedsInto`, `upstreamOf` (transitive), `irrigates`,
`managedBy`, `proposes`, `committedTo`.

Each agent also keeps a **personal ontology / belief base** (Topic 5: common vs. personal
ontology): e.g., an FO knows its farmers' preferences; a tank knows its own rating curve.

## 2.2 Time

- Time step = **1 day** (`tick`). A season run = planning window (default 14 days before
  season start) + season length (default 150 days for Maha, 130 for Yala).
- Irrigation issues happen on a **rotation** every `rotation_days` (default 4).

## 2.3 Tank water balance (per tank *i*, per day *t*)

```
S_i(t+1) = S_i(t) + Qc_i(t) + Qu_i(t) + P(t)·A_i(t)·10
           − E(t)·A_i(t)·10 − Sp_i(t) − R_i(t) − Spill_i(t)
```

| Symbol | Meaning | Formula / source |
|---|---|---|
| `S` | storage (m³) | state, clamp to `[0, capacity]` |
| `Qc` | local catchment runoff (m³) | `runoff_coeff · P(t) · catchment_ha · 10` (P in mm) |
| `Qu` | inflow from upstream tanks (m³) | Σ over upstream j of `(Spill_j + return_flow_frac_j · R_j_irrigation + Transfer_j→i) · (1 − link_loss_frac)`, delayed by `link_lag_days` |
| `A` | water-spread area (ha) | `full_area_ha · (S/capacity)^(2/3)` |
| `P` | rainfall (mm/day) | rainfall generator or CSV |
| `E` | open-water evaporation (mm/day) | `pan_coeff · Epan(month)` |
| `Sp` | seepage (m³) | `seepage_mm_day · A · 10` |
| `R` | sluice release (m³) | action chosen by `TankAgent`, `≤ min(sluice_max, S − dead_storage)` |
| `Spill` | spill over spillway (m³) | `max(0, S_tmp − capacity)` after all other terms |

Rules:
- Compute order each day: inflows → rain on surface → evaporation → seepage → release
  (limited by available water above dead storage) → spill.
- Releases for **transfers** go to the downstream link, not to the command area.
- Return flow uses only the irrigation part of the release.
- The `World` records every term so mass balance can be checked.

## 2.4 Crop water requirement (per FO, per day)

FAO-56 style, simplified:

```
ETc(t)   = Kc(stage) · ET0(month)                       [mm/day]
NIR(t)   = max(0, ETc + perc + LP(t) − Peff(t))          [mm/day]   (perc only for paddy)
GIR(t)   = NIR · area_ha · 10 / irrigation_efficiency    [m³/day]
Peff(t)  = 0.8 · P(t) if P(t) > 5 mm else 0              (placeholder rule)
LP(t)    = land_prep_mm / lp_days during the first lp_days (default 14) for paddy
```

### Water stress and yield (FAO-33 relation)

Track `delivered_m3 / GIR_m3` per day → actual ET ratio `r(t) = min(1, delivered_net / NIR_net)`
(if NIR = 0 then r = 1). Seasonal relative ET = demand-weighted mean of r.

```
Ya / Ym = 1 − Ky · (1 − ETa/ETc)        clamp to [0, 1]
crop_failure if Ya/Ym < 0.4
```

Net income per FO = Σ items `(Ya · area · price · 1000 − cost · area)`.

### Placeholder crop table (`config/crops.yaml`) — verify with DOA/HARTI before reporting

| id | duration (d) | Kc init/mid/late (days) | land prep mm | perc mm/d | Ky | Ym t/ha | price Rs/kg | cost Rs/ha |
|---|---|---|---|---|---|---|---|---|
| paddy_105 | 105 | 1.05 (30) / 1.20 (45) / 0.90 (30) | 150 | 3 | 1.1 | 4.5 | 120 | 250000 |
| paddy_90 | 90 | 1.05 (25) / 1.20 (40) / 0.90 (25) | 150 | 3 | 1.1 | 4.0 | 120 | 230000 |
| green_gram | 75 | 0.40 (20) / 1.05 (35) / 0.60 (20) | 0 | 0 | 1.15 | 1.2 | 600 | 150000 |
| cowpea | 75 | 0.40 (20) / 1.05 (35) / 0.60 (20) | 0 | 0 | 1.15 | 1.3 | 450 | 140000 |
| big_onion | 110 | 0.70 (25) / 1.05 (55) / 0.75 (30) | 0 | 0 | 1.1 | 20.0 | 150 | 900000 |

Irrigation efficiency default 0.65.

## 2.5 Climate inputs (`config/climate/dry_zone_placeholder.yaml`)

Monthly placeholders (Anuradhapura-like):

| Month | Rain mean (mm) | Wet-day prob | ET0 (mm/d) | Epan (mm/d) |
|---|---|---|---|---|
| Jan | 90 | 0.25 | 4.2 | 4.8 |
| Feb | 50 | 0.15 | 4.8 | 5.5 |
| Mar | 80 | 0.20 | 5.3 | 6.0 |
| Apr | 190 | 0.40 | 5.0 | 5.6 |
| May | 70 | 0.20 | 5.2 | 6.0 |
| Jun | 15 | 0.07 | 5.6 | 6.5 |
| Jul | 25 | 0.08 | 5.6 | 6.5 |
| Aug | 35 | 0.10 | 5.8 | 6.6 |
| Sep | 75 | 0.20 | 5.3 | 6.0 |
| Oct | 250 | 0.50 | 4.3 | 4.8 |
| Nov | 260 | 0.55 | 3.6 | 4.0 |
| Dec | 220 | 0.45 | 3.7 | 4.1 |

`pan_coeff = 0.75`.

### Rainfall generator (`domain/rainfall.py`)

- Two-state Markov chain for wet/dry days per month: `p_wd`, `p_ww` derived so the
  stationary wet probability π equals the table's wet-day prob. Use
  `p_ww = max(0.6, π + 0.1)` and solve `p_wd = π·(1 − p_ww)/(1 − π)` (always in [0,1]).
- Wet-day amount ~ Gamma(shape k=0.8, scale θ) with θ set so the monthly expected
  total equals the table mean.
- Scenario multipliers: `rain_scale` (e.g., 0.6 for drought) and injected `extreme_events`
  (list of `{start_day, days, total_mm}`).
- Alternative: `rainfall_csv` (date, rain_mm) — e.g., a CHIRPS point series — overrides
  the generator.

### Forecasts (`WeatherAgent` source)

- 7-day forecast = true future rain + multiplicative noise `LogNormal(0, σ=0.5)`;
  skill degrades with lead time (σ grows 0.1 per day).
- Seasonal tercile outlook: correct with probability `outlook_skill` (default 0.6).
- Ensemble for planning: K synthetic seasons drawn from the generator conditioned on
  the outlook (shift `rain_scale` ±20%).

## 2.6 Demo cascade (`config/cascades/demo_cascade.yaml`)

A fictional 5-tank cascade (two head tanks join, then a chain to a tail tank):

```
 T1 Ihala Wewa ─┐
                ├─► T3 Meda Wewa ─► T4 Pahala Wewa ─► T5 Maha Wewa ─► (outlet)
 T2 Kuda Wewa ──┘
```

```yaml
cascade:
  id: demo
  name: Demo Ellangawa (fictional)
  tanks:
    - {id: T1, name: Ihala Wewa,  capacity_m3: 120000, dead_storage_m3: 10000, full_area_ha: 8,  catchment_ha: 150, runoff_coeff: 0.25, seepage_mm_day: 2, reserve_m3: 15000, sluice_max_m3_day: 6000,  return_flow_frac: 0.25, link_loss_frac: 0.10, link_lag_days: 1, downstream_id: T3, command_ha: 12, fo: {id: FO1, name: Ihalagama FO, n_farmers: 25, risk_aversion: 0.5}}
    - {id: T2, name: Kuda Wewa,   capacity_m3: 80000,  dead_storage_m3: 8000,  full_area_ha: 6,  catchment_ha: 100, runoff_coeff: 0.25, seepage_mm_day: 2, reserve_m3: 10000, sluice_max_m3_day: 4000,  return_flow_frac: 0.25, link_loss_frac: 0.10, link_lag_days: 1, downstream_id: T3, command_ha: 8,  fo: {id: FO2, name: Kudagama FO,  n_farmers: 18, risk_aversion: 0.7}}
    - {id: T3, name: Meda Wewa,   capacity_m3: 300000, dead_storage_m3: 25000, full_area_ha: 18, catchment_ha: 250, runoff_coeff: 0.22, seepage_mm_day: 2, reserve_m3: 30000, sluice_max_m3_day: 12000, return_flow_frac: 0.25, link_loss_frac: 0.10, link_lag_days: 1, downstream_id: T4, command_ha: 30, fo: {id: FO3, name: Medagama FO,  n_farmers: 60, risk_aversion: 0.5}}
    - {id: T4, name: Pahala Wewa, capacity_m3: 250000, dead_storage_m3: 20000, full_area_ha: 15, catchment_ha: 180, runoff_coeff: 0.22, seepage_mm_day: 2, reserve_m3: 25000, sluice_max_m3_day: 10000, return_flow_frac: 0.25, link_loss_frac: 0.10, link_lag_days: 1, downstream_id: T5, command_ha: 25, fo: {id: FO4, name: Pahalagama FO, n_farmers: 50, risk_aversion: 0.4}}
    - {id: T5, name: Maha Wewa,   capacity_m3: 600000, dead_storage_m3: 50000, full_area_ha: 35, catchment_ha: 300, runoff_coeff: 0.20, seepage_mm_day: 2, reserve_m3: 60000, sluice_max_m3_day: 20000, return_flow_frac: 0.25, link_loss_frac: 0.10, link_lag_days: 1, downstream_id: null, command_ha: 60, fo: {id: FO5, name: Mahagama FO, n_farmers: 120, risk_aversion: 0.3}}
  initial_storage_frac: {T1: 0.6, T2: 0.5, T3: 0.55, T4: 0.5, T5: 0.45}
  irrigation_efficiency: 0.65
```

Design note: full paddy on all command areas needs roughly 13,000–17,000 m³/ha gross per
season in Yala with these placeholders, which exceeds tank capacity in most Yala scenarios — this scarcity is what makes
negotiation necessary. Later, replace with a real cascade (candidates often studied in
NCP literature; verify data availability first).

## 2.7 Sensors (percepts) and actuators

| Percept | Source | Noise |
|---|---|---|
| Tank storage / level | level gauge | Gaussian, σ = 3% of reading |
| Rain today (at tank) | rain gauge | Gaussian, σ = 10%, ≥ 0 |
| Field water status per FO | FO field reports | ratio delivered/required, σ = 5% |
| Inflow from upstream link | flow estimate | σ = 10% |

| Actuator | Owner | Constraint |
|---|---|---|
| Sluice release (irrigation) | TankAgent | `≤ sluice_max`, ≥ 0, cannot breach dead storage |
| Transfer release (to downstream link) | TankAgent | shares sluice capacity |
| Crop plan adoption | FarmerOrgAgent | only at planning stage, or abandonment mid-season |
| Abandon area (mid-season) | FarmerOrgAgent | irreversible, reduces demand |
