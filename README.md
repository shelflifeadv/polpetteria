
# Shelf-life Predictor (Vacuum & ATM)

A simple Streamlit app to model shelf-life of cooked meatballs in **vacuum** and **MAP/ATM**.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app_shelf_life.py
```

## How it works
- Growth model: **Modified Gompertz** (log10 CFU/g).
- Temperature effect: **Q10** scaling.
- Vitamin C: increases lag (default +7.5% per g/kg, capped at +30%).
- ATM: simple **CO₂ inhibition** factor on μ (tunable).

Calibrate μ at the reference temperature by setting your **Target shelf-life at T_ref**.

## Files
- `app_shelf_life.py` — the app.
- `requirements.txt` — dependencies.
- `README.md` — this file.
