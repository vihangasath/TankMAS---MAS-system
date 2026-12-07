# Progress

| Milestone | Status | Notes |
|---|---|---|
| M0 Scaffold | ✅ | uv project, CLIs, ruff, pytest |
| M1 Domain & physics | ✅ | ontology, hydrology, crops, rainfall, forecast; `tests/test_domain.py` |
| M2 World + B0 | ✅ | mass balance closes to 1e-10 m³/tank/day; B0 `uncoordinated` |
| M3 Messaging, Tank/FO/Weather, P1+P3 | ✅ | InProcBus, JSONL log, deterministic (hash-tested) |
| M4 Coordinator, blackboard, kanna (P2) | ✅ | pledges via contract-net, equity rebalance, fallback bethma |
| M5 Contract-net, spill warnings, drought (P4–P6) | ✅ | pass-through accounting in `World`; tests in `tests/test_protocols.py` |
| M6 Baselines/ablations/experiments | ◐ | `mas-nocnp`, `mas-nowarn`, suite runner + figures 4–8; **B1 LP not done** (D2) |
| M7 SPADE | ❌ | D1 |
| M8 Dashboard | ✅ | Streamlit: overview, animated cascade map, tanks, FOs, message space + sequence diagrams, blackboard, compare, experiments |
| M9 Resilience/extensibility (P7, S4, S5) | ✅ | presence detection, default sluice schedule, rejoin, join protocol |
| M10 Optional | ❌ | Monitor/Advisor agents not built |

## Known gaps / honest caveats
- All physical, crop and price numbers are placeholders (docs/02).
- Crop-flood damage is not modelled; FLOOD mode only lowers tank target storage (P5).
- In scarce scenarios the MAS' planning ensemble can be over-optimistic when the seasonal outlook is wrong (the outlook is correct with probability `outlook_skill`).
