
# app_shelf_life.py
# Streamlit app — Shelf-life predictor for meatballs (Vacuum & MAP/ATM)
# Author: ChatGPT (for Polpetteria Italiana)
# Run: streamlit run app_shelf_life.py

import math
import json
import io
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st

st.set_page_config(page_title="Shelf-life Predictor — Vacuum & ATM", layout="wide")

# --------------------------
# Models: Modified Gompertz
# --------------------------
def gompertz_log10(t, N0, Nmax, mu, lag):
    # N(t) = N0 + (Nmax - N0) * exp( -exp( (mu*e/(Nmax - N0)) * (lag - t) + 1 ) )
    A = (mu * math.e / (Nmax - N0))
    return N0 + (Nmax - N0) * math.exp(-math.exp(A * (lag - t) + 1.0))

def time_to_limit(mu, lag, N0, Nmax, Nlim, tmax=365.0):
    lo, hi = 0.0, tmax
    f_lo = gompertz_log10(lo, N0, Nmax, mu, lag) - Nlim
    f_hi = gompertz_log10(hi, N0, Nmax, mu, lag) - Nlim
    if f_lo >= 0:
        return 0.0
    if f_hi < 0:
        return float('nan')
    for _ in range(80):
        mid = 0.5*(lo+hi)
        f_mid = gompertz_log10(mid, N0, Nmax, mu, lag) - Nlim
        if f_mid >= 0:
            hi = mid
        else:
            lo = mid
    return 0.5*(lo+hi)

def calibrate_mu_for_target_SL(target_days, lag, N0, Nmax, Nlim):
    lo, hi = 0.001, 2.0
    for _ in range(80):
        mid = 0.5*(lo+hi)
        t_mid = time_to_limit(mid, lag, N0, Nmax, Nlim, tmax=365.0)
        if math.isnan(t_mid):
            lo = mid
            continue
        if t_mid > target_days:
            lo = mid
        else:
            hi = mid
    return 0.5*(lo+hi)

def scale_mu_lag(mu_ref, lag_ref, T, T_ref, Q10):
    mu_T = mu_ref * (Q10 ** ((T - T_ref)/10.0))
    lag_T = lag_ref / (Q10 ** ((T - T_ref)/10.0))
    return mu_T, lag_T

def atm_CO2_factor(mu, co2_pct):
    # Simple inhibitory factor for CO2 (rule-of-thumb): up to -30% at 40% CO2, mild above.
    # You can refine with empirical data later.
    x = max(0.0, min(1.0, co2_pct/40.0))
    return (1.0 - 0.3*x)

# --------------------------
# Sidebar — Global settings
# --------------------------
st.sidebar.header("Global settings")
T_avg = st.sidebar.number_input("Storage temperature (°C)", min_value=-2.0, max_value=12.0, value=3.0, step=0.5)
T_ref = st.sidebar.number_input("Reference temperature (°C)", min_value=-2.0, max_value=12.0, value=4.0, step=0.5)
Q10 = st.sidebar.number_input("Q10 (temp. factor)", min_value=1.2, max_value=3.0, value=2.0, step=0.1)

N0 = st.sidebar.number_input("Initial TVC N0 (log10 CFU/g)", min_value=0.0, max_value=5.0, value=2.5, step=0.1)
Nmax = st.sidebar.number_input("Asymptote Nmax (log10 CFU/g)", min_value=7.0, max_value=12.0, value=9.0, step=0.1)
Nlim = st.sidebar.number_input("Shelf-life limit Nlim (log10 CFU/g)", min_value=5.0, max_value=8.0, value=6.0, step=0.1)

st.sidebar.divider()
st.sidebar.caption("Vitamin C (ascorbate) effect as lag bonus")
vitC_g_per_kg = st.sidebar.number_input("Vitamin C (g/kg)", min_value=0.0, max_value=5.0, value=2.0, step=0.1)
lag_bonus_pct = 0.075 * vitC_g_per_kg  # 7.5% lag increase per g/kg (tunable)
lag_bonus_pct = min(lag_bonus_pct, 0.30)  # cap at +30%

# --------------------------
# Tabs: Vacuum vs ATM
# --------------------------
tab_vac, tab_atm = st.tabs(["Vacuum (Sottovuoto)", "MAP / ATM"])

with tab_vac:
    st.subheader("Vacuum — parameters")
    c1, c2, c3 = st.columns(3)
    with c1:
        lag_ref_vac = st.number_input("Lag at T_ref (days)", min_value=0.0, max_value=5.0, value=0.5, step=0.1, key="lag_ref_vac")
    with c2:
        target_SL_vac = st.number_input("Target SL at T_ref (days) — for calibration", min_value=1.0, max_value=90.0, value=18.0, step=0.5, key="target_SL_vac")
    with c3:
        sim_horizon_vac = st.number_input("Simulation horizon (days)", min_value=7.0, max_value=120.0, value=50.0, step=1.0, key="sim_hor_vac")

    # Apply vitamin C lag bonus
    lag_ref_vac_eff = lag_ref_vac * (1.0 + lag_bonus_pct)

    mu_ref_vac = calibrate_mu_for_target_SL(target_SL_vac, lag_ref_vac_eff, N0, Nmax, Nlim)
    mu_vac, lag_vac = scale_mu_lag(mu_ref_vac, lag_ref_vac_eff, T_avg, T_ref, Q10)
    t_sl_vac = time_to_limit(mu_vac, lag_vac, N0, Nmax, Nlim, tmax=365.0)

    st.markdown(f"**Predicted shelf-life @ {T_avg:.1f} °C:** `{t_sl_vac:.1f} days`")

    t = np.linspace(0, sim_horizon_vac, 400)
    N_t = [gompertz_log10(tt, N0, Nmax, mu_vac, lag_vac) for tt in t]

    fig, ax = plt.subplots(figsize=(6.5,4))
    ax.plot(t, N_t, label="Vacuum")
    ax.axhline(Nlim, linestyle="--", linewidth=1)
    ax.set_xlabel("Days")
    ax.set_ylabel("TVC (log10 CFU/g)")
    ax.legend()
    ax.set_title("Vacuum growth curve")
    st.pyplot(fig)

    vac_df = pd.DataFrame({
        "t_days": t,
        "log10_CFU_g": N_t
    })
    st.download_button("Download Vacuum curve (CSV)",
                       data=vac_df.to_csv(index=False).encode("utf-8"),
                       file_name="vacuum_curve.csv",
                       mime="text/csv")

with tab_atm:
    st.subheader("MAP / ATM — parameters")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        lag_ref_atm = st.number_input("Lag at T_ref (days)", min_value=0.0, max_value=5.0, value=1.0, step=0.1, key="lag_ref_atm")
    with c2:
        target_SL_atm = st.number_input("Target SL at T_ref (days) — for calibration", min_value=1.0, max_value=120.0, value=30.0, step=0.5, key="target_SL_atm")
    with c3:
        co2_pct = st.number_input("CO₂ (%)", min_value=0.0, max_value=100.0, value=30.0, step=1.0, key="co2_pct")
    with c4:
        sim_horizon_atm = st.number_input("Simulation horizon (days)", min_value=7.0, max_value=180.0, value=60.0, step=1.0, key="sim_hor_atm")

    # Vitamin C bonus on lag
    lag_ref_atm_eff = lag_ref_atm * (1.0 + lag_bonus_pct)

    mu_ref_atm = calibrate_mu_for_target_SL(target_SL_atm, lag_ref_atm_eff, N0, Nmax, Nlim)

    # Apply CO2 inhibitory factor to mu_ref
    mu_ref_atm *= atm_CO2_factor(mu_ref_atm, co2_pct)

    mu_atm, lag_atm = scale_mu_lag(mu_ref_atm, lag_ref_atm_eff, T_avg, T_ref, Q10)
    t_sl_atm = time_to_limit(mu_atm, lag_atm, N0, Nmax, Nlim, tmax=365.0)

    st.markdown(f"**Predicted shelf-life @ {T_avg:.1f} °C:** `{t_sl_atm:.1f} days`")

    t2 = np.linspace(0, sim_horizon_atm, 500)
    N_t2 = [gompertz_log10(tt, N0, Nmax, mu_atm, lag_atm) for tt in t2]

    fig2, ax2 = plt.subplots(figsize=(6.5,4))
    ax2.plot(t2, N_t2, label=f"ATM (CO₂={co2_pct:.0f}%)")
    ax2.axhline(Nlim, linestyle="--", linewidth=1)
    ax2.set_xlabel("Days")
    ax2.set_ylabel("TVC (log10 CFU/g)")
    ax2.legend()
    ax2.set_title("ATM growth curve")
    st.pyplot(fig2)

    atm_df = pd.DataFrame({
        "t_days": t2,
        "log10_CFU_g": N_t2
    })
    st.download_button("Download ATM curve (CSV)",
                       data=atm_df.to_csv(index=False).encode("utf-8"),
                       file_name="atm_curve.csv",
                       mime="text/csv")

st.divider()
st.caption("Notes: Model = Modified Gompertz in log10 CFU/g; temp effect via Q10; Vit C adds lag; simple CO₂ inhibition on μ. Calibrate targets at T_ref to your empirical data when available.")
