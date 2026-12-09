# TankMAS — Tank-Cascade Water-Sharing Multi-Agent System

CM 3630 – Multi-Agent Systems project. Autonomous agents for each village **tank**, **Farmer Organisation**, the **weather service**, and the **Cascade Management Committee** negotiate a seasonal cultivation plan (a digital *kanna* meeting), run rotational irrigation, transfer water via contract-net, warn each other of spills, and respond to drought (*bethma*).

**Demo Video:** [Watch on YouTube](https://youtu.be/4GlR3GRRlkU)  
**Demo Script:** [TankMAS_Demo_Script_235535N.md](TankMAS_Demo_Script_235535N.md)  
**Architecture Diagram:** [TankMAS_Architecture_Diagram_235535N.png](TankMAS_Architecture_Diagram_235535N.png)

## Project Code & Documentation

See [tank-cascade-mas/README.md](tank-cascade-mas/README.md) for installation, CLI usage, experiments, and launching the Streamlit dashboard:

```bash
cd tank-cascade-mas
uv sync --extra dev
streamlit run src/tankmas/dashboard/app.py
```
