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
    "Other Manufacturing",
]


def _slot_cost(energy_kwh, duration_h, start_hour, hourly_rates):
    energy_per_hour = energy_kwh / duration_h
    return sum(
        energy_per_hour * hourly_rates[hour]
        for hour in range(start_hour, start_hour + duration_h)
    )


def _has_overlap(start_hour, duration_h, occupied_hours):
    proposed = set(range(start_hour, start_hour + duration_h))
    return bool(proposed.intersection(occupied_hours))


def _validate_jobs(jobs):
    required = [
        "Batch", "Machine", "Energy_kWh", "Duration_h",
        "Current_start_hour", "Earliest_start_hour",
        "Deadline_hour", "Priority",
    ]

    if jobs.empty:
        return "Add at least one production batch."

    for column in required:
        if column not in jobs.columns:
            return f"Missing required column: {column}"

    if jobs["Batch"].astype(str).str.strip().eq("").any():
        return "Every batch needs a batch name."

    if jobs["Machine"].astype(str).str.strip().eq("").any():
        return "Every batch needs a machine name."

    if jobs["Batch"].astype(str).duplicated().any():
        return "Batch names must be unique."

    numeric_columns = [
        "Energy_kWh", "Duration_h", "Current_start_hour",
        "Earliest_start_hour", "Deadline_hour", "Priority",
    ]
    for column in numeric_columns:
        jobs[column] = pd.to_numeric(jobs[column], errors="coerce")
        if jobs[column].isna().any():
            return f"Enter valid numeric values in {column}."

    for _, row in jobs.iterrows():
        duration = row["Duration_h"]
        current_start = row["Current_start_hour"]
        earliest = row["Earliest_start_hour"]
        deadline = row["Deadline_hour"]

        if row["Energy_kWh"] <= 0:
            return f"{row['Batch']}: energy must be greater than zero."
        if duration <= 0 or int(duration) != duration:
            return f"{row['Batch']}: duration must be a positive whole number of hours."
        if any(int(value) != value for value in [current_start, earliest, deadline]):
            return f"{row['Batch']}: start and deadline hours must be whole numbers."
        if not (0 <= earliest < deadline <= 24):
            return f"{row['Batch']}: use hours from 0 to 24, with earliest start before deadline."
        if current_start < earliest or current_start + duration > deadline:
            return f"{row['Batch']}: current schedule must fit between earliest start and deadline."
        if duration > deadline - earliest:
            return f"{row['Batch']}: there is not enough time before the deadline."

    return None


def _calculate_baseline(jobs, hourly_rates):
    occupied = {}
    rows = []

    for _, job in jobs.iterrows():
        machine = str(job["Machine"]).strip()
        start = int(job["Current_start_hour"])
        duration = int(job["Duration_h"])
        machine_hours = occupied.setdefault(machine, set())

        if _has_overlap(start, duration, machine_hours):
            return None, (
                f"The current schedule has overlapping batches on {machine}. "
                "Resolve the overlap before comparing costs."
            )

        machine_hours.update(range(start, start + duration))
        cost = _slot_cost(
            float(job["Energy_kWh"]), duration, start, hourly_rates
        )
        rows.append({
            "Batch": job["Batch"],
            "Machine": machine,
            "Current start": start,
            "Current finish": start + duration,
            "Current cost (₹)": cost,
        })

    return pd.DataFrame(rows), None


def _optimise_schedule(jobs, hourly_rates):
    occupied = {}
    rows = []

    ordered = jobs.sort_values(
        ["Deadline_hour", "Priority", "Earliest_start_hour"],
        ascending=[True, False, True],
        kind="stable",
    )

    for _, job in ordered.iterrows():
        machine = str(job["Machine"]).strip()
        duration = int(job["Duration_h"])
        earliest = int(job["Earliest_start_hour"])
        deadline = int(job["Deadline_hour"])
        machine_hours = occupied.setdefault(machine, set())
        candidates = []

        for start in range(earliest, deadline - duration + 1):
            if _has_overlap(start, duration, machine_hours):
                continue
            cost = _slot_cost(
                float(job["Energy_kWh"]), duration, start, hourly_rates
            )
            candidates.append((cost, start))

        if not candidates:
            return None, (
                f"No feasible schedule found for {job['Batch']} on {machine}. "
                "Try widening its time window or changing batch priorities."
            )

        best_cost, best_start = min(candidates, key=lambda item: (item[0], item[1]))
        machine_hours.update(range(best_start, best_start + duration))

        rows.append({
            "Batch": job["Batch"],
            "Machine": machine,
            "Recommended start": best_start,
            "Recommended finish": best_start + duration,
            "Optimised cost (₹)": best_cost,
        })

    return pd.DataFrame(rows), None


def render_optimizer_module():
    st.title("Production-aware Energy Optimiser")
    st.markdown(
        "Plan production batches around electricity tariffs while respecting "
        "machine availability, operating windows and delivery deadlines."
    )

    st.info(
        "MVP scope: a one-day, hourly, rule-based scheduling heuristic. "
        "It is a decision-support recommendation, not automatic machine control. "
        "Tariff and job inputs must be checked against actual plant conditions. "
        "For this MVP, each batch's energy is assumed to be consumed uniformly "
        "across its entered duration."
    )

    industry = st.selectbox("Manufacturing industry", INDUSTRIES)
    planning_date = st.date_input("Planning date", value=date.today())
    data_basis = st.selectbox(
        "Nature of planning data",
        ["Illustrative / simulated scenario", "User-entered factory records"],
    )

    st.subheader("1. Hourly electricity tariff")
    st.caption(
        "Edit the hourly tariff below. The starting values are illustrative only; "
        "replace them with the applicable tariff schedule from your DISCOM bill/order."
    )
    default_rates = [
        6.0 if h < 6 else 8.0 if h < 17 else 10.0 if h < 22 else 8.0
        for h in range(24)
    ]
    tariff_template = pd.DataFrame({
        "Hour": list(range(24)),
        "Tariff_₹_per_kWh": default_rates,
    })
    tariff_editor = st.data_editor(
        tariff_template,
        hide_index=True,
        use_container_width=True,
        num_rows="fixed",
        disabled=["Hour"],
        column_config={
            "Tariff_₹_per_kWh": st.column_config.NumberColumn(
                "Tariff (₹/kWh)", min_value=0.0, step=0.25, format="%.2f"
            )
        },
        key="urjaos_hourly_tariff_editor",
    )

    st.subheader("2. Production batches")
    st.caption(
        "Enter one row per batch. Hours use a 24-hour clock: 0 = midnight, "
        "8 = 8 AM, 17 = 5 PM, 24 = end of day. Each batch runs continuously."
    )
    default_jobs = pd.DataFrame([
        {
            "Batch": "Batch A", "Machine": "Furnace 1", "Energy_kWh": 240.0,
            "Duration_h": 4, "Current_start_hour": 16,
            "Earliest_start_hour": 0, "Deadline_hour": 24, "Priority": 3,
        },
        {
            "Batch": "Batch B", "Machine": "Press 1", "Energy_kWh": 100.0,
            "Duration_h": 2, "Current_start_hour": 17,
            "Earliest_start_hour": 6, "Deadline_hour": 24, "Priority": 2,
        },
        {
            "Batch": "Batch C", "Machine": "Furnace 1", "Energy_kWh": 180.0,
            "Duration_h": 3, "Current_start_hour": 20,
            "Earliest_start_hour": 0, "Deadline_hour": 24, "Priority": 1,
        },
    ])
    jobs_editor = st.data_editor(
        default_jobs,
        hide_index=True,
        use_container_width=True,
        num_rows="dynamic",
        column_config={
            "Energy_kWh": st.column_config.NumberColumn(min_value=0.0, step=10.0),
            "Duration_h": st.column_config.NumberColumn(min_value=1, max_value=24, step=1),
            "Current_start_hour": st.column_config.NumberColumn(min_value=0, max_value=23, step=1),
            "Earliest_start_hour": st.column_config.NumberColumn(min_value=0, max_value=23, step=1),
            "Deadline_hour": st.column_config.NumberColumn(min_value=1, max_value=24, step=1),
            "Priority": st.column_config.NumberColumn(min_value=1, max_value=5, step=1),
        },
        key="urjaos_batch_editor",
    )

    run = st.button("Generate Optimised Production Schedule", type="primary")

    if run:
        jobs = jobs_editor.copy()
        validation_error = _validate_jobs(jobs)

        if validation_error:
            st.error(validation_error)
            return

        tariff_values = pd.to_numeric(
            tariff_editor["Tariff_₹_per_kWh"], errors="coerce"
        )
        if tariff_values.isna().any() or (tariff_values < 0).any():
            st.error("All 24 hourly tariff values must be valid and non-negative.")
            return

        hourly_rates = {
            int(row["Hour"]): float(row["Tariff_₹_per_kWh"])
            for _, row in tariff_editor.iterrows()
        }

        baseline, baseline_error = _calculate_baseline(jobs, hourly_rates)
        if baseline_error:
            st.error(baseline_error)
            return

        optimised, optimised_error = _optimise_schedule(jobs, hourly_rates)
        if optimised_error:
            st.error(optimised_error)
            return

        comparison = baseline.merge(optimised, on=["Batch", "Machine"])
        comparison["Cost saving (₹)"] = (
            comparison["Current cost (₹)"] - comparison["Optimised cost (₹)"]
        )
        comparison["Schedule change (hours)"] = (
            comparison["Recommended start"] - comparison["Current start"]
        )

        baseline_cost = comparison["Current cost (₹)"].sum()
        optimised_cost = comparison["Optimised cost (₹)"].sum()
        cost_saving = baseline_cost - optimised_cost
        total_energy = pd.to_numeric(jobs["Energy_kWh"]).sum()

        st.session_state["urjaos_optimizer_result"] = {
            "industry": industry,
            "planning_date": str(planning_date),
            "data_basis": data_basis,
            "comparison": comparison,
            "baseline_cost": baseline_cost,
            "optimised_cost": optimised_cost,
            "cost_saving": cost_saving,
            "total_energy": total_energy,
        }

    result = st.session_state.get("urjaos_optimizer_result")
    if result:
        st.divider()
        st.header("3. Recommended production schedule")

        if result["data_basis"] == "Illustrative / simulated scenario":
            st.warning(
                "Illustrative schedule: replace the example jobs and tariff rates "
                "with actual factory inputs before operational use."
            )

        a, b, c = st.columns(3)
        a.metric("Current schedule cost", f"₹{result['baseline_cost']:,.2f}")
        b.metric("Recommended schedule cost", f"₹{result['optimised_cost']:,.2f}")
        c.metric("Estimated tariff saving", f"₹{result['cost_saving']:,.2f}")

        st.dataframe(result["comparison"], hide_index=True, use_container_width=True)

        st.subheader("4. Energy impact")
        st.metric("Total batch energy (both schedules)", f"{result['total_energy']:,.1f} kWh")
        st.caption(
            "This first version shifts the timing of the same production batches. "
            "It does not claim kWh or carbon reduction. It estimates electricity "
            "bill impact from the tariff schedule only."
        )

        if result["cost_saving"] > 0:
            st.success(
                f"The recommended schedule reduces estimated electricity cost by "
                f"₹{result['cost_saving']:,.2f} for the planned day."
            )
        elif result["cost_saving"] < 0:
            st.warning(
                "The recommended schedule costs more than the current schedule "
                "under the entered tariff values. Review the batch windows and rates."
            )
        else:
            st.info("The current and recommended schedules have the same estimated cost.")

        st.download_button(
            "Download production schedule (CSV)",
            data=result["comparison"].to_csv(index=False).encode("utf-8"),
            file_name="UrjaOS_Production_Optimisation_Schedule.csv",
            mime="text/csv",
            use_container_width=True,
        )
