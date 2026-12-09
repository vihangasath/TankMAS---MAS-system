# TankMAS — Demo Video Script (Live UI Walkthrough)

**Solution:** TankMAS — Tank-Cascade Water-Sharing Multi-Agent System  
**Voiceover Audio:** [TankMAS_Demo_Audio_235535N.mp3](file:///Users/vihangasathsara/Desktop/MAS%20project/TankMAS_Demo_Audio_235535N.mp3) (`3m 42s` / `221.63s`, Neural TTS)  
**Architecture Diagram:** [TankMAS_Architecture_Diagram_235535N.png](file:///Users/vihangasathsara/Desktop/MAS%20project/TankMAS_Architecture_Diagram_235535N.png)  
**Final Video (YouTube):** [https://youtu.be/4GlR3GRRlkU](https://youtu.be/4GlR3GRRlkU) ([TankMAS_Demo_Video_235535N.mp4](TankMAS_Demo_Video_235535N.mp4))

*(Voiceover contains only the solution name **TankMAS**, the **problem statement**, and the **solution**.)*

---

## Scene 0: Opening Title Card (0:00 – 0:03 | 3.00s, Silent)

**Visual:** Clean minimal-color opening slide displaying:
- `CM 3630 – Multi-Agent Systems`
- `TankMAS`
- *"An autonomous multi-agent water-sharing system for Sri Lanka's dry-zone village tank cascades."*
- `BSc Hons in Artificial Intelligence`
- `W M V Sathsara · 235535N`

**Voiceover:** *(None — existing voiceover begins right after at 0:03)*

---

## Scene 1: Problem Statement & TankMAS Introduction (0:03 – 0:36 | 33.34s)

**Visual:** Clean minimal-color vector animation of the 5-tank Sri Lankan *ellangawa* cascade (`T1 Ihala`, `T2 Kuda` → `T3 Meda` → `T4 Pahala` → `T5 Maha`) depleting past safe drinking reserves during dry Yala and overflowing during unwarned monsoon storms, paired with real `S2 Dry Yala` baseline curves.

**Voiceover:**
> "In Sri Lanka's dry zone, thousands of village reservoirs form interconnected cascades called ellangawa, where upstream drainage and spills feed downstream tanks. When Farmer Organisations plan in isolation during scarce dry seasons, everyone plants water-heavy paddy blindly. Upstream use starves tail-end villages, reservoirs breach drinking reserves, crops fail, and uncoordinated monsoon spills trigger downstream floods. TankMAS solves this through autonomous multi-agent coordination."

---

## Scene 2: Simple Architecture Diagram (0:33 – 0:52 | 19.15s)

**Visual:** Simple, minimal-color architecture diagram ([TankMAS_Architecture_Diagram_235535N.png](file:///Users/vihangasathsara/Desktop/MAS%20project/TankMAS_Architecture_Diagram_235535N.png)) highlighting: Isolated Physical World → FIPA-ACL Message Bus → Pure Agent Brains (`WeatherAgent`, `TankAgent`, `FarmerOrgAgent`, `CascadeCoordinator`) & Protocols `P1–P7` → Streamlit Web Interface.

**Voiceover:**
> "TankMAS separates physical hydrology inside an isolated World simulator from pure, deterministic agent brains. Weather, Tank, Farmer Organisation, and Coordinator agents communicate using FIPA-ACL protocols and a shared blackboard, driving an interactive web dashboard."

---

## Scene 3: Live Web UI — Overview: Uncoordinated vs Smart MAS (0:52 – 1:23 | 30.21s)

**Visual:** Live Streamlit Web UI (`📊 Overview`) on `Dry season scarcity (Yala)` toggling from `No coordination (alone)` (`123 ha` crop failure, `-Rs 11.0 M` net return, reserve breaches) to `Smart coordination (MAS)` (`0 ha` lost, `Rs 13.5 M` net return, `90%` Jain equity, `Kanna Plan Agreed`).

**Voiceover:**
> "Here in the TankMAS web interface, let us compare uncoordinated farming against smart coordination in a dry Yala season. When villages act alone, blind paddy planting loses over one hundred and twenty hectares of crops and pushes farmers into heavy financial loss. Switching to Smart Coordination changes the outcome immediately: the Cascade Coordinator convenes a digital kanna meeting, producing feasible crop plans with zero failed land and positive net returns."

---

## Scene 4: Live Web UI — Animated Water Map & TankAgent Decisions (1:23 – 1:53 | 30.14s)

**Visual:** Live Streamlit Web UI (`🗺️ Water Map` playing the animated daily cascade flow + `🏞️ Village Tanks` inspecting `T3 Meda Wewa` and `T5 Maha Wewa` storage curves above safe reserves).

**Voiceover:**
> "On the Cascade Water Map, we can watch daily rainfall, tank fullness, and downstream water flow across all five reservoirs. Inspecting individual Village Tanks reveals how each TankAgent operates as a model-based, goal-based agent. It applies Kalman-style smoothing to noisy level gauges, computes Q75 dependable supply from a fifty-sample Monte Carlo ensemble, and strictly protects drinking reserves before releasing irrigation or verified surplus."

---

## Scene 5: Live Web UI — FarmerOrgAgent (BDI/Utility) & Compare (1:53 – 2:25 | 31.85s)

**Visual:** Live Streamlit Web UI (`🌾 Farmer Groups` inspecting `Mahagama FO` *bethma* crop plans, water satisfaction & head-vs-tail fairness + `⚖️ Compare` toggling all 4 coordination variants).

**Voiceover:**
> "In the Farmer Groups view, each FarmerOrgAgent acts as a utility-based, BDI request agent. It evaluates mixes of paddy and drought-tolerant crops like green gram, cowpea, and big onion across bethma land-sharing extents. Using tank feasibility quantiles, it balances net profit against crop failure risk, relaxes paddy preferences only on rejection, and abandons failing plots early. The Compare view confirms higher profit, zero crop failure, and fairer head-to-tail yields."

---

## Scene 6: Live Web UI — Message Space & Shared Notice Board (2:25 – 2:50 | 24.91s)

**Visual:** Live Streamlit Web UI (`⚙️ Technical` → `Agent messages` showing FIPA-ACL message log, protocol bars, and sequence diagrams + `Shared notice board` showing Blackboard mode, Kanna agreements, and alerts).

**Voiceover:**
> "Under the Technical Inspector, every FIPA-ACL message is logged and traceable. Filtering by Kanna Planning and Contract-Net shows live Call-For-Proposals, feasibility queries, and upstream water-transfer bids scored by risk and link loss. Switching to the Shared Notice Board lets us scrub through any day of the season to inspect live tank beliefs, cascade modes, and committed village agreements."

---

## Scene 7: Live Web UI — Storm Warning, Agent Failure & New Tank Join (2:50 – 3:22 | 32.78s)

**Visual:** Live Streamlit Web UI switching live across `⛈️ Extreme monsoon storm` (`Compare` all 4 variants showing `P5` storm mitigation), `⚠️ Tank control goes offline` (`T3 Meda Wewa` showing `Had offline` recovery), and `➕ Restored tank joins cascade` (`Water Map` with `Gal Wewa T6` live).

**Voiceover:**
> "Let us test extreme scenarios live. During an extreme monsoon storm, Protocol Five propagates spill-risk warnings downstream so lower tanks pre-release safely, cutting uncontrolled overflow by fifty-eight percent and bund-risk days by eighty-one percent. When Meda Wewa's control agent goes offline for twenty days, the Coordinator maintains a default sluice schedule until recovery, limiting income loss to just one-point-five percent. Finally, a restored sixth tank joins the cascade seamlessly."

---

## Scene 8: Live Web UI — Monte-Carlo Experiments & Closing (3:22 – 3:42 | 19.25s)

**Visual:** Live Streamlit Web UI (`⚙️ Technical` → `Experiments`) showing multi-seed Monte-Carlo comparison charts and full statistical results report.

**Voiceover:**
> "In the Experiments tab, multi-seed Monte-Carlo runs validate these gains across normal, drought, flood, failure, and expansion scenarios. With strict mass balance and transparent agent logs, TankMAS turns vulnerable village tanks into a resilient water-sharing network."
