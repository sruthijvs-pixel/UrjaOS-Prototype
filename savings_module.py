
import streamlit as st
import pandas as pd
from datetime import date


# ============================================================
# URJAOS | BASELINE VS OPTIMISED PERFORMANCE
# ============================================================

PERIOD_MULTIPLIER = {
    "Daily": 365.25,
    "Weekly": 52,
    "Monthly": 12,
    "Quarterly (3 months)": 4,
    "Half-yearly (6 months)": 2,
    "Annual": 1
}

INDUSTRIES = [
    "Forging & Foundry",
    "Automotive Components",
    "Textiles",
    "Ceramics",
    "Plastics",
    "Food Processing",
    "Other Manufacturing"
]

OUTPUT_UNITS = [
    "tonnes",
    "kg",
    "good parts",
    "batches",
    "m²",
    "litres"
]


def render_savings_module():

    st.title("Baseline vs Optimised Performance")

    st.markdown(
        "Measure production-normalised energy savings, "
        "financial impact, emissions impact and investment payback."
    )

    st.info(
        "Compare two periods with equivalent production scope, "
        "process, product mix, quality standards and energy boundaries."
    )

    # --------------------------------------------------------
    # 1. INPUT FORM
    # --------------------------------------------------------

    with st.form("urjaos_savings_form"):

        st.header("1. Factory and Reporting Details")

        c1, c2 = st.columns(2)

        with c1:
            factory_name = st.text_input(
                "Factory name",
                placeholder="Enter factory name"
            )

            industry = st.selectbox(
                "Manufacturing industry",
                INDUSTRIES
            )

            process = st.text_input(
                "Manufacturing process",
                placeholder="e.g. Induction heating"
            )

        with c2:
            reporting_period = st.selectbox(
                "Comparison period",
                list(PERIOD_MULTIPLIER.keys()),
                index=2
            )

            period_end_date = st.date_input(
                "Period ending date",
                value=date.today()
            )

            output_unit = st.selectbox(
                "Production measurement unit",
                OUTPUT_UNITS
            )

        st.divider()

        # ----------------------------------------------------
        # 2. BASELINE DATA
        # ----------------------------------------------------

        st.header("2. Baseline Performance")

        st.caption(
            "Baseline means the reference period before "
            "the energy-efficiency intervention."
        )

        b1, b2 = st.columns(2)

        with b1:
            baseline_output = st.number_input(
                f"Baseline good production ({output_unit})",
                min_value=0.0,
                value=1000.0,
                step=10.0
            )

        with b2:
            baseline_energy = st.number_input(
                "Baseline electricity consumption (kWh)",
                min_value=0.0,
                value=817000.0,
                step=1000.0
            )

        # ----------------------------------------------------
        # 3. OPTIMISED DATA
        # ----------------------------------------------------

        st.divider()

        st.header("3. Optimised Performance")

        st.caption(
            "Optimised means the reporting period after "
            "implementing the efficiency intervention."
        )

        o1, o2 = st.columns(2)

        with o1:
            optimised_output = st.number_input(
                f"Optimised good production ({output_unit})",
                min_value=0.0,
                value=1000.0,
                step=10.0
            )

        with o2:
            optimised_energy = st.number_input(
                "Optimised electricity consumption (kWh)",
                min_value=0.0,
                value=727000.0,
                step=1000.0
            )

        # ----------------------------------------------------
        # 4. FINANCIAL AND ENVIRONMENTAL INPUTS
        # ----------------------------------------------------

        st.divider()

        st.header("4. Financial and Carbon Inputs")

        tariff = st.number_input(
            "Electricity tariff (₹ / kWh)",
            min_value=0.0,
            value=8.0,
            step=0.5
        )

        investment = st.number_input(
            "One-time investment (₹)",
            min_value=0.0,
            value=250000.0,
            step=10000.0
        )

        emission_factor = st.number_input(
            "Grid emission factor (kg CO₂e / kWh)",
            min_value=0.0,
            value=0.710,
            step=0.01,
            help="Enter a source-backed factor applicable to the reporting boundary."
        )

        emission_source = st.text_input(
            "Emission factor source / version",
            placeholder="Enter source, version or illustrative assumption",
            help=(
                "For simulated demonstrations, explicitly state that "
                "the factor is an illustrative assumption and not "
                "source-verified."
        )
        )

        # ----------------------------------------------------
        # 5. DATA VALIDATION
        # ----------------------------------------------------

        st.divider()

        data_basis = st.selectbox(
            "Nature of comparison data",
            [
                "User-entered factory records",
                "Illustrative / simulated scenario"
            ]
        )

        same_basis = st.checkbox(
            "I confirm that both periods use comparable products, "
            "processes, output quality and energy measurement boundaries."
        )

        submitted = st.form_submit_button(
            "Calculate Savings and Performance",
            type="primary",
            use_container_width=True
        )

    # --------------------------------------------------------
    # 6. CALCULATIONS
    # --------------------------------------------------------

    if submitted:

        if not factory_name.strip():
            st.error("Please enter the factory name.")

        elif baseline_output <= 0 or optimised_output <= 0:
            st.error(
                "Both baseline and optimised good production "
                "must be greater than zero."
            )

        elif baseline_energy <= 0:
            st.error(
                "Baseline electricity consumption must be greater than zero."
            )

        elif not same_basis:
           st.error(
               "Please confirm that both comparison periods "
               "have comparable production and energy boundaries."
            )

        elif emission_factor > 0 and not emission_source.strip():
          st.error(
                "Please enter the emission-factor source. "
                "For a simulated demonstration, label it as "
               "'Illustrative test assumption — not source-verified'."
    )

        else:

            # SEC based on good production
            baseline_sec = (
                baseline_energy / baseline_output
            )

            optimised_sec = (
                optimised_energy / optimised_output
            )

            # Normalise baseline consumption to optimised output
            expected_baseline_energy = (
                baseline_sec * optimised_output
            )

            # Positive = savings
            # Negative = additional consumption
            energy_savings = (
                expected_baseline_energy - optimised_energy
            )

            energy_savings_pct = (
                energy_savings / expected_baseline_energy * 100
            )

            sec_improvement_pct = (
                (baseline_sec - optimised_sec)
                / baseline_sec * 100
            )

            # Financial impact at a common tariff
            period_cost_impact = (
                energy_savings * tariff
            )

            annualisation_factor = (
                PERIOD_MULTIPLIER[reporting_period]
            )

            annualised_energy_impact = (
                energy_savings * annualisation_factor
            )

            annualised_cost_impact = (
                period_cost_impact * annualisation_factor
            )

            # Carbon impact
            carbon_impact = (
                energy_savings * emission_factor / 1000
            )

            # Investment payback, based on positive annualised savings
            if investment > 0 and annualised_cost_impact > 0:
                payback_months = (
                    investment / annualised_cost_impact * 12
                )
            else:
                payback_months = None

            results = {
                "Factory": factory_name,
                "Industry": industry,
                "Process": process,
                "Production unit": output_unit,
                "Reporting period": reporting_period,
                "Period ending date": str(period_end_date),
                "Production unit": output_unit,
                "Data basis": data_basis,
                "Baseline good production": baseline_output,
                "Optimised good production": optimised_output,
                "Baseline energy kWh": baseline_energy,
                "Optimised energy kWh": optimised_energy,
                "Baseline SEC": baseline_sec,
                "Optimised SEC": optimised_sec,
                "Normalised baseline energy kWh": expected_baseline_energy,
                "Energy savings kWh": energy_savings,
                "Energy savings percentage": energy_savings_pct,
                "SEC improvement percentage": sec_improvement_pct,
                "Tariff INR per kWh": tariff,
                "Electricity cost impact INR": period_cost_impact,
                "Annualised energy impact kWh": annualised_energy_impact,
                "Annualised cost impact INR": annualised_cost_impact,
                "Investment INR": investment,
                "Payback months": payback_months,
                "Emission factor kgCO2e per kWh": emission_factor,
                "Carbon impact tonnes CO2e": carbon_impact,
                "Emission source": emission_source
            }

            st.session_state["urjaos_savings_results"] = results

    # --------------------------------------------------------
    # 7. DISPLAY RESULTS
    # --------------------------------------------------------

    results = st.session_state.get("urjaos_savings_results")

    if results:

        st.divider()

        st.header("5. Performance Comparison")

        if results["Energy savings kWh"] >= 0:

            st.success(
                "The optimised scenario uses less electricity "
                "than the normalised baseline."
            )

        else:

            st.warning(
                "The optimised scenario consumes more electricity "
                "than the normalised baseline."
            )

        if results["Data basis"] == "Illustrative / simulated scenario":

            st.warning(
                "Illustrative results: these are modelled inputs "
                "and are not field-verified savings."
            )

        else:

            st.info(
                "Calculations are based on user-entered records "
                "and have not been independently verified."
            )

        sec_unit = results["Production unit"]

                sec_unit = results["Production unit"]

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            f"Baseline SEC (kWh/{sec_unit})",
            f"{results['Baseline SEC']:,.2f}"
        )

        c2.metric(
            f"Optimised SEC (kWh/{sec_unit})",
            f"{results['Optimised SEC']:,.2f}"
        )

        c3.metric(
            "SEC improvement",
            f"{results['SEC improvement percentage']:.2f}%"
        )

        c4.metric(
            "Energy savings (kWh)",
            f"{results['Energy savings kWh']:,.0f}"
        )

        st.subheader("6. Financial Impact")

        f1, f2, f3 = st.columns(3)

        f1.metric(
            "Electricity cost impact",
            f"₹{results['Electricity cost impact INR']:,.2f}"
        )

        f2.metric(
            "Annualised cost impact",
            f"₹{results['Annualised cost impact INR']:,.2f}"
        )

        if results["Payback months"] is not None:

            f3.metric(
                "Estimated payback",
                f"{results['Payback months']:.2f} months"
            )

        else:

            f3.metric(
                "Estimated payback",
                "Not available"
            )

        st.caption(
            "Annualised impact assumes that the selected period's "
            "result repeats consistently throughout the year. "
            "It is a run-rate estimate, not a forecast."
        )

        st.subheader("7. Environmental Impact")

        if results["Emission factor kgCO2e per kWh"] > 0:

            if results["Carbon impact tonnes CO2e"] >= 0:

                st.metric(
                    "Estimated emissions avoided",
                    f"{results['Carbon impact tonnes CO2e']:.3f} tCO₂e"
                )

            else:

                st.metric(
                    "Estimated additional emissions",
                    f"{abs(results['Carbon impact tonnes CO2e']):.3f} tCO₂e"
                )

            st.caption(
                "Emission source: "
                + (
                    results["Emission source"]
                    if results["Emission source"]
                    else "Not specified"
                )
            )

        else:

            st.info(
                "Enter an applicable emission factor to calculate "
                "the estimated carbon impact."
            )

        # ----------------------------------------------------
        # 8. COMPARISON TABLE
        # ----------------------------------------------------

        st.subheader("8. Baseline vs Optimised Summary")

        comparison = pd.DataFrame([
            {
                "Metric": "Good production",
                "Baseline": results["Baseline good production"],
                "Optimised": results["Optimised good production"],
                "Unit": results["Production unit"]
            },
            {
                "Metric": "Electricity consumption",
                "Baseline": results["Baseline energy kWh"],
                "Optimised": results["Optimised energy kWh"],
                "Unit": "kWh"
            },
            {
                "Metric": "Specific Energy Consumption",
                "Baseline": results["Baseline SEC"],
                "Optimised": results["Optimised SEC"],
                "Unit": "kWh per production unit"
            },
            {
                "Metric": "Energy at comparable output",
                "Baseline": results["Normalised baseline energy kWh"],
                "Optimised": results["Optimised energy kWh"],
                "Unit": "kWh"
            }
        ])

        st.dataframe(
            comparison,
            use_container_width=True,
            hide_index=True
        )

        # ----------------------------------------------------
        # 9. DOWNLOAD REPORT
        # ----------------------------------------------------

        report = pd.DataFrame([results])

        st.download_button(
            "Download Savings Verification Report (CSV)",
            data=report.to_csv(index=False).encode("utf-8"),
            file_name="UrjaOS_Savings_Comparison_Report.csv",
            mime="text/csv",
            use_container_width=True
        )

        st.caption(
            "This module calculates production-normalised savings "
            "from the supplied comparison data. Formal verification "
            "requires an agreed measurement and verification protocol, "
            "data-quality checks and documented operating conditions."
        )
