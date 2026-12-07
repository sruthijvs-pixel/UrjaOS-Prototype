
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
import factory_kpis
import savings_module
import optimizer_module
import action_centre
import carbon_passport

st.set_page_config(
    page_title="UrjaOS | Energy Intelligence",
    page_icon="⚡",
    layout="wide"
)

DATA_PATH = (
    Path(__file__).parent
    / "data"
    / "processed"
    / "HIPE_3Month_Machine_Energy_Reference_v1.csv"
)

@st.cache_data
def load_data():

    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_PATH}"
        )

    df = pd.read_csv(DATA_PATH, low_memory=False)

    df["timestamp_utc"] = pd.to_datetime(
        df["timestamp_utc"],
        utc=True,
        errors="coerce"
    )

    df["machine"] = df["machine"].astype(str)

    df["P_kW__mean"] = pd.to_numeric(
        df["P_kW__mean"],
        errors="coerce"
    )

    # Start from the original signed power readings.
    df["P_kW__mean_analysis"] = df["P_kW__mean"]

    # Limited provisional offset treatment.
    # Preserve all original readings.
    pick_mask = (
        (df["machine"] == "PickAndPlaceUnit")
        & np.isclose(
            df["P_kW__mean"],
            -0.01,
            atol=0.000005,
            rtol=0
        )
    )

    df.loc[
        pick_mask,
        "P_kW__mean_analysis"
    ] = 0.0

    df["timestamp_local"] = (
        df["timestamp_utc"]
        .dt.tz_convert("Europe/Berlin")
    )

    df["local_date"] = (
        df["timestamp_local"]
        .dt.strftime("%Y-%m-%d")
    )

    df["local_hour"] = df["timestamp_local"].dt.hour

    df["day_type"] = np.where(
        df["timestamp_local"].dt.dayofweek >= 5,
        "Weekend",
        "Weekday"
    )

    observed = df["record_status"].eq("observed")

    p = df["P_kW__mean_analysis"]

    df["energy_import_kwh"] = p.clip(lower=0) * 0.25
    df["negative_power_kwh"] = (-p).clip(lower=0) * 0.25
    df["energy_net_kwh"] = p * 0.25

    energy_columns = [
        "energy_import_kwh",
        "negative_power_kwh",
        "energy_net_kwh"
    ]

    df.loc[~observed, energy_columns] = np.nan

    return df


try:
    df = load_data()
except Exception as e:
    st.error(f"Unable to load dataset: {e}")
    st.stop()

# ------------------------------------------------------------
# 4. Application styling
# ------------------------------------------------------------

st.markdown('''
<style>
.block-container {
    padding-top: 1.5rem;
}
.main-title {
    color: #172B4D;
    font-size: 30px;
    font-weight: 750;
}
.sub-title {
    color: #65748B;
    font-size: 14px;
}
div[data-testid="stMetric"] {
    background: white;
    border: 1px solid #E5EAF0;
    padding: 14px;
    border-radius: 10px;
}
</style>
''', unsafe_allow_html=True)

st.markdown(
    '<div class="main-title">URJAOS | Energy Intelligence</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="sub-title">'
    'Plant Control Tower | Industrial Energy Analytics'
    '</div>',
    unsafe_allow_html=True
)

st.warning(
    "Data scope: HIPE measured reference data from a German "
    "power-electronics factory. This is not actual data from "
    "the simulated Indian forging factory."
)

# ------------------------------------------------------------
# 5. Sidebar filters
# ------------------------------------------------------------

st.sidebar.title("UrjaOS Navigation")

page = st.sidebar.radio(
    "Select module",
    [
        "Plant Control Tower",
        "Machine Diagnostics",
        "Data Quality & Scope",
        "Factory Configuration & KPIs",
        "Savings & Performance",
        "Production Optimiser",
        "Supervisor Action Centre",
        "Carbon Passport"
    ]
)

min_date = pd.to_datetime(
    df["local_date"].min()
).date()

max_date = pd.to_datetime(
    df["local_date"].max()
).date()

HIPE_PAGES = [
    "Plant Control Tower",
    "Machine Diagnostics",
    "Data Quality & Scope"
]

if page in HIPE_PAGES:

    date_range = st.sidebar.date_input(
        "Select HIPE reference date range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date
    )

    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_date, end_date = date_range
    else:
        start_date = date_range
        end_date = date_range

else:

    start_date = min_date
    end_date = max_date

if start_date > end_date:
    st.error("Start date must be before end date.")
    st.stop()

filtered = df[
    (pd.to_datetime(df["local_date"]).dt.date >= start_date)
    & (pd.to_datetime(df["local_date"]).dt.date <= end_date)
].copy()

observed = filtered[
    filtered["record_status"] == "observed"
].copy()

plant = observed[
    observed["machine"] == "MainTerminal"
].copy()

if plant.empty:
    st.warning("No MainTerminal observations in selected period.")
    st.stop()

# ------------------------------------------------------------
# 6. Calculate main analytics
# ------------------------------------------------------------

total_energy = plant["energy_import_kwh"].sum()

average_load = plant["P_kW__mean_analysis"].mean()

plant_p10 = plant["P_kW__mean_analysis"].quantile(0.10)

daily = (
    plant.groupby("local_date", as_index=False)
    .agg(
        energy_kwh=("energy_import_kwh", "sum"),
        mean_load_kw=("P_kW__mean_analysis", "mean"),
        peak_sample_kw=("P_kW__maximum", "max"),
        intervals=("timestamp_utc", "size")
    )
)

daily["local_date"] = pd.to_datetime(daily["local_date"])

daily["day_type"] = np.where(
    daily["local_date"].dt.dayofweek >= 5,
    "Weekend",
    "Weekday"
)

daily["observed_hours"] = daily["intervals"] * 0.25

daily["average_load_kw"] = (
    daily["energy_kwh"] / daily["observed_hours"]
)

comparison = (
    daily.groupby("day_type")
    ["energy_kwh"].mean()
)

weekday = comparison.get("Weekday", np.nan)
weekend = comparison.get("Weekend", np.nan)

weekend_reduction = (
    (weekday - weekend) / weekday * 100
    if pd.notna(weekday) and weekday > 0 and pd.notna(weekend)
    else np.nan
)

# Hourly curve: average daily hourly means.
hourly_daily = (
    plant.groupby(
        ["local_date", "day_type", "local_hour"],
        as_index=False
    )
    .agg(power_kw=("P_kW__mean_analysis", "mean"))
)

hourly = (
    hourly_daily.groupby(
        ["day_type", "local_hour"],
        as_index=False
    )
    .agg(power_kw=("power_kw", "mean"))
)

# Low-load windows.
plant = plant.sort_values("timestamp_utc").copy()

plant["below_p10"] = (
    plant["P_kW__mean_analysis"] <= plant_p10
)

low = plant[plant["below_p10"]].copy()

low["block"] = (
    low["timestamp_utc"]
    .diff()
    .ne(pd.Timedelta(minutes=15))
    .cumsum()
)

windows = (
    low.groupby("block")
    .agg(
        start_utc=("timestamp_utc", "min"),
        end_utc=("timestamp_utc", "max"),
        intervals=("timestamp_utc", "size"),
        average_power_kw=("P_kW__mean_analysis", "mean")
    )
    .reset_index(drop=True)
)

windows["duration_hours"] = windows["intervals"] * 0.25

windows = windows[
    windows["duration_hours"] >= 1
].copy()

if not windows.empty:
    windows["start_local"] = (
        windows["start_utc"]
        .dt.tz_convert("Europe/Berlin")
        .dt.strftime("%d %b %Y %H:%M")
    )

    windows["end_local"] = (
        windows["end_utc"]
        .dt.tz_convert("Europe/Berlin")
        .dt.strftime("%d %b %Y %H:%M")
    )

# Machine diagnostics.
machine_rows = []

for machine, g in filtered.groupby("machine"):

    g = g[g["record_status"] == "observed"].copy()

    if g.empty:
        continue

    p = g["P_kW__mean_analysis"]

    machine_rows.append({
        "Machine": machine,
        "Positive import (kWh)": g["energy_import_kwh"].sum(),
        "Negative magnitude (kWh)": g["negative_power_kwh"].sum(),
        "Net energy (kWh)": g["energy_net_kwh"].sum(),
        "Missing intervals": (
            (filtered["machine"] == machine)
            & (filtered["record_status"] == "missing_timestamp")
        ).sum(),
        "Negative-power intervals": (p < 0).sum(),
        "Average power (kW)": p.mean()
    })

machine_summary = pd.DataFrame(machine_rows)

# ------------------------------------------------------------
# 7. PAGE 1 - PLANT CONTROL TOWER
# ------------------------------------------------------------

if page == "Plant Control Tower":

    st.subheader("Plant Energy Overview")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
    "Plant Energy (kWh)",
    f"{total_energy:,.0f}"
    )

    c2.metric(
        "Average Load",
        f"{average_load:.2f} kW"
    )

    c3.metric(
        "P10 Load Threshold",
        f"{plant_p10:.2f} kW"
    )

    c4.metric(
        "Weekend Energy Reduction",
        f"{weekend_reduction:.1f}%"
        if pd.notna(weekend_reduction)
        else "N/A"
    )

    st.caption(
        f"Selected period: {start_date} to {end_date} | "
        f"{len(plant):,} observed 15-minute intervals"
    )

    st.divider()

    st.subheader("Daily Plant Electricity Consumption")

    fig_daily = px.line(
        daily,
        x="local_date",
        y="energy_kwh",
        markers=True,
        labels={
            "local_date": "Date",
            "energy_kwh": "Energy (kWh)"
        }
    )

    fig_daily.update_layout(
        template="plotly_white",
        height=360
    )

    st.plotly_chart(fig_daily, use_container_width=True)

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Hourly Load Curve")

        fig_hour = px.line(
            hourly,
            x="local_hour",
            y="power_kw",
            color="day_type",
            markers=True,
            labels={
                "local_hour": "Local hour",
                "power_kw": "Average load (kW)",
                "day_type": "Day type"
            }
        )

        fig_hour.update_layout(
            template="plotly_white",
            height=360,
            xaxis=dict(dtick=1)
        )

        st.plotly_chart(
            fig_hour,
            use_container_width=True
        )

    with col2:
        st.subheader("Plant Load Distribution")

        fig_hist = px.histogram(
            plant,
            x="P_kW__mean_analysis",
            nbins=45,
            labels={
                "P_kW__mean_analysis": "Average power (kW)"
            }
        )

        fig_hist.add_vline(
            x=plant_p10,
            line_dash="dash",
            annotation_text=f"P10 {plant_p10:.2f} kW"
        )

        fig_hist.update_layout(
            template="plotly_white",
            height=360
        )

        st.plotly_chart(
            fig_hist,
            use_container_width=True
        )

    st.subheader("Potential Low-Load Windows")

    if windows.empty:
        st.info("No sustained low-load windows detected.")
    else:
        st.caption(
            "Candidates for operational review, not confirmed wastage."
        )

        st.dataframe(
            windows[
                [
                    "start_local",
                    "end_local",
                    "duration_hours",
                    "average_power_kw"
                ]
            ].round(3),
            use_container_width=True,
            hide_index=True
        )
            # =====================================================
    # URJAOS UNIFIED FACTORY PERFORMANCE SNAPSHOT
    # =====================================================

    st.divider()

    st.subheader("Unified Factory Performance Snapshot")

    st.caption(
        "Latest results available from the other UrjaOS modules "
        "in the current application session."
    )

    # Retrieve results from other modules
    savings_result = st.session_state.get(
        "urjaos_savings_results"
    )

    carbon_result = st.session_state.get(
        "urjaos_carbon_passport_result"
    )

    optimizer_result = st.session_state.get(
        "urjaos_optimizer_result_v2"
    )

    action_log = st.session_state.get(
        "urjaos_action_log",
        []
    )

    # -----------------------------------------------------
    # 1. SAVINGS AND EFFICIENCY
    # -----------------------------------------------------

    st.markdown("### 1. Energy and Financial Performance")

    if savings_result:

        s1, s2, s3, s4 = st.columns(4)

        s1.metric(
            "Energy savings (kWh)",
            f"{savings_result['Energy savings kWh']:,.0f}"
        )

        s2.metric(
            "SEC improvement",
            f"{savings_result['SEC improvement percentage']:.2f}%"
        )

        s3.metric(
            "Electricity cost impact",
            f"₹{savings_result['Electricity cost impact INR']:,.0f}"
        )

        s4.metric(
            "Estimated payback",
            (
                f"{savings_result['Payback months']:.2f} months"
                if savings_result["Payback months"] is not None
                else "N/A"
            )
        )

        st.caption(
            "Comparison data basis: "
            + savings_result["Data basis"]
        )

    else:

        st.info(
            "No savings comparison is available yet. "
            "Generate a result in Savings & Performance."
        )

    # -----------------------------------------------------
    # 2. CARBON PERFORMANCE
    # -----------------------------------------------------

    st.divider()

    st.markdown("### 2. Carbon Performance")

    if carbon_result:

        carbon_summary = carbon_result["summary"]

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Scope 1 emissions",
            f"{carbon_summary['Scope 1 emissions (tCO2e)']:,.3f} tCO2e"
        )

        c2.metric(
            "Scope 2 emissions",
            f"{carbon_summary['Scope 2 emissions (tCO2e)']:,.3f} tCO2e"
        )

        c3.metric(
            "Total emissions",
            f"{carbon_summary['Total emissions (tCO2e)']:,.3f} tCO2e"
        )

        st.caption(
            "Carbon data basis: "
            + carbon_summary["Data basis"]
        )

        st.caption(
            "Carbon intensity: "
                  intensity_value = carbon_summary[
            "Carbon intensity (kgCO2e per production unit)"
        ]

        production_unit = carbon_summary["Production unit"]

        st.caption(
            f"Carbon intensity: {intensity_value:.4f} "
            f"kgCO2e/{production_unit}"
        )
        )

    else:

        st.info(
            "No Carbon Passport result is available yet. "
            "Generate a report in Carbon Passport."
        )

    # -----------------------------------------------------
    # 3. PRODUCTION OPTIMISATION
    # -----------------------------------------------------

    st.divider()

    st.markdown("### 3. Production Optimisation")

    if optimizer_result:

        o1, o2, o3 = st.columns(3)

        o1.metric(
            "Estimated tariff saving",
            f"₹{optimizer_result['saving']:,.2f}"
        )

        o2.metric(
            "Recommended peak demand",
            f"{optimizer_result['opt_peak']:,.1f} kW"
        )

        o3.metric(
            "Batch energy",
            f"{optimizer_result['total_energy']:,.1f} kWh"
        )

        st.caption(
            "Planning data basis: "
            + optimizer_result["data_basis"]
        )

        st.caption(
            "Tariff savings arise from production rescheduling. "
            "They do not represent a reduction in batch electricity consumption."
        )

    else:

        st.info(
            "No production optimisation result is available yet. "
            "Generate a schedule in Production Optimiser."
        )

    # -----------------------------------------------------
    # 4. SUPERVISOR ACTIONS
    # -----------------------------------------------------

    st.divider()

    st.markdown("### 4. Supervisor Action Status")

    if action_log:

        latest_action = action_log[-1]

        a1, a2, a3 = st.columns(3)

        a1.metric(
            "Total recorded decisions",
            f"{len(action_log)}"
        )

        a2.metric(
            "Latest decision",
            latest_action["Decision"]
        )

        a3.metric(
            "Last supervisor",
            latest_action["Supervisor"]
        )

        st.caption(
            "Latest decision timestamp: "
            + latest_action["Decision timestamp"]
        )

    else:

        st.info(
            "No supervisor decisions have been recorded in this session."
        )

    # -----------------------------------------------------
    # 5. DATA SCOPE AND TRANSPARENCY
    # -----------------------------------------------------

    st.divider()

    st.subheader("Data Scope and Interpretation")

    st.warning(
        "The Plant Energy Overview above uses measured HIPE reference "
        "data from a German power-electronics factory. The factory "
        "performance snapshots below use separate results from the "
        "UrjaOS modules. Do not combine these figures to calculate "
        "a single factory SEC or carbon footprint."
    )

    st.caption(
        "Cross-module results are session-based. Refreshing or restarting "
        "the application may clear them. Persistent integrated reporting "
        "will require a shared database and common factory record."
    )

# ------------------------------------------------------------
# 8. PAGE 2 - MACHINE DIAGNOSTICS
# ------------------------------------------------------------

elif page == "Machine Diagnostics":

    st.subheader("Machine-Level Energy Diagnostics")

    machine_options = sorted(
        machine_summary["Machine"].tolist()
    )

    selected_machines = st.multiselect(
        "Select machine meters",
        machine_options,
        default=[
            m for m in machine_options
            if m != "MainTerminal"
        ]
    )

    selected = machine_summary[
        machine_summary["Machine"].isin(selected_machines)
        & (machine_summary["Machine"] != "MainTerminal")
    ].copy()

    st.caption(
        "Individual meters are diagnostic sub-meter readings. "
        "They do not reconcile the full plant total."
    )

    if selected.empty:
        st.info("Select one or more machine meters.")
    else:
        fig_machine = px.bar(
            selected.sort_values(
                "Positive import (kWh)",
                ascending=False
            ),
            x="Machine",
            y="Positive import (kWh)",
            title="Positive Energy Import by Selected Machine"
        )

        fig_machine.update_layout(
            template="plotly_white",
            height=400
        )

        st.plotly_chart(
            fig_machine,
            use_container_width=True
        )

        st.dataframe(
            selected.round(4),
            use_container_width=True,
            hide_index=True
        )

# ------------------------------------------------------------
# 9. PAGE 3 - DATA QUALITY
# ------------------------------------------------------------

elif page == "Data Quality & Scope":

    st.subheader("Measurement Quality")

    quality_rows = []

    for machine, g in filtered.groupby("machine"):

        observed_count = (
            g["record_status"] == "observed"
        ).sum()

        missing_count = (
            g["record_status"] == "missing_timestamp"
        ).sum()

        quality_rows.append({
            "Machine": machine,
            "Expected intervals": len(g),
            "Observed intervals": observed_count,
            "Missing intervals": missing_count,
            "Coverage (%)": (
                observed_count / len(g) * 100
                if len(g) else np.nan
            )
        })

    quality = pd.DataFrame(quality_rows)

    st.dataframe(
        quality.round(2),
        use_container_width=True,
        hide_index=True
    )

    st.subheader("Measurement Treatment")

    st.markdown('''
    - MainTerminal is the plant-level energy source.
    - MainTerminal must not be added to individual machine meters.
    - PickAndPlaceUnit exact −0.01 kW readings are adjusted only
      in the analytical copy.
    - Other negative readings are preserved and flagged.
    - Missing intervals remain null, not zero.
    - Interval energy is estimated from 15-minute mean power.
    ''')

    st.subheader("Data Source")

    st.info('''
    HIPE three-month feature archive, 1 October to
    31 December 2017.

    Measured reference data from a German power-electronics
    factory. It is used to validate load analytics and is
    not a measurement of an Indian forging factory.
    ''')
elif page == "Factory Configuration & KPIs":

    factory_kpis.render_factory_kpis()

elif page == "Savings & Performance":

    savings_module.render_savings_module()
    
elif page == "Production Optimiser":

    optimizer_module.render_optimizer_module()
    
elif page == "Supervisor Action Centre":

    action_centre.render_action_centre()
elif page == "Carbon Passport":

    carbon_passport.render_carbon_passport()

# ------------------------------------------------------------
# 10. Footer
# ------------------------------------------------------------

st.divider()

st.caption(
    "URJAOS | Industrial Energy Intelligence | "
    "Prototype v1.0 | HIPE reference data"
)
