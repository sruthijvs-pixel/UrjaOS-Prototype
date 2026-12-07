
import streamlit as st
import pandas as pd


# ============================================================
# URJAOS | MULTI-INDUSTRY FACTORY CONFIGURATION
# ============================================================

INDUSTRY_CONFIG = {
    "Forging & Foundry": {
        "processes": [
            "Melting and casting",
            "Forging and pressing",
            "Heat treatment",
            "Finishing"
        ],
        "machines": [
            "Induction furnace",
            "Reheating furnace",
            "Hydraulic press",
            "Forging hammer",
            "Air compressor",
            "Heat-treatment furnace",
            "Shot blasting machine"
        ]
    },

    "Automotive Components": {
        "processes": [
            "Machining",
            "Stamping and pressing",
            "Welding",
            "Heat treatment",
            "Assembly"
        ],
        "machines": [
            "CNC machining centre",
            "Hydraulic press",
            "Welding line",
            "Heat-treatment furnace",
            "Parts washing machine",
            "Air compressor",
            "Assembly line"
        ]
    },

    "Textiles": {
        "processes": [
            "Spinning",
            "Weaving",
            "Dyeing and processing",
            "Finishing"
        ],
        "machines": [
            "Spinning machine",
            "Weaving loom",
            "Dyeing machine",
            "Stenter",
            "Air compressor",
            "Boiler"
        ]
    },

    "Ceramics": {
        "processes": [
            "Raw material preparation",
            "Forming",
            "Firing and kiln operations",
            "Glazing and finishing"
        ],
        "machines": [
            "Kiln",
            "Industrial dryer",
            "Ball mill",
            "Glazing line",
            "Air compressor",
            "Grinding machine"
        ]
    },

    "Plastics": {
        "processes": [
            "Injection moulding",
            "Extrusion",
            "Blow moulding",
            "Finishing and packaging"
        ],
        "machines": [
            "Injection moulding machine",
            "Extruder",
            "Blow moulding machine",
            "Industrial chiller",
            "Material dryer",
            "Air compressor"
        ]
    },

    "Food Processing": {
        "processes": [
            "Cleaning and preparation",
            "Cooking and processing",
            "Cooling and refrigeration",
            "Packaging"
        ],
        "machines": [
            "Industrial refrigeration",
            "Boiler",
            "Pasteuriser",
            "Industrial dryer",
            "Grinding machine",
            "Packaging line",
            "Conveyor"
        ]
    }
}


OUTPUT_UNITS = [
    "tonnes",
    "kg",
    "good parts",
    "batches",
    "m²",
    "litres"
]


def render_factory_kpis():

    st.title("Factory Configuration & Production Intelligence")

    st.markdown(
        "Configure your manufacturing facility and calculate "
        "production-normalised energy and financial KPIs."
    )

    st.info(
        "This is the common UrjaOS calculation engine. "
        "Industry-specific equipment and production units can "
        "be configured without changing the underlying KPI logic."
    )

    # --------------------------------------------------------
    # 1. INDUSTRY CONFIGURATION
    # --------------------------------------------------------

    st.header("1. Factory Profile")

    industry = st.selectbox(
        "Select manufacturing industry",
        list(INDUSTRY_CONFIG.keys()),
        key="factory_industry"
    )

    config = INDUSTRY_CONFIG[industry]

    st.caption(
        "Select the primary process and equipment installed "
        "at your factory."
    )

    # --------------------------------------------------------
    # 2. FACTORY INPUT FORM
    # --------------------------------------------------------

    with st.form("factory_kpi_form"):

        factory_name = st.text_input(
            "Factory name",
            placeholder="Enter factory name"
        )

                c1, c2 = st.columns(2)

        with c1:
            process = st.selectbox(
                "Primary manufacturing process",
                config["processes"]
            )

            output_unit = st.selectbox(
                "Production measurement unit",
                OUTPUT_UNITS
            )

        with c2:
            reporting_period = st.selectbox(
                "Reporting period",
                [
                    "Daily",
                    "Weekly",
                    "Monthly",
                    "Quarterly (3 months)",
                    "Half-yearly (6 months)",
                    "Annual"
                ],
                index=2
            )

            period_end_date = st.date_input(
                "Period ending date"
            )

            data_basis = st.selectbox(
                "Nature of data",
                [
                    "User-entered factory data",
                    "Illustrative / simulated scenario"
                ]
            )

        selected_machines = st.multiselect(
            "Select equipment installed",
            config["machines"]
        )

        st.divider()

        st.header("2. Production Data")

        c1, c2 = st.columns(2)

        with c1:
            total_output = st.number_input(
                f"Total production output ({output_unit})",
                min_value=0.0,
                value=0.0,
                step=1.0
            )

        with c2:
            good_output = st.number_input(
                f"Good production output ({output_unit})",
                min_value=0.0,
                value=0.0,
                step=1.0
            )

        st.caption(
            "Rejected output will be calculated as total "
            "production minus good production."
        )

        st.divider()

        st.header("3. Energy and Cost Data")

        electricity_kwh = st.number_input(
            "Total electricity consumption (kWh)",
            min_value=0.0,
            value=0.0,
            step=100.0
        )

        tariff = st.number_input(
            "Electricity tariff (₹ / kWh)",
            min_value=0.0,
            value=0.0,
            step=0.5
        )

        st.divider()

        st.header("4. Carbon Accounting (Optional)")

        emission_factor = st.number_input(
            "Grid emission factor (kg CO₂e / kWh)",
            min_value=0.0,
            value=0.0,
            step=0.01,
            help=(
                "Enter a source-backed emission factor. "
                "Leave at zero when no applicable factor "
                "has been established."
            )
        )

        emission_source = st.text_input(
            "Emission-factor source / version",
            placeholder="Enter source and version, if available"
        )

        submitted = st.form_submit_button(
            "Calculate Factory Performance",
            type="primary",
            width="stretch"
        )

    # --------------------------------------------------------
    # 3. VALIDATION AND KPI CALCULATIONS
    # --------------------------------------------------------

    if submitted:

        if not factory_name.strip():
            st.error("Please enter a factory name.")

        elif total_output <= 0:
            st.error(
                "Total production output must be greater than zero."
            )

        elif good_output > total_output:
            st.error(
                "Good production cannot exceed total production."
            )

        else:

            rejected_output = total_output - good_output

            gross_sec = (
                electricity_kwh / total_output
            )

            good_sec = (
                electricity_kwh / good_output
                if good_output > 0
                else None
            )

            energy_cost = (
                electricity_kwh * tariff
            )

            energy_cost_per_good = (
                energy_cost / good_output
                if good_output > 0
                else None
            )

            yield_percent = (
                good_output / total_output * 100
            )

            carbon_tonnes = (
                electricity_kwh * emission_factor / 1000
                if emission_factor > 0
                else None
            )

            # Store results in session memory.
            # These are not permanent database records.

            result = {
                "Factory": factory_name,
                "Industry": industry,
                "Process": process,
                "Period": reporting_period,
                "Period ending date": str(period_end_date),
                "Data basis": data_basis,
                "Production unit": output_unit,
                "Total production": total_output,
                "Good production": good_output,
                "Rejected production": rejected_output,
                "Electricity consumption (kWh)": electricity_kwh,
                "Tariff (INR/kWh)": tariff,
                "Electricity cost (INR)": energy_cost,
                "Gross SEC (kWh/unit)": gross_sec,
                "Good-output SEC (kWh/unit)": good_sec,
                "Energy cost per good unit (INR)": energy_cost_per_good,
                "Production yield (%)": yield_percent,
                "Emission factor (kgCO2e/kWh)": emission_factor,
                "Estimated emissions (tCO2e)": carbon_tonnes,
                "Emission source": emission_source,
                "Selected machines": ", ".join(selected_machines)
            }

            st.session_state["factory_kpi_result"] = result

    # --------------------------------------------------------
    # 4. DISPLAY RESULTS
    # --------------------------------------------------------

    result = st.session_state.get("factory_kpi_result")

    if result:

        if result["Data basis"] == "Illustrative / simulated scenario":
            st.warning(
                "Illustrative scenario: these results are "
                "based on simulated or assumed inputs, "
                "not verified factory measurements."
            )
        else:
            st.info(
                "These calculations use user-entered factory "
                "data. They are not independently verified."
            )

        st.divider()

        st.header("Factory Performance Results")

        st.subheader(
            f"{result['Factory']} | {result['Industry']}"
        )

        unit = result["Production unit"]

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Gross SEC",
            f"{result['Gross SEC (kWh/unit)']:.3f}",
            help=f"kWh per {unit} of total output"
        )

        c2.metric(
            "Good-output SEC",
            (
                f"{result['Good-output SEC (kWh/unit)']:.3f}"
                if result["Good-output SEC (kWh/unit)"] is not None
                else "N/A"
            ),
            help=f"kWh per good {unit}"
        )

        c3.metric(
            "Energy cost per good unit",
            (
                f"₹{result['Energy cost per good unit (INR)']:.2f}"
                if result["Energy cost per good unit (INR)"] is not None
                else "N/A"
            )
        )

        c4.metric(
            "Production yield",
            f"{result['Production yield (%)']:.2f}%"
        )

        # Financial and energy summary

        st.subheader("Energy and Financial Performance")

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Electricity consumption",
            f"{result['Electricity consumption (kWh)']:,.2f} kWh"
        )

        c2.metric(
            "Electricity expenditure",
            f"₹{result['Electricity cost (INR)']:,.2f}"
        )

        c3.metric(
            "Rejected output",
            f"{result['Rejected production']:,.2f} {unit}"
        )

        # Carbon reporting

        st.subheader("Carbon Performance")

        if result["Estimated emissions (tCO2e)"] is not None:

            st.metric(
                "Estimated electricity-related emissions",
                f"{result['Estimated emissions (tCO2e)']:.4f} tCO₂e"
            )

            st.caption(
                f"Factor source: {result['Emission source'] or 'Not specified'}"
            )

        else:
            st.info(
                "Carbon estimate unavailable. Enter an applicable, "
                "source-backed emission factor to calculate it."
            )

        # Machine configuration

        st.subheader("Configured Equipment")

        if result["Selected machines"]:
            st.write(result["Selected machines"])
        else:
            st.write("No equipment selected.")

        st.caption(
            "Equipment selection records the factory configuration "
            "only. It does not imply that individual machines are "
            "connected to meters or that machine-level energy "
            "consumption has been calculated."
        )

        # KPI methodology

        with st.expander("Understand the calculations"):

            st.markdown(f"""
            **Gross SEC**

            Electricity consumption ÷ total production output

            **Good-output SEC**

            Electricity consumption ÷ good production output

            **Energy cost per good unit**

            Electricity expenditure ÷ good production output

            **Production yield**

            Good production ÷ total production × 100

            **Rejected output**

            Total production − good production

            **Electricity-related emissions**

            Electricity consumption × grid emission factor
            """)

        # Download result

        summary = pd.DataFrame([result])

        st.download_button(
            "Download Factory KPI Report (CSV)",
            data=summary.to_csv(index=False).encode("utf-8"),
            file_name="UrjaOS_Factory_KPI_Report.csv",
            mime="text/csv",
            width="stretch"
        )
