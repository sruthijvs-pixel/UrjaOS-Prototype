# UrjaOS prototype

UrjaOS turns machine energy data into decisions, verified savings and carbon proof for small manufacturers.

Live app: https://urjaos-energy.streamlit.app

## The loop

Detect, diagnose, recommend, act, verify, report. Accepting a fix in the Action Centre changes the savings and the Carbon Passport.

| Page | What it does |
| --- | --- |
| Plant Control Tower | Energy per tonne, cost per part, carbon and machine status |
| Machine Intelligence | Rule-based alerts, yearly cost and equipment health trends |
| Smart Optimiser | Cheapest batch schedule within delivery and power limits |
| Action Centre | Accept or reject fixes, with a saved history |
| Savings & Performance | Checks savings against a production-adjusted baseline |
| Carbon Passport | Scope 1 and 2 carbon per part, as PDF and JSON |
| Solar and fuel switch | Rooftop solar matched to plant load, and oil to induction |
| Rollout plan | Cost, payback, loan and scale calculators |
| How it works | Architecture diagram and tools |
| Real meter check | A simple idle check on real HIPE machine data |
| Use your own data | Meter file upload, plus KPI, savings and carbon calculators |

## Run it

```
pip install -r requirements.txt
streamlit run app.py
```

## Files

- `app.py`: pages and navigation
- `factory_model.py`: demo factory, alert rules, savings check
- `store.py`: decision history (SQLite)
- `ui.py`, `reports.py`: look and PDF reports
- `optimizer_module.py`: schedule search
- `factory_kpis.py`, `savings_module.py`, `carbon_passport.py`: calculators
- `action_centre.py`: earlier version, no longer used

## Real and simulated data

- The forging factory, its output and the effect of each fix are **simulated**.
- HIPE is **real** meter data from a German electronics factory (Karlsruhe Institute of Technology, 2017, CC BY 4.0). It is not Indian forging data.
- The grid factor of 0.710 t CO2/MWh is from CEA version 21. Version 22 is out; change the value in Data and settings.

## Limits

- Decision history is stored on the app server and is cleared when Streamlit restarts the app. Download the CSV to keep it.
- There is no login. UrjaOS gives advice and does not control machines.
