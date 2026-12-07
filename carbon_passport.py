import streamlit as st
import pandas as pd
from datetime import date


INDUSTRIES = [
    "Forging & Foundry",
    "Automotive Components",
    "Textiles",
    "Ceramics",
    "Plastics",
    "Food Processing",
    "Other Manufacturing"
]

REPORTING_PERIODS = [
    "Daily",
    "Weekly",
    "Monthly",
    "Quarterly (3 months)",
    "Half-yearly (6 months)",
    "Annual"
]

OUTPUT_UNITS = [
    "tonnes",
    "kg",
    "good parts",
    "batches",
    "m²",
    "litres"
]


def render_carbon_passport():

    st.title("Factory Carbon Passport")

    st.markdown(
        "Calculate factory-level Scope 1 and Scope 2 emissions "
        "and prepare a downloadable carbon report."
    )

    st.info(
        "This MVP covers direct Scope 1 sources and purchased "
        "electricity under location-based Scope 2. It does not "
        "calculate Scope 3 or carbon offsets."
    )

    # --------------------------------------------------
    # 1. FACTORY AND REPORTING DETAILS
    # --------------------------------------------------

    with st.form("urjaos_carbon_passport_form"):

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
                "Primary manufacturing process",
                placeholder="e.g. Induction heating"
            )

        with c2:

            reporting_period = st.selectbox(
                "Reporting period",
                REPORTING_PERIODS,
                index=2
            )

            period_end_date = st.date_input(
                "Period ending date",
                value=date.today()
            )

            data_basis = st.selectbox(
                "Nature of data",
                [
                    "User-entered factory records",
                    "Illustrative / simulated scenario"
                ]
            )

        production_unit = st.selectbox(
            "Production measurement unit",
            OUTPUT_UNITS
        )

        good_production = st.number_input(
            f"Total good production ({production_unit})",
            min_value=0.0,
            value=1000.0,
            step=10.0
        )

        reporting_boundary = st.text_area(
            "Reporting boundary and assumptions",
            value=(
                "Factory operations. Scope 1 direct sources and "
                "purchased electricity under location-based Scope 2."
            ),
            help=(
                "Describe the site, processes, activities and "
                "emission sources included or excluded."
            )
        )

        # --------------------------------------------------
        # 2. SCOPE 1 INPUTS
        # --------------------------------------------------

        st.divider()

        st.header("2. Scope 1 — Direct Emissions")

        st.caption(
            "Enter direct emission sources such as diesel, LPG, "
            "natural gas, furnace oil, refrigerant leakage or "
            "other direct process emissions."
        )

        st.warning(
            "Every emission factor must be expressed in kg CO2e "
            "per stated activity unit. Enter a traceable source "
            "and version for every source with non-zero activity."
        )

        scope1_default = pd.DataFrame([
            {
                "Source": "Diesel",
                "Activity amount": 0.0,
                "Unit": "litres",
                "Emission factor (kgCO2e/unit)": 0.0,
                "Factor source / version": ""
            }
        ])

        scope1_editor = st.data_editor(
            scope1_default,
            num_rows="dynamic",
            hide_index=True,
            use_container_width=True,
            column_config={
                "Source": st.column_config.TextColumn(
                    "Direct emission source"
                ),
                "Activity amount": st.column_config.NumberColumn(
                    "Activity amount",
                    min_value=0.0,
                    step=10.0,
                    format="%.3f"
                ),
                "Unit": st.column_config.TextColumn(
                    "Activity unit",
                    help="Examples: litres, kg, SCM or kg refrigerant"
                ),
                "Emission factor (kgCO2e/unit)": (
                    st.column_config.NumberColumn(
                        "Emission factor (kg CO2e per unit)",
                        min_value=0.0,
                        step=0.01,
                        format="%.6f"
                    )
                ),
                "Factor source / version": st.column_config.TextColumn(
                    "Emission factor source / version"
                )
            },
            key="urjaos_scope1_editor"
        )

        # --------------------------------------------------
        # 3. SCOPE 2 INPUTS
        # --------------------------------------------------

        st.divider()

        st.header("3. Scope 2 — Purchased Electricity")

        st.caption(
            "This MVP uses the location-based method for "
            "purchased grid electricity."
        )

        scope2_col1, scope2_col2 = st.columns(2)

        with scope2_col1:

            electricity_kwh = st.number_input(
                "Purchased electricity consumption (kWh)",
                min_value=0.0,
                value=0.0,
                step=1000.0
            )

        with scope2_col2:

            scope2_factor = st.number_input(
                "Grid emission factor (kg CO2e/kWh)",
                min_value=0.0,
                value=0.0,
                step=0.01,
                format="%.6f"
            )

        scope2_source = st.text_input(
            "Grid emission factor source / version",
            placeholder="Enter official source, version and year"
        )

        st.caption(
            "Enter the factor in kg CO2e/kWh. For example, a factor "
            "published in tonnes CO2e/MWh has the same numerical "
            "value when converted to kg CO2e/kWh."
        )

        # --------------------------------------------------
        # 4. DATA QUALITY CONFIRMATION
        # --------------------------------------------------

        st.divider()

        st.header("4. Data Quality Confirmation")

        factor_confirmation = st.checkbox(
            "I confirm that activity quantities, production output "
            "and electricity consumption refer to the selected "
            "reporting period, and that emission factors use the "
            "units specified above."
        )

        submitted = st.form_submit_button(
            "Calculate Factory Carbon Footprint",
            type="primary",
            use_container_width=True
        )

    # --------------------------------------------------
    # 5. VALIDATION AND CALCULATION
    # --------------------------------------------------

    if submitted:

        st.session_state.pop(
            "urjaos_carbon_passport_result",
            None
        )

        scope1 = scope1_editor.copy()

        scope1["Activity amount"] = pd.to_numeric(
            scope1["Activity amount"],
            errors="coerce"
        ).fillna(0.0)

        scope1["Emission factor (kgCO2e/unit)"] = pd.to_numeric(
            scope1["Emission factor (kgCO2e/unit)"],
            errors="coerce"
        ).fillna(0.0)

        scope1["Source"] = (
            scope1["Source"].fillna("").astype(str).str.strip()
        )

        scope1["Unit"] = (
            scope1["Unit"].fillna("").astype(str).str.strip()
        )

        scope1["Factor source / version"] = (
            scope1["Factor source / version"]
            .fillna("")
            .astype(str)
            .str.strip()
        )

        active_scope1 = scope1[
            scope1["Activity amount"] > 0
        ].copy()

        errors = []

        if not factory_name.strip():
            errors.append("Enter the factory name.")

        if good_production <= 0:
            errors.append(
                "Good production must be greater than zero."
            )

        if not reporting_boundary.strip():
            errors.append(
                "Describe the reporting boundary."
            )

        if not factor_confirmation:
            errors.append(
                "Confirm the reporting-period and unit consistency."
            )

        if (
            scope1["Activity amount"] < 0
        ).any() or (
            scope1["Emission factor (kgCO2e/unit)"] < 0
        ).any():
            errors.append(
                "Scope 1 activity and emission factors cannot be negative."
            )

        for _, row in active_scope1.iterrows():

            if not row["Source"]:
                errors.append(
                    "Every active Scope 1 source needs a source name."
                )
                break

            if not row["Unit"]:
                errors.append(
                    f"Enter the activity unit for {row['Source']}."
                )
                break

            if row["Emission factor (kgCO2e/unit)"] <= 0:
                errors.append(
                    f"Enter a positive emission factor for {row['Source']}."
                )
                break

            if not row["Factor source / version"]:
                errors.append(
                    f"Enter the factor source / version for {row['Source']}."
                )
                break

        if electricity_kwh > 0:

            if scope2_factor <= 0:
                errors.append(
                    "Enter a positive Scope 2 grid emission factor."
                )

            if not scope2_source.strip():
                errors.append(
                    "Enter the Scope 2 grid emission factor source / version."
                )

        if errors:

            for error in errors:
                st.error(error)

        else:

            # Scope 1: activity x emission factor
            active_scope1["Emissions (kgCO2e)"] = (
                active_scope1["Activity amount"]
                * active_scope1["Emission factor (kgCO2e/unit)"]
            )

            active_scope1["Emissions (tCO2e)"] = (
                active_scope1["Emissions (kgCO2e)"] / 1000
            )

            scope1_kg = active_scope1[
                "Emissions (kgCO2e)"
            ].sum()

            scope1_tonnes = scope1_kg / 1000

            # Scope 2: electricity x grid emission factor
            scope2_kg = (
                electricity_kwh * scope2_factor
            )

            scope2_tonnes = scope2_kg / 1000

            # Total emissions
            total_kg = scope1_kg + scope2_kg
            total_tonnes = total_kg / 1000

            # Production-normalised carbon intensity
            carbon_intensity = (
                total_kg / good_production
            )

            if total_kg > 0:

                scope1_share = (
                    scope1_kg / total_kg * 100
                )

                scope2_share = (
                    scope2_kg / total_kg * 100
                )

            else:

                scope1_share = 0.0
                scope2_share = 0.0

            summary = {
                "Factory": factory_name.strip(),
                "Industry": industry,
                "Process": process,
                "Reporting period": reporting_period,
                "Period ending date": str(period_end_date),
                "Data basis": data_basis,
                "Production unit": production_unit,
                "Good production": good_production,
                "Reporting boundary": reporting_boundary,
                "Scope 1 emissions (tCO2e)": scope1_tonnes,
                "Scope 2 emissions (tCO2e)": scope2_tonnes,
                "Total emissions (tCO2e)": total_tonnes,
                "Carbon intensity (kgCO2e per production unit)": (
                    carbon_intensity
                ),
                "Scope 1 share (%)": scope1_share,
                "Scope 2 share (%)": scope2_share,
                "Purchased electricity (kWh)": electricity_kwh,
                "Scope 2 emission factor (kgCO2e/kWh)": scope2_factor,
                "Scope 2 factor source / version": scope2_source
            }

            st.session_state[
                "urjaos_carbon_passport_result"
            ] = {
                "summary": summary,
                "scope1_detail": active_scope1
            }

    # --------------------------------------------------
    # 6. DISPLAY RESULTS
    # --------------------------------------------------

    result = st.session_state.get(
        "urjaos_carbon_passport_result"
    )

    if result:

        summary = result["summary"]
        scope1_detail = result["scope1_detail"]

        st.divider()

        st.header("5. Factory Carbon Footprint")

        if summary["Data basis"] == (
            "Illustrative / simulated scenario"
        ):

            st.warning(
                "Illustrative results. These are not measured or "
                "independently verified factory emissions."
            )

        else:

            st.info(
                "Results use user-entered records and emission factors. "
                "They have not been independently assured."
            )

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Scope 1 emissions",
            f"{summary['Scope 1 emissions (tCO2e)']:,.3f} tCO2e"
        )

        c2.metric(
            "Scope 2 emissions",
            f"{summary['Scope 2 emissions (tCO2e)']:,.3f} tCO2e"
        )

        c3.metric(
            "Total factory emissions",
            f"{summary['Total emissions (tCO2e)']:,.3f} tCO2e"
        )

        st.subheader("6. Carbon Intensity")

        intensity_value = summary[
            "Carbon intensity (kgCO2e per production unit)"
        ]

        st.metric(
            f"Emissions per {summary['Production unit']}",
            f"{intensity_value:,.4f} kgCO2e/{summary['Production unit']}"
        )

        st.subheader("7. Emissions Breakdown")

        breakdown = pd.DataFrame([
            {
                "Emission category": "Scope 1 — Direct emissions",
                "Emissions (tCO2e)": (
                    summary["Scope 1 emissions (tCO2e)"]
                ),
                "Share (%)": summary["Scope 1 share (%)"]
            },
            {
                "Emission category": (
                    "Scope 2 — Purchased electricity "
                    "(location-based)"
                ),
                "Emissions (tCO2e)": (
                    summary["Scope 2 emissions (tCO2e)"]
                ),
                "Share (%)": summary["Scope 2 share (%)"]
            }
        ])

        st.dataframe(
            breakdown,
            hide_index=True,
            use_container_width=True
        )

        st.subheader("8. Scope 1 Source Breakdown")

        if not scope1_detail.empty:

            st.dataframe(
                scope1_detail,
                hide_index=True,
                use_container_width=True
            )

        else:

            st.info(
                "No Scope 1 activity was entered for this reporting period."
            )

        st.subheader("9. Reporting Boundary and Factor Disclosure")

        st.write(
            "**Reporting boundary:** "
            + summary["Reporting boundary"]
        )

        st.write(
            "**Scope 2 method:** Location-based purchased electricity"
        )

        st.write(
            "**Scope 2 factor source:** "
            + (
                summary["Scope 2 factor source / version"]
                if summary["Scope 2 factor source / version"]
                else "Not applicable — no electricity consumption entered"
            )
        )

        st.subheader("10. Download Carbon Passport")

        summary_df = pd.DataFrame([summary])

        st.download_button(
            "Download Carbon Passport Summary (CSV)",
            data=summary_df.to_csv(index=False).encode("utf-8"),
            file_name="UrjaOS_Carbon_Passport_Summary.csv",
            mime="text/csv",
            use_container_width=True
        )

        st.download_button(
            "Download Scope 1 Source Details (CSV)",
            data=scope1_detail.to_csv(index=False).encode("utf-8"),
            file_name="UrjaOS_Scope1_Source_Details.csv",
            mime="text/csv",
            use_container_width=True
        )

        st.caption(
            "This prototype reports Scope 1 and location-based Scope 2 "
            "for the selected boundary. It does not include Scope 3, "
            "market-based electricity accounting, offsets or external "
            "assurance. Factor sources and reporting assumptions should "
            "be reviewed before sharing the report with a customer."
        )
