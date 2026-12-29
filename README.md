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

## Files: which is new and which is old

**New version.** Files ending in `_29th_Dec` are the latest code.

| File | What it does |
| --- | --- |
| `app_29th_Dec.py` | All pages and navigation |
| `factory_model_29th_Dec.py` | Demo factory, alert rules, savings check |
| `ui_29th_Dec.py` | Colours, cards and chart style |
| `reports_29th_Dec.py` | PDF reports |
| `store_29th_Dec.py` | Decision history (SQLite) |
| `logo_29th_Dec.svg` | Logo |
| `test_calculations_29th_Dec.py` | Re-checks the headline numbers. Run `python test_calculations_29th_Dec.py` |

**Also part of the new version.** These need fixed names, so they are not renamed.

| File | What it does |
| --- | --- |
| `app.py` | Starter file that opens `app_29th_Dec.py` |
| `requirements.txt` | Packages to install |
| `.streamlit/config.toml` | Colour theme |

**Older files, still used by the new version. Do not delete.**

| File | Used for |
| --- | --- |
| `optimizer_module.py` | Schedule search in Smart Optimiser |
| `factory_kpis.py`, `savings_module.py`, `carbon_passport.py` | Calculators in Use your own data |
| `data/processed/` | Real meter data (HIPE) |

**Older files, no longer used.**

| File | Note |
| --- | --- |
| `action_centre.py` | Replaced by the Action Centre page in `app_29th_Dec.py` |
| `HIPE_3Month_Machine_Energy_Reference_v1.csv` (main folder) | The app reads the file in `data/processed/` |

## Real and simulated data

- The forging factory, its output and the effect of each fix are **simulated**.
- HIPE is **real** meter data from a German electronics factory (Karlsruhe Institute of Technology, 2017, CC BY 4.0). It is not Indian forging data.
- The grid factor is 0.675 t CO2/MWh, from the CEA CO2 Baseline Database v22.0 (FY 2025-26).
- All pages read one yearly table (`ledger` in `factory_model_29th_Dec.py`), so energy, cost and carbon figures agree.

## Limits

- Decisions and settings are kept after a refresh. They are stored on the app server and are cleared when Streamlit restarts the app. Download the CSV to keep it.
- There is no login. UrjaOS gives advice and does not control machines.
