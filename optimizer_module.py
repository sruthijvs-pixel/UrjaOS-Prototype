import streamlit as st
import pandas as pd
from datetime import date

INDUSTRIES = [
    "Forging & Foundry", "Automotive Components", "Textiles",
    "Ceramics", "Plastics", "Food Processing", "Other Manufacturing"
]


def _slot_cost(energy_kwh, duration_h, start_hour, rates):
    hourly_energy = energy_kwh / duration_h
    return sum(
        hourly_energy * rates[h]
        for h in range(start_hour, start_hour + duration_h)
    )


def _validate_jobs(jobs):
    required = [
        "Batch", "Machine", "Energy_kWh", "Duration_h",
        "Current_start_hour", "Earliest_start_hour",
        "Deadline_hour", "Priority"
    ]

    if jobs.empty:
        return "Add at least one production batch."

    if len(jobs) > 12:
        return "The MVP supports up to 12 batches in one daily plan."

    if any(c not in jobs.columns for c in required):
        return "The batch table is missing one or more required columns."

    if jobs["Batch"].astype(str).str.strip().eq("").any():
        return "Every batch needs a name."

    if jobs["Machine"].astype(str).str.strip().eq("").any():
        return "Every batch needs a machine name."

    if jobs["Batch"].astype(str).duplicated().any():
        return "Batch names must be unique."

    numeric = [
        "Energy_kWh", "Duration_h", "Current_start_hour",
        "Earliest_start_hour", "Deadline_hour", "Priority"
    ]

    for col in numeric:
        jobs[col] = pd.to_numeric(jobs[col], errors="coerce")
        if jobs[col].isna().any():
            return f"Enter valid numeric values in {col}."

    for _, r in jobs.iterrows():
        d = r["Duration_h"]
        cur = r["Current_start_hour"]
        early = r["Earliest_start_hour"]
        due = r["Deadline_hour"]
        priority = r["Priority"]

        if r["Energy_kWh"] <= 0:
            return f"{r['Batch']}: energy must be greater than zero."

        if d <= 0 or int(d) != d:
            return f"{r['Batch']}: duration must be a positive whole number of hours."

        if any(int(x) != x for x in [cur, early, due, priority]):
            return f"{r['Batch']}: hours and priority must be whole numbers."

        if not 1 <= priority <= 5:
            return f"{r['Batch']}: priority must be between 1 and 5."

        if not (0 <= early < due <= 24):
            return f"{r['Batch']}: use hours 0–24, with earliest start before deadline."

        if cur < early or cur + d > due:
            return f"{r['Batch']}: current schedule must fit its operating window."

        if d > due - early:
            return f"{r['Batch']}: there is not enough time before its deadline."

    return None


def _schedule_cost_and_table(jobs, rates):
    occupied = {}
    rows = []

    for _, r in jobs.iterrows():
        machine = str(r["Machine"]).strip()
        start = int(r["Current_start_hour"])
        duration = int(r["Duration_h"])
        hours = set(range(start, start + duration))
        used = occupied.setdefault(machine, set())

        if used.intersection(hours):
            return None, f"Current schedule has overlapping batches on {machine}."

        used.update(hours)

        rows.append({
            "Batch": r["Batch"],
            "Machine": machine,
            "Current start hour": start,
            "Current finish hour": start + duration,
            "Current cost (₹)": _slot_cost(
                float(r["Energy_kWh"]), duration, start, rates
            )
        })

    return pd.DataFrame(rows), None


def _peak_demand(jobs, start_col, background_load_kw=0.0):
    """Peak hourly load from fixed plant load plus scheduled batches."""
    load = [float(background_load_kw)] * 24

    for _, r in jobs.iterrows():
        power = float(r["Energy_kWh"]) / int(r["Duration_h"])
        start = int(r[start_col])

        for h in range(start, start + int(r["Duration_h"])):
            load[h] += power

    return max(load, default=0.0)


def _optimise_schedule(
    jobs,
    rates,
    demand_limit_kw,
    background_load_kw=0.0,
    node_limit=200000
):
    """
    Bounded backtracking search:
    - prevents overlap on the same machine
    - respects earliest starts and delivery deadlines
    - respects shared plant demand
    - minimises tariff cost
    - uses priority and schedule disruption as tie-breakers
    """

    prepared = []

    for _, r in jobs.iterrows():
        d = int(r["Duration_h"])
        energy = float(r["Energy_kWh"])
        power = energy / d

        if background_load_kw + power > demand_limit_kw:
            return None, (
                f"{r['Batch']} alone requires about {power:.1f} kW, "
                "in addition to the fixed plant load, and exceeds the "
                "available demand limit."
            ), False, 0

        starts = []

        for s in range(
            int(r["Earliest_start_hour"]),
            int(r["Deadline_hour"]) - d + 1
        ):
            starts.append((_slot_cost(energy, d, s, rates), s))

        prepared.append({
            "batch": str(r["Batch"]),
            "machine": str(r["Machine"]).strip(),
            "duration": d,
            "power": power,
            "priority": int(r["Priority"]),
            "deadline": int(r["Deadline_hour"]),
            "current": int(r["Current_start_hour"]),
            "options": sorted(starts, key=lambda x: (x[0], x[1]))
        })

    # Schedule more constrained jobs first.
    # Deadline and priority guide ordering when windows are comparable.
    prepared.sort(
        key=lambda x: (
            len(x["options"]),
            x["deadline"],
            -x["priority"],
            -x["power"]
        )
    )

    n = len(prepared)

    # Lower bound: each remaining batch's cheapest standalone cost.
    lower_bound = [0.0] * (n + 1)

    for i in range(n - 1, -1, -1):
        lower_bound[i] = (
            lower_bound[i + 1]
            + min(c for c, _ in prepared[i]["options"])
        )

    machine_busy = {}
    plant_load = [float(background_load_kw)] * 24
    chosen = {}

    best_plan = None
    best_key = None
    nodes = 0
    limit_reached = False

    def search(i, cost):
        nonlocal nodes, limit_reached, best_plan, best_key

        if nodes >= node_limit:
            limit_reached = True
            return

        nodes += 1

        # Prune branches that cannot beat the best known solution.
        if best_key is not None:
            if cost + lower_bound[i] > best_key[0] + 1e-9:
                return

        if i == n:
            # At equal cost, favour early starts for higher priorities.
            priority_earliness = sum(
                x["priority"] * (24 - chosen[x["batch"]])
                for x in prepared
            )

            # Then minimise changes from the existing schedule.
            disruption = sum(
                abs(chosen[x["batch"]] - x["current"])
                for x in prepared
            )

            key = (cost, -priority_earliness, disruption)

            if best_key is None or key < best_key:
                best_key = key
                best_plan = dict(chosen)

            return

        job = prepared[i]
        busy = machine_busy.setdefault(job["machine"], set())

        for slot_cost, start in job["options"]:
            hours = range(start, start + job["duration"])

            if busy.intersection(hours):
                continue

            if any(
                plant_load[h] + job["power"] > demand_limit_kw + 1e-9
                for h in hours
            ):
                continue

            busy.update(hours)

            for h in hours:
                plant_load[h] += job["power"]

            chosen[job["batch"]] = start

            search(i + 1, cost + slot_cost)

            del chosen[job["batch"]]

            for h in hours:
                plant_load[h] -= job["power"]

            busy.difference_update(hours)

            if limit_reached:
                return

    search(0, 0.0)

    if best_plan is None:
        if limit_reached:
            message = (
                "Search limit reached before finding a feasible schedule. "
                "Try fewer batches or wider operating windows."
            )
        else:
            message = (
                "No feasible schedule satisfies machine, deadline and "
                "plant-demand constraints. Widen the time windows or "
                "review the demand limit."
            )

        return None, message, False, nodes

    rows = []

    for _, r in jobs.iterrows():
        batch = str(r["Batch"])
        start = best_plan[batch]
        duration = int(r["Duration_h"])

        rows.append({
            "Batch": batch,
            "Machine": str(r["Machine"]).strip(),
            "Priority": int(r["Priority"]),
            "Recommended start hour": start,
            "Recommended finish hour": start + duration,
            "Optimised cost (₹)": _slot_cost(
                float(r["Energy_kWh"]), duration, start, rates
            )
        })

    return pd.DataFrame(rows), None, not limit_reached, nodes


def _clock(hour):
    return f"{int(hour):02d}:00"


def render_optimizer_module():
    st.title("Production-aware Energy Optimiser")

    st.markdown(
        "Schedule production batches around electricity tariffs while "
        "respecting machine availability, delivery deadlines, priorities "
        "and a shared plant-demand limit."
    )

    st.info(
        "One-day hourly decision-support model. It does not control machines. "
        "Each batch's energy is assumed to be consumed uniformly across its "
        "duration. The shared demand constraint uses each batch's average kW."
    )

    industry = st.selectbox("Manufacturing industry", INDUSTRIES)

    planning_date = st.date_input(
        "Planning date",
        value=date.today()
    )

    data_basis = st.selectbox(
        "Nature of planning data",
        [
            "Illustrative / simulated scenario",
            "User-entered factory records"
        ]
    )

    background_load = st.number_input(
        "Other fixed plant load during the planning window (kW)",
        min_value=0.0,
        value=0.0,
        step=5.0,
        help=(
            "Average load from equipment not entered as scheduled batches. "
            "Set to zero only when no other load needs to be included."
        )
    )

    demand_limit = st.number_input(
        "Maximum total plant demand (kW)",
        min_value=1.0,
        value=100.0,
        step=5.0,
        help=(
            "Operational cap for fixed load plus all scheduled batches. "
            "Confirm the applicable plant limit before operational use."
        )
    )

    st.subheader("1. Hourly electricity tariff")

    st.caption(
        "Starting tariffs are illustrative. Replace them with the "
        "applicable factory tariff."
    )

    rates_default = [
        6.0 if h < 6 else 8.0 if h < 17 else 10.0 if h < 22 else 8.0
        for h in range(24)
    ]

    tariff_df = pd.DataFrame({
        "Hour": range(24),
        "Tariff_₹_per_kWh": rates_default
    })

    tariff_editor = st.data_editor(
        tariff_df,
        hide_index=True,
        use_container_width=True,
        num_rows="fixed",
        disabled=["Hour"],
        column_config={
            "Tariff_₹_per_kWh": st.column_config.NumberColumn(
                "Tariff (₹/kWh)",
                min_value=0.0,
                step=0.25,
                format="%.2f"
            )
        },
        key="urjaos_hourly_tariff_editor_v2"
    )

    st.subheader("2. Production batches")

    st.caption(
        "Hours use a 24-hour clock: 0 = midnight, 8 = 8 AM, "
        "17 = 5 PM, 24 = end of day. Priority 5 is highest "
        "and 1 is lowest. Each batch runs continuously."
    )

    defaults = pd.DataFrame([
        {
            "Batch": "Batch A",
            "Machine": "Furnace 1",
            "Energy_kWh": 240.0,
            "Duration_h": 4,
            "Current_start_hour": 16,
            "Earliest_start_hour": 0,
            "Deadline_hour": 24,
            "Priority": 3
        },
        {
            "Batch": "Batch B",
            "Machine": "Press 1",
            "Energy_kWh": 100.0,
            "Duration_h": 2,
            "Current_start_hour": 17,
            "Earliest_start_hour": 6,
            "Deadline_hour": 24,
            "Priority": 2
        },
        {
            "Batch": "Batch C",
            "Machine": "Furnace 1",
            "Energy_kWh": 180.0,
            "Duration_h": 3,
            "Current_start_hour": 20,
            "Earliest_start_hour": 0,
            "Deadline_hour": 24,
            "Priority": 1
        }
    ])

    jobs_editor = st.data_editor(
        defaults,
        hide_index=True,
        use_container_width=True,
        num_rows="dynamic",
        column_config={
            "Energy_kWh": st.column_config.NumberColumn(
                min_value=0.0, step=10.0
            ),
            "Duration_h": st.column_config.NumberColumn(
                min_value=1, max_value=24, step=1
            ),
            "Current_start_hour": st.column_config.NumberColumn(
                min_value=0, max_value=23, step=1
            ),
            "Earliest_start_hour": st.column_config.NumberColumn(
                min_value=0, max_value=23, step=1
            ),
            "Deadline_hour": st.column_config.NumberColumn(
                min_value=1, max_value=24, step=1
            ),
            "Priority": st.column_config.NumberColumn(
                min_value=1, max_value=5, step=1
            )
        },
        key="urjaos_batch_editor_v2"
    )

    if st.button(
        "Generate Optimised Production Schedule",
        type="primary"
    ):
        jobs = jobs_editor.copy()

        error = _validate_jobs(jobs)

        if error:
            st.error(error)
            return

        tariff_values = pd.to_numeric(
            tariff_editor["Tariff_₹_per_kWh"],
            errors="coerce"
        )

        if tariff_values.isna().any() or (tariff_values < 0).any():
            st.error(
                "All 24 hourly tariff values must be valid and non-negative."
            )
            return

        if background_load >= demand_limit:
            st.error(
                "Other fixed plant load must be below the maximum "
                "total plant-demand limit."
            )
            return

        rates = {
            int(r["Hour"]): float(r["Tariff_₹_per_kWh"])
            for _, r in tariff_editor.iterrows()
        }

        baseline, error = _schedule_cost_and_table(jobs, rates)

        if error:
            st.error(error)
            return

        baseline_peak = _peak_demand(
            jobs,
            "Current_start_hour",
            background_load
        )

        optimised, error, proven_optimal, nodes = _optimise_schedule(
            jobs,
            rates,
            demand_limit,
            background_load
        )

        if error:
            st.error(error)
            return

        comparison = baseline.merge(
            optimised,
            on=["Batch", "Machine"]
        )

        comparison["Cost saving (₹)"] = (
            comparison["Current cost (₹)"]
            - comparison["Optimised cost (₹)"]
        )

        comparison["Schedule change (hours)"] = (
            comparison["Recommended start hour"]
            - comparison["Current start hour"]
        )

        opt_for_peak = jobs[
            ["Batch", "Energy_kWh", "Duration_h"]
        ].merge(
            optimised[["Batch", "Recommended start hour"]],
            on="Batch"
        )

        opt_peak = _peak_demand(
            opt_for_peak,
            "Recommended start hour",
            background_load
        )

        current_cost = comparison["Current cost (₹)"].sum()
        opt_cost = comparison["Optimised cost (₹)"].sum()
        total_energy = pd.to_numeric(jobs["Energy_kWh"]).sum()

        display = comparison.copy()

        for col in [
            "Current start hour",
            "Current finish hour",
            "Recommended start hour",
            "Recommended finish hour"
        ]:
            display[col.replace(" hour", "")] = (
                display[col].map(_clock)
            )

        display.drop(
            columns=[
                "Current start hour",
                "Current finish hour",
                "Recommended start hour",
                "Recommended finish hour"
            ],
            inplace=True
        )

        st.session_state["urjaos_optimizer_result_v2"] = {
            "industry": industry,
            "planning_date": str(planning_date),
            "data_basis": data_basis,
            "comparison": display,
            "current_cost": current_cost,
            "opt_cost": opt_cost,
            "saving": current_cost - opt_cost,
            "total_energy": total_energy,
            "background_load": background_load,
            "demand_limit": demand_limit,
            "baseline_peak": baseline_peak,
            "opt_peak": opt_peak,
            "proven_optimal": proven_optimal,
            "nodes": nodes
        }

    result = st.session_state.get("urjaos_optimizer_result_v2")

    if result:
        st.divider()
        st.header("3. Recommended production schedule")

        if result["data_basis"] == "Illustrative / simulated scenario":
            st.warning(
                "Illustrative schedule. Replace sample jobs and tariffs "
                "with factory records before operational use."
            )

        a, b, c = st.columns(3)

        a.metric(
            "Current schedule cost",
            f"₹{result['current_cost']:,.2f}"
        )

        b.metric(
            "Recommended schedule cost",
            f"₹{result['opt_cost']:,.2f}"
        )

        c.metric(
            "Estimated tariff saving",
            f"₹{result['saving']:,.2f}"
        )

        st.dataframe(
            result["comparison"],
            hide_index=True,
            use_container_width=True
        )

        st.subheader("4. Shared plant demand")

        a, b, c = st.columns(3)

        a.metric(
            "Current peak demand",
            f"{result['baseline_peak']:,.1f} kW"
        )

        b.metric(
            "Recommended peak demand",
            f"{result['opt_peak']:,.1f} kW"
        )

        c.metric(
            "Maximum total demand",
            f"{result['demand_limit']:,.1f} kW"
        )

        st.caption(
            f"Demand calculation includes "
            f"{result['background_load']:,.1f} kW of other fixed plant load "
            "plus the average load of the batches entered above."
        )

        if result["baseline_peak"] > result["demand_limit"]:
            st.warning(
                "The current schedule exceeds the entered demand limit. "
                "The recommended schedule is constrained to remain within it."
            )

        st.success(
            "The recommended schedule satisfies the entered "
            "shared plant-demand limit."
        )

        if result["proven_optimal"]:
            st.success(
                f"Search completed: lowest-cost feasible plan found "
                f"in this hourly model ({result['nodes']:,} search nodes)."
            )
        else:
            st.warning(
                f"A feasible plan was found, but the search limit was reached "
                f"({result['nodes']:,} nodes); global optimality was not proven."
            )

        st.subheader("5. Energy impact")

        st.metric(
            "Total batch energy in both schedules",
            f"{result['total_energy']:,.1f} kWh"
        )

        st.caption(
            "This version shifts the timing of the same production. "
            "It does not claim kWh or carbon reduction. Shared demand is "
            "estimated from each batch's average kW."
        )

        if result["saving"] > 0:
            st.success(
                f"Estimated tariff saving for the planned day: "
                f"₹{result['saving']:,.2f}."
            )
        elif result["saving"] < 0:
            st.warning(
                "The recommended schedule costs more under the entered "
                "tariffs. Review the inputs."
            )
        else:
            st.info(
                "Current and recommended schedule costs are equal."
            )

        st.download_button(
            "Download production schedule (CSV)",
            data=result["comparison"].to_csv(index=False).encode("utf-8"),
            file_name="UrjaOS_Production_Optimisation_Schedule.csv",
            mime="text/csv",
            use_container_width=True
        )
