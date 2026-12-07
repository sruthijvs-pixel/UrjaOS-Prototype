import streamlit as st
import pandas as pd
from datetime import datetime


def render_action_centre():

    st.title("Supervisor Action Centre")

    st.markdown(
        "Review production recommendations and record "
        "supervisor decisions."
    )

    # Retrieve the latest optimiser result
    result = st.session_state.get(
        "urjaos_optimizer_result_v2"
    )

    if not result:
        st.warning(
            "No production recommendation is available yet. "
            "Generate a schedule in Production Optimiser first."
        )
        return

    st.info(
        "Recommendations require supervisor approval. "
        "UrjaOS does not automatically control factory machines."
    )

    # --------------------------------------------------
    # 1. RECOMMENDATION SUMMARY
    # --------------------------------------------------

    st.header("1. Latest Production Recommendation")

    st.write(
        f"Industry: **{result['industry']}**"
    )

    st.write(
        f"Planning date: **{result['planning_date']}**"
    )

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Current cost",
        f"₹{result['current_cost']:,.2f}"
    )

    c2.metric(
        "Recommended cost",
        f"₹{result['opt_cost']:,.2f}"
    )

    c3.metric(
        "Estimated saving",
        f"₹{result['saving']:,.2f}"
    )

    # --------------------------------------------------
    # 2. SCHEDULE REVIEW
    # --------------------------------------------------

    st.divider()

    st.header("2. Review Recommended Schedule")

    st.dataframe(
        result["comparison"],
        use_container_width=True,
        hide_index=True
    )

    st.write(
        f"Recommended peak demand: "
        f"**{result['opt_peak']:.1f} kW**"
    )

    st.write(
        f"Maximum permitted plant demand: "
        f"**{result['demand_limit']:.1f} kW**"
    )

    st.write(
        f"Total batch energy: "
        f"**{result['total_energy']:.1f} kWh**"
    )

    if result["opt_peak"] > result["demand_limit"]:
        st.error(
            "The recommended schedule exceeds the demand limit. "
            "Do not approve this schedule."
        )
        return

    # --------------------------------------------------
    # 3. SUPERVISOR DECISION
    # --------------------------------------------------

    st.divider()

    st.header("3. Supervisor Decision")

    with st.form("urjaos_supervisor_decision"):

        supervisor = st.text_input(
            "Supervisor name",
            placeholder="Enter supervisor name"
        )

        decision = st.selectbox(
            "Decision",
            [
                "Accept schedule",
                "Reject schedule",
                "Request schedule revision"
            ]
        )

        comments = st.text_area(
            "Comments / Reason for decision",
            placeholder=(
                "Enter reason, operational concern "
                "or modification required."
            )
        )

        confirmation = st.checkbox(
            "I have reviewed the recommended schedule, "
            "machine availability, production deadlines "
            "and plant-demand constraint."
        )

        submitted = st.form_submit_button(
            "Record Supervisor Decision",
            type="primary",
            use_container_width=True
        )

    # --------------------------------------------------
    # 4. RECORD THE DECISION
    # --------------------------------------------------

    if submitted:

        if not supervisor.strip():

            st.error(
                "Please enter the supervisor name."
            )

        elif not confirmation:

            st.error(
                "Please confirm that the schedule has been reviewed."
            )

        else:

            record = {
                "Decision timestamp": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
                "Supervisor": supervisor.strip(),
                "Decision": decision,
                "Comments": comments.strip(),
                "Industry": result["industry"],
                "Planning date": result["planning_date"],
                "Current schedule cost": result["current_cost"],
                "Recommended schedule cost": result["opt_cost"],
                "Estimated tariff saving": result["saving"],
                "Recommended peak demand kW": result["opt_peak"],
                "Maximum plant demand kW": result["demand_limit"]
            }

            if "urjaos_action_log" not in st.session_state:
                st.session_state["urjaos_action_log"] = []

            st.session_state["urjaos_action_log"].append(
                record
            )

            st.success(
                f"Decision recorded successfully: {decision}"
            )

            if decision == "Accept schedule":

                st.info(
                    "Schedule approval recorded. "
                    "The production team can now review the approved plan."
                )

            elif decision == "Reject schedule":

                st.warning(
                    "Schedule rejected. Review the supervisor's comments "
                    "before generating another recommendation."
                )

            else:

                st.info(
                    "Revision requested. Update the production inputs "
                    "and generate another schedule."
                )

    # --------------------------------------------------
    # 5. DECISION HISTORY
    # --------------------------------------------------

    st.divider()

    st.header("4. Supervisor Decision History")

    action_log = st.session_state.get(
        "urjaos_action_log",
        []
    )

    if action_log:

        action_df = pd.DataFrame(action_log)

        st.dataframe(
            action_df,
            use_container_width=True,
            hide_index=True
        )

        st.download_button(
            "Download Supervisor Decision Log (CSV)",
            data=action_df.to_csv(
                index=False
            ).encode("utf-8"),
            file_name="UrjaOS_Supervisor_Decision_Log.csv",
            mime="text/csv",
            use_container_width=True
        )

    else:

        st.info(
            "No supervisor decisions have been recorded yet."
        )

    st.caption(
        "Prototype limitation: decision records are held in the "
        "current Streamlit session. Download the CSV to retain a copy. "
        "Permanent multi-user audit history requires database storage "
        "and user authentication."
    )
