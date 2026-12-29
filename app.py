import json
import uuid
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import carbon_passport
import factory_kpis
import factory_model as fm
import optimizer_module as opt
import reports
import savings_module
import store
import ui
from ui import GREY, NAVY, ORANGE, RUST, TEAL, cards, esc, fig, head, hero, lakh, plot, show

st.set_page_config(page_title="UrjaOS | Factory energy intelligence", page_icon="⚡", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)

HIPE = Path(__file__).parent / "data" / "processed" / "HIPE_3Month_Machine_Energy_Reference_v1.csv"

# ---------------------------------------------------------------- shared state
# The workspace id lives in the session and in the link, so decisions survive
# both page changes and a browser refresh.
if "ws" not in st.session_state:
    st.session_state["ws"] = st.query_params.get("ws") or uuid.uuid4().hex[:10]
WS = st.session_state["ws"]
cfg = st.session_state.setdefault("cfg", dict(fm.DEFAULTS))


@st.cache_data(show_spinner="Building the demo factory...", max_entries=16)
def load_factory(accepted):
    return fm.simulate(accepted)


@st.cache_data(max_entries=16, show_spinner=False)
def analyse(accepted, cfg_items):
    c = dict(cfg_items)
    df = fm.price(load_factory(accepted), c)
    return {"df": df, "base": fm.summary(df, "Baseline"), "after": fm.summary(df, "After"),
            "ver": fm.verify(df), "alerts": fm.alerts(df, c), "est": fm.estimates(df, c),
            "tonnes_year": fm.annual_tonnes(df)}


decisions = store.latest(WS)
accepted = tuple(k for k in fm.ACTIONS if decisions.get(k) == "Accepted")
R = analyse(accepted, tuple(sorted(cfg.items())))
DF, BASE, AFTER, V, AL, EST = (R[k] for k in ("df", "base", "after", "ver", "alerts", "est"))
DONE = bool(accepted)
NOW = AFTER if DONE else BASE


def carbon(s):
    s2 = s["kwh"] * cfg["grid_factor"] / 1000
    s1 = cfg["diesel_l_month"] * 12 / 365 * s["days"] * cfg["diesel_factor"] / 1000
    return s1, s2


def accept(keys, who, note=""):
    for k in keys:
        store.record(WS, k, "Accepted", who, note)


# ---------------------------------------------------------------- pages
def control_tower():
    head("Plant Control Tower", "Energy, cost, output and carbon for the whole factory on one screen.")
    if not DONE:
        hero("Simulated forging factory, September and October 2026",
             f"This plant spends {lakh(V['bill_year'])} a year on power. {lakh(sum(e['inr'] for e in EST.values()))} of it looks avoidable.",
             f"UrjaOS found {len(AL)} problems. Accept the fixes in the Action Centre, or run the full loop now to see the verified result.")
        if st.button("Run the full loop", type="primary", icon=":material/play_arrow:"):
            accept(fm.ACTIONS, "Demo supervisor", "Accepted through the guided demo")
            st.rerun()
    else:
        hero(f"{len(accepted)} of {len(fm.ACTIONS)} actions accepted, checked over 30 days (simulated)",
             f"Verified saving: {lakh(V['inr_year'])} a year, {V['pct']:.0%} less energy for the same output.",
             "The saving is measured against what this plant would have used for the same tonnes, not against last month's bill.")
    parts, base_parts = fm.cost_per_part(NOW), fm.cost_per_part(BASE)
    s1, s2 = carbon(NOW)
    d = lambda new, old: f"{(new / old - 1):+.0%} vs baseline" if DONE else "Baseline"
    tone = "good" if DONE else ""
    per_t, per_t0 = (s1 + s2) * 1000 / NOW["good"], sum(carbon(BASE)) * 1000 / BASE["good"]
    cards([
        ("Energy per tonne", f"{NOW['sec']:.0f} kWh", d(NOW["sec"], BASE["sec"]), tone),
        ("Average power price", f"₹{NOW['rate']:.2f}/kWh", d(NOW["rate"], BASE["rate"]), ""),
        ("Output per month", f"{NOW['tonnes'] / NOW['days'] * 30:.0f} tonnes", f"{NOW['good'] / NOW['tonnes']:.1%} good parts", ""),
        ("Carbon per good tonne", f"{per_t:.0f} kg CO₂e", d(per_t, per_t0), tone)])

    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.subheader("Energy per tonne, day by day")
        x = V["daily"][V["daily"].working]
        f = fig()
        for p, col, n in (("Baseline", RUST, "Before"), ("After", TEAL, "After the fixes" if DONE else "No action taken yet")):
            q = x[x.period == p]
            f.add_scatter(x=q.date, y=q.sec, mode="lines", line=dict(color=col, width=2.5), name=n,
                          hovertemplate="%{x|%d %b}: %{y:.0f} kWh/t<extra></extra>")
        f.add_hline(y=fm.PLANT_TARGET, line=dict(color=NAVY, dash="dot", width=1.5),
                    annotation_text=f"Target {fm.PLANT_TARGET}", annotation_position="bottom left")
        f.update_yaxes(title="kWh per tonne")
        plot(f, "sec")
    with c2:
        st.subheader("Energy cost in every part")
        f = fig(barmode="group")
        names = list(parts)
        f.add_bar(x=names, y=[base_parts[n]["inr"] for n in names], name="Before", marker_color=RUST,
                  text=[f"₹{base_parts[n]['inr']:.1f}" for n in names])
        if DONE:
            f.add_bar(x=names, y=[parts[n]["inr"] for n in names], name="After", marker_color=TEAL,
                      text=[f"₹{parts[n]['inr']:.1f}" for n in names])
        f.update_traces(textposition="outside", cliponaxis=False, hovertemplate="%{x}: ₹%{y:.2f}<extra></extra>")
        f.update_yaxes(title="₹ of energy per good part", rangemode="tozero")
        plot(f, "part")

    st.subheader("Machines")
    period = "After" if DONE else "Baseline"
    sec = fm.machine_sec(DF, period)
    x = DF[DF.period == period]
    on = x[x.state != "Off"].groupby("machine").state.agg(lambda s: (s == "Idle").mean())
    out = ""
    for m in fm.MACHINES:
        over = sec[m] / fm.TARGET_SEC[m] - 1
        cls, word = ("r", "Act") if over > .10 else ("a", "Watch") if over > .05 else ("g", "On target")
        idle = "runs all night" if m == "Air compressor" else f"idle {on[m]:.0%} of on-time"
        out += (f'<div class="u-card"><div class="u-m"><b>{esc(m)}</b><span class="u-tag {cls}">{word}</span></div>'
                f'<div class="v">{sec[m]:.0f} <small style="font-size:.9rem">kWh/t</small></div>'
                f'<div class="d">Target {fm.TARGET_SEC[m]}, {idle}</div></div>')
    show(f'<div class="u-grid u-three">{out}</div>')

    st.subheader("When power is used, and when it costs most")
    load = DF[(DF.period == period) & DF.working].groupby(["machine", "hour"]).kwh.sum() / x[x.working].date.nunique()
    f = fig(360)
    for m, col in zip(fm.MACHINES, [RUST, "#F2A679", "#8E6C88", "#5B7DB1", TEAL, "#B9B1A5"]):
        f.add_bar(x=list(range(24)), y=load[m].to_numpy(), name=m, marker_color=col,
                  hovertemplate=m + ", %{x}:00: %{y:.0f} kW<extra></extra>")
    for a, b in ((5.5, 9.5), (17.5, 21.5)):
        f.add_vrect(x0=a, x1=b, fillcolor=ORANGE, opacity=.10, line_width=0, layer="below",
                    annotation_text="Peak price", annotation_position="top left")
    f.update_layout(barmode="stack", bargap=.15, legend=dict(y=-.18, yanchor="top"))
    f.update_xaxes(title=None, dtick=3, ticksuffix=":00")
    f.update_yaxes(title="Average kW on working days")
    plot(f, "load")


def machine_page():
    head("Machine Intelligence", "Simple, visible rules flag waste. Each alert shows its evidence and its yearly cost.", 1)
    st.subheader("Alerts, biggest cost first")
    st.caption("Raised on the 60-day baseline. Status comes from the Action Centre.")
    for _, a in AL.iterrows():
        with st.container(border=True):
            c1, c2, c3 = st.columns([5, 2, 2], vertical_alignment="center")
            tag = {"High": "r", "Medium": "a"}[a.severity]
            with c1:
                show(f'<span class="u-tag {tag}">{a.severity}</span> <b>{esc(a.machine)}: {esc(a.alert)}</b>'
                     f'<div style="color:{GREY}">{esc(a.evidence)}. Rule: {esc(a.rule[0].lower() + a.rule[1:] if not a.rule.startswith('SEC') else 'energy per tonne' + a.rule[3:])}.</div>')
            c2.metric("Yearly cost", lakh(a.inr_year))
            c3.write(f"**{decisions.get(a.action, 'Waiting for decision')}**")
    st.subheader("Look inside a machine")
    c1, c2 = st.columns(2)
    m = c1.selectbox("Machine", fm.MACHINES)
    p = c2.radio("Period", ["Before (Sep–Oct)", "After (Nov)"], horizontal=True, index=0)
    x = DF[(DF.machine == m) & (DF.period == ("Baseline" if p.startswith("Before") else "After"))]
    days = sorted(x.date.unique())[:28]
    y = x[x.date.isin(days)].copy()
    y["z"] = y.state.map({"Off": 0, "Idle": 1, "Running": 2})
    y["slot"] = y.ts.dt.hour + y.ts.dt.minute / 60
    g = y.pivot(index="date", columns="slot", values="z")
    f = fig(440)
    colors = ["#EFE9E0", ORANGE, TEAL]
    f.add_heatmap(z=g.to_numpy(), x=g.columns, y=[pd.Timestamp(i).strftime("%a %d %b") for i in g.index], zmin=0, zmax=2,
                  colorscale=[[0, colors[0]], [.33, colors[0]], [.33, colors[1]], [.66, colors[1]], [.66, colors[2]], [1, colors[2]]],
                  colorbar=dict(tickvals=[.33, 1, 1.67], ticktext=["Off", "Idle", "Running"], thickness=12, len=.5),
                  hovertemplate="%{y}, %{x:.2f} h<extra></extra>")
    f.update_yaxes(autorange="reversed", showgrid=False)
    f.update_xaxes(dtick=3, ticksuffix=":00")
    st.markdown(f"**{m}: first four weeks, hour by hour**")
    plot(f, "heat")
    t = x.tonnes.sum() or DF[DF.period == x.period.iloc[0]].tonnes.sum()
    e = x.groupby("state").kwh.sum()
    cards([("Energy per tonne", f"{x.kwh.sum() / t:.0f} kWh", f"Target {fm.TARGET_SEC[m]}", ""),
           ("Energy used while idle", f"{e.get('Idle', 0) / x.kwh.sum():.0%}", f"{e.get('Idle', 0):,.0f} kWh in this period", ""),
           ("Cost in this period", lakh(x.cost.sum()), f"{x.date.nunique()} days", "")])
    if m == fm.FURNACE:
        st.info(f"For comparison: India's Bureau of Energy Efficiency reports an average of {fm.BEE_PUNE_IBH} kWh/t for induction "
                f"billet heaters in the Pune cluster, and {fm.BEE_BEST_IBH} kWh/t as best practice (forging sector report, 2021).")


def optimiser_page():
    head("Smart Optimiser", "Finds the cheapest start time for each batch without breaking delivery times, machine limits or the power limit.", 2)
    rates = list(fm.tariff_by_hour(cfg))
    default = pd.DataFrame([
        ["Component A, lot 1", "Furnace 1", 640.0, 4, 6, 0, 18, 5], ["Component B, lot 1", "Furnace 1", 640.0, 4, 18, 6, 24, 3],
        ["Heat-treat lot", "Heat-treatment furnace", 290.0, 5, 17, 6, 24, 3], ["CNC finishing", "CNC cell", 150.0, 5, 6, 6, 22, 2],
        ["Shot blast lot", "Shot blast", 90.0, 3, 19, 6, 24, 1]],
        columns=["Batch", "Machine", "Energy_kWh", "Duration_h", "Current_start_hour", "Earliest_start_hour", "Deadline_hour", "Priority"])
    with st.expander("Change the batches"):
        jobs = st.data_editor(default, num_rows="dynamic", hide_index=True, width="stretch", key="jobs", column_config={
            "Energy_kWh": "Energy (kWh)", "Duration_h": "Hours", "Current_start_hour": "Starts now at",
            "Earliest_start_hour": "Earliest start", "Deadline_hour": "Must finish by"})
    c1, c2 = st.columns(2)
    limit = c1.slider("Factory power limit (kW)", 150, 400, 260, 10)
    fixed = c2.slider("Other load that is always on (kW)", 0, 60, 15, 5)
    jobs = jobs.dropna(how="all").reset_index(drop=True)
    if jobs.isna().any().any():
        st.error("Fill in every cell of the new batch, or delete the row.")
        return
    err = opt._validate_jobs(jobs)
    if err:
        st.error(err)
        return
    now, err = opt._schedule_cost_and_table(jobs, rates)
    if err:
        st.error(err)
        return
    best, err, optimal, _ = opt._optimise_schedule(jobs, rates, float(limit), float(fixed), node_limit=60000)
    if err:
        st.error(err)
        return
    old, new = now["Current cost (₹)"].sum(), best["Optimised cost (₹)"].sum()
    j2 = jobs.copy()
    j2["Best"] = j2.Batch.astype(str).map(best.set_index("Batch")["Recommended start hour"])
    p0, p1 = opt._peak_demand(jobs, "Current_start_hour", fixed), opt._peak_demand(j2, "Best", fixed)
    cards([("Plan today", f"₹{old:,.0f}", "Power cost of these batches", ""),
           ("Best plan", f"₹{new:,.0f}", f"Saves ₹{old - new:,.0f} a day ({(1 - new / old):.0%})", "good"),
           ("Highest power draw", f"{p1:.0f} kW", f"Was {p0:.0f} kW, limit {limit} kW", "")])
    f = fig(120 + 74 * len(jobs))
    for a, b in ((6, 10), (18, 22)):
        f.add_vrect(x0=a, x1=b, fillcolor=ORANGE, opacity=.12, line_width=0, layer="below",
                    annotation_text="Peak price", annotation_position="top left")
    for col, name, colr in (("Current_start_hour", "Today", "#B9B1A5"), ("Best", "Best plan", TEAL)):
        f.add_bar(y=j2.Batch, x=j2.Duration_h, base=j2[col], orientation="h", name=name, marker_color=colr,
                  hovertemplate="%{y}: starts %{base}:00, runs %{x} h<extra>" + name + "</extra>")
    f.update_layout(barmode="group", bargap=.3, legend=dict(y=-.12, yanchor="top"))
    f.update_xaxes(range=[0, 24], dtick=3, ticksuffix=":00")
    f.update_yaxes(autorange="reversed")
    plot(f, "gantt")
    st.caption("Every allowed combination was checked, so this is the cheapest plan." if optimal else
               "Best plan found within the search limit. A cheaper one may exist.")
    if decisions.get("A4") == "Accepted":
        st.success("The off-peak plan is already accepted in the Action Centre.")
    elif st.button("Send the off-peak plan for approval", type="primary"):
        store.record(WS, "A4", "Sent for approval", "Smart Optimiser", f"Plan saves ₹{old - new:,.0f} a day")
        st.switch_page(P["action"])


def action_page():
    head("Action Centre", "UrjaOS suggests. The supervisor decides. Every decision is recorded.", 3)
    who = st.text_input("Supervisor name", value=st.session_state.get("who", "Demo supervisor"))
    st.session_state["who"] = who
    for k in AL.action:
        a, status = fm.ACTIONS[k], decisions.get(k, "Waiting for decision")
        with st.container(border=True):
            c1, c2 = st.columns([5, 3], gap="large")
            with c1:
                cls = {"Accepted": "g", "Rejected": "r"}.get(status, "a")
                show(f'<span class="u-tag {cls}">{esc(status)}</span> <b style="font-size:1.08rem">{esc(a["title"])}</b>'
                     f'<div style="margin-top:6px"><b>Why:</b> {esc(a["why"])}<br><b>Do this:</b> {esc(a["do"])}<br>'
                     f'<span style="color:{GREY}">Owner: {esc(a["owner"])}. Found by {esc(a["module"])}.</span></div>')
            with c2:
                extra = f"{EST[k]['kwh']:,.0f} kWh less" if EST[k]["kwh"] else "Same energy, cheaper hours"
                st.metric("Expected saving per year", lakh(EST[k]["inr"]))
                st.caption(f"{extra}, estimated from baseline data")
            note = st.text_input("Note (optional)", key=f"n{k}", placeholder="Reason or instruction for the team")
            b1, b2, _ = st.columns([1, 1, 4])
            if b1.button("Accept", key=f"a{k}", type="primary", disabled=status == "Accepted" or not who.strip(), width="stretch"):
                store.record(WS, k, "Accepted", who.strip(), note)
                st.rerun()
            if b2.button("Reject", key=f"r{k}", disabled=status == "Rejected" or not who.strip(), width="stretch"):
                store.record(WS, k, "Rejected", who.strip(), note)
                st.rerun()
    if DONE:
        st.success(f"{len(accepted)} accepted. The demo moves ahead 30 days and measures the result.")
        st.page_link(P["savings"], label="See the verified savings", icon=":material/arrow_forward:")
    h = store.history(WS)
    st.subheader("Decision history")
    if h.empty:
        st.caption("No decisions yet.")
        return
    h["action"] = h.action.map(lambda k: fm.ACTIONS[k]["title"])
    h.columns = ["Time (IST)", "Action", "Decision", "By", "Note"]
    st.dataframe(h, hide_index=True, width="stretch")
    st.download_button("Download history (CSV)", h.to_csv(index=False).encode("utf-8-sig"), "UrjaOS_decision_history.csv", "text/csv")


def savings_page():
    head("Savings & Performance", "Did the fixes work? We compare real use with what the plant would have used for the same output.", 4)
    if not DONE:
        st.info("Nothing to verify yet. Accept at least one action first.")
        st.page_link(P["action"], label="Open the Action Centre", icon=":material/arrow_forward:")
        st.stop()
    est = sum(EST[k]["inr"] for k in accepted)
    real = V["kwh"] > V["margin"]
    c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
    invest = c2.number_input("First-year cost (₹)", 50000.0, 5000000.0, float(cfg["invest"]), 10000.0,
                             help="Metering kit, installation and 12 months of subscription.")
    cfg["invest"] = invest
    pay = invest / V["inr_year"] * 12 if V["inr_year"] > 0 else None
    with c1:
        st.markdown("**Energy saving is larger than the measurement uncertainty.**" if real else
                    "**The energy saving is too small to tell apart from normal day-to-day variation.**")
    cards([("Verified saving per year", lakh(V["inr_year"]), f"Estimate before acting: {lakh(est)}", "good"),
           ("Energy saved for the same output", f"{V['pct']:.1%}", f"{V['kwh']:,.0f} ± {V['margin']:,.0f} kWh in 30 days", ""),
           ("Carbon avoided per year", f"{V['kwh_year'] * cfg['grid_factor'] / 1000:.0f} t CO₂", "At the current grid factor", ""),
           ("Payback", f"{pay:.1f} months" if pay else "None", f"On {lakh(invest)} first-year cost", "")])
    st.subheader("Expected use against actual use")
    d = V["daily"]
    f = fig(360)
    f.add_scatter(x=d.date, y=d.expected, name="Expected for this output", line=dict(color=GREY, dash="dot", width=2),
                  hovertemplate="%{x|%d %b}: %{y:,.0f} kWh<extra>Expected</extra>")
    f.add_scatter(x=d.date, y=d.kwh, name="Actual", line=dict(color=TEAL, width=2.5), hovertemplate="%{x|%d %b}: %{y:,.0f} kWh<extra>Actual</extra>")
    f.add_vline(x=fm.AFTER_START.timestamp() * 1000, line=dict(color=RUST, width=1.5), annotation_text="Fixes start", annotation_position="top right")
    f.update_yaxes(title="kWh per day", rangemode="tozero")
    plot(f, "ver")
    st.caption(f"Baseline model: daily energy from tonnes made and working days. On working days it explains {V['r2_work']:.0%} of the variation; "
               f"typical error is {V['cv']:.1%} of daily use. The dips are Sundays.")
    st.subheader("Where the energy saving came from")
    a, b = fm.machine_sec(DF, "Baseline"), fm.machine_sec(DF, "After")
    diff = (b - a)[lambda s: s.abs() >= 0.5].sort_values()
    f = fig(360)
    f.add_waterfall(x=["Before", *diff.index, "After"], measure=["absolute"] + ["relative"] * len(diff) + ["total"],
                    y=[a.sum(), *diff, 0], text=[f"{a.sum():.0f}", *[f"{v:+.0f}" for v in diff], f"{b.sum():.0f}"],
                    textposition="outside", cliponaxis=False, connector=dict(line=dict(color=ui.LINE)),
                    decreasing=dict(marker_color=TEAL), increasing=dict(marker_color=RUST), totals=dict(marker_color=NAVY),
                    hovertemplate="%{x}: %{text} kWh/t<extra></extra>")
    lo = np.floor(min(a.sum(), b.sum()) / 50 - 1) * 50
    f.update_yaxes(range=[lo, a.sum() * 1.03], title="kWh per tonne (axis is cut)")
    f.update_layout(showlegend=False)
    plot(f, "bridge")
    rows = [("Accepted actions", ", ".join(fm.ACTIONS[k]["title"] for k in accepted)),
            ("Energy per tonne, before", f"{BASE['sec']:.0f} kWh"), ("Energy per tonne, after", f"{AFTER['sec']:.0f} kWh"),
            ("Verified saving per year", f"Rs {V['inr_year']:,.0f}"), ("Energy saved per year", f"{V['kwh_year']:,.0f} kWh"),
            ("Uncertainty on 30-day energy saving", f"+/- {V['margin']:,.0f} kWh"),
            ("First-year cost", f"Rs {invest:,.0f}"), ("Simple payback", f"{pay:.1f} months" if pay else "None")]
    st.download_button("Download the loan-ready savings report (PDF)", reports.make_pdf(
        "UrjaOS savings report", f"Simulated forging factory. Prepared {date.today():%d %b %Y}", [("Result", rows)],
        ["Baseline: 60 days. Check period: 30 days, scaled to a year.",
         "Expected use is a regression of daily kWh on tonnes and working days.",
         "Rupee saving = expected kWh at the baseline average price, less actual cost."]),
        "UrjaOS_savings_report.pdf", "application/pdf", type="primary")


def passport_page():
    head("Carbon Passport", "One page an OEM buyer can read: the carbon in each part and how it is falling.", 5)
    s1, s2 = carbon(NOW)
    b1, b2 = carbon(BASE)
    per = lambda a, s: a * 1000 / (s["good"] * 1000)  # kg CO2e per kg of good product
    i0, i1 = per(b1 + b2, BASE), per(s1 + s2, NOW)
    period = "1 to 30 Nov 2026" if DONE else "1 Sep to 30 Oct 2026"
    parts = pd.DataFrame([{"Part": n, "Weight (kg)": p["kg"], "Before (kg CO₂e)": round(i0 * p["kg"], 2),
                           "Now (kg CO₂e)": round(i1 * p["kg"], 2)} for n, p in fm.PARTS.items()])
    show(f'<div class="u-pass"><div class="top"><div><b>Supplier Carbon Passport</b><br>Demo Forging Works (fictional)</div>'
         f'<div style="text-align:right">{period}<br>Simulated data, not verified</div></div><div class="body"><div class="u-grid" style="margin:0">'
         + "".join(f'<div><div style="color:{GREY}">{l}</div><div style="font:700 1.5rem Poppins,sans-serif">{v}</div></div>' for l, v in [
             ("Per kg of good product", f"{i1:.2f} kg CO₂e"), ("Change from baseline", f"{i1 / i0 - 1:+.1%}" if DONE else "Baseline"),
             ("Fuel burned on site (Scope 1)", f"{s1:.2f} t"), ("Bought electricity (Scope 2)", f"{s2:.1f} t")]) + "</div></div></div>")
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.subheader("Carbon in each part")
        f = fig(300, barmode="group")
        f.add_bar(x=parts.Part, y=parts["Before (kg CO₂e)"], name="Before", marker_color=RUST, text=parts["Before (kg CO₂e)"])
        if DONE:
            f.add_bar(x=parts.Part, y=parts["Now (kg CO₂e)"], name="After", marker_color=TEAL, text=parts["Now (kg CO₂e)"])
        f.update_traces(texttemplate="%{text:.2f}", textposition="outside", cliponaxis=False)
        f.update_yaxes(title="kg CO₂e per good part", rangemode="tozero")
        plot(f, "co2")
    with c2:
        st.subheader("What an order carries")
        n = st.selectbox("Part", list(fm.PARTS))
        q = st.number_input("Order size (parts)", 100, 1000000, 10000, 500)
        kg = fm.PARTS[n]["kg"]
        st.metric("Carbon in this order", f"{i1 * kg * q / 1000:.1f} t CO₂e",
                  f"{(i1 - i0) * kg * q / 1000:.1f} t vs baseline" if DONE else None, delta_color="inverse")
    st.warning("Covers the factory gate only: site fuel and bought electricity. Steel making (Scope 3) is not included and is usually the largest "
               "share of a forging's footprint, so a buyer would need to add it.")
    doc = {"product_footprints": [{"part": r["Part"], "unit": "piece", "kg_co2e": r["Now (kg CO₂e)"]} for r in parts.to_dict("records")],
           "period": period, "boundary": "gate-to-gate, Scope 1 and 2 only", "scope1_t": round(s1, 3), "scope2_t": round(s2, 3),
           "grid_factor_t_per_mwh": cfg["grid_factor"], "status": "simulated, unverified prototype"}
    rows = [("Per kg of good product", f"{i1:.3f} kg CO2e"), ("Scope 1, site diesel", f"{s1:.2f} t CO2e"), ("Scope 2, electricity", f"{s2:.2f} t CO2e")]
    prow = [(f"{r['Part']} ({r['Weight (kg)']} kg)", f"{r['Now (kg CO₂e)']} kg CO2e (baseline {r['Before (kg CO₂e)']})") for r in parts.to_dict("records")]
    c1, c2, _ = st.columns([2, 2, 2])
    c1.download_button("Download passport (PDF)", reports.make_pdf(
        "Supplier Carbon Passport", f"Demo Forging Works (fictional). Period: {period}", [("Factory", rows), ("Parts", prow)],
        [f"Grid factor: {cfg['grid_factor']:.3f} t CO2/MWh. Diesel: {cfg['diesel_factor']} kg CO2e per litre.",
         "Emissions are shared between parts by weight and charged to good parts only.", "Steel production and other Scope 3 emissions are excluded."]),
        "UrjaOS_carbon_passport.pdf", "application/pdf", type="primary", width="stretch")
    c2.download_button("Download data (JSON)", json.dumps(doc, indent=2, ensure_ascii=False), "UrjaOS_carbon_passport.json", "application/json", width="stretch")


@st.cache_data(show_spinner="Loading real meter data...")
def load_hipe():
    d = pd.read_csv(HIPE, usecols=["timestamp_utc", "machine", "P_kW__mean", "record_status"], low_memory=False)
    d["ts"] = pd.to_datetime(d.timestamp_utc, utc=True, errors="coerce").dt.tz_convert("Europe/Berlin")
    d["kw"] = pd.to_numeric(d.P_kW__mean, errors="coerce")
    # Known -0.01 kW meter offset on one machine; other negatives are kept
    d.loc[(d.machine == "PickAndPlaceUnit") & np.isclose(d.kw, -0.01, atol=5e-6, rtol=0), "kw"] = 0.0
    d["observed"] = d.record_status.eq("observed") & d.kw.notna()
    d["kwh"] = np.where(d.observed, d.kw.clip(lower=0) * .25, np.nan)
    d["machine"] = d.machine.astype(str)
    return d[["ts", "machine", "kw", "kwh", "observed"]]


def hipe_page():
    head("Real meter check", "The same idle rule, tested on real machines: three months of meter data from a German electronics factory.")
    try:
        d = load_hipe()
    except Exception as e:
        st.error(f"Could not load the HIPE file: {e}")
        return
    main = d[d.machine == "MainTerminal"]
    mach = d[(d.machine != "MainTerminal") & d.observed].copy()
    # On = above 5% of the machine's own high load; idle = on, but below 30% of it
    top = mach.groupby("machine").kw.transform(lambda s: s.quantile(.99))
    mach["state"] = np.select([mach.kw < .05 * top, mach.kw < .30 * top], ["Off", "Idle"], "Running")
    on = mach[mach.state != "Off"]
    t = pd.DataFrame({"kwh": mach.groupby("machine").kwh.sum(), "idle": on[on.state == "Idle"].groupby("machine").kwh.sum(),
                      "share": on.groupby("machine").state.agg(lambda s: (s == "Idle").mean())}).fillna(0).sort_values("kwh")
    wk = main.assign(we=main.ts.dt.dayofweek >= 5).groupby("we").kw.mean()
    cards([("Energy at the main meter", f"{main.kwh.sum():,.0f} kWh", "1 Oct to 31 Dec 2017", ""),
           ("Machines metered", f"{t.shape[0]}", "Plus the main meter", ""),
           ("Weekend load", f"{wk.get(True, np.nan) / wk.get(False, np.nan):.0%} of weekday", "Power drawn while little is made", ""),
           ("Meter readings present", f"{d.observed.mean():.1%}", "15-minute intervals", "")])
    st.subheader("Energy used by each real machine")
    f = fig(420, barmode="stack")
    f.add_bar(y=t.index, x=t.kwh - t.idle, orientation="h", name="Running or off", marker_color=TEAL, hovertemplate="%{y}: %{x:,.0f} kWh<extra></extra>")
    f.add_bar(y=t.index, x=t.idle, orientation="h", name="On but idle", marker_color=ORANGE, hovertemplate="%{y}: %{x:,.0f} kWh idle<extra></extra>")
    f.update_xaxes(title="kWh in three months", showgrid=True, gridcolor="#EFE8DE")
    plot(f, "hipe")
    m = st.selectbox("See one machine's average day", list(t.index[::-1]))
    x = mach[mach.machine == m]
    x = x.assign(h=x.ts.dt.hour, day=np.where(x.ts.dt.dayofweek >= 5, "Weekend", "Weekday")).groupby(["day", "h"]).kw.mean()
    f = fig(300)
    for k, c in (("Weekday", TEAL), ("Weekend", RUST)):
        if k in x.index.get_level_values(0):
            f.add_scatter(x=x[k].index, y=x[k].to_numpy(), name=k, line=dict(color=c, width=2.5))
    f.update_yaxes(title="Average kW", rangemode="tozero")
    f.update_xaxes(dtick=3, ticksuffix=":00")
    plot(f, "hipe_day")
    st.caption("Idle here means switched on but below 30% of the machine's own high load. This is a screening rule, not proof of waste. "
               "Source: HIPE dataset, Karlsruhe Institute of Technology, CC BY 4.0. It is not Indian forging data.")


def own_data_page():
    head("Use your own numbers", "Type in any factory's figures. Works for forging, textiles, ceramics, plastics and more.")
    a, b, c = st.tabs(["Factory KPIs", "Before and after", "Carbon calculator"])
    with a:
        factory_kpis.render_factory_kpis()
    with b:
        savings_module.render_savings_module()
    with c:
        carbon_passport.render_carbon_passport()


def about_page():
    head("Data and settings", "What is real, what is simulated, and the numbers you can change.")
    st.markdown("""
| Item | Real or simulated | Source |
| --- | --- | --- |
| Demo forging factory: machines, tonnes, rejects | **Simulated** | Built in this app |
| The 30 days after the fixes | **Simulated** | Effect of each fix is assumed, then measured by the savings model |
| Real meter check | **Real** | HIPE dataset, KIT Germany, 2017, CC BY 4.0 |
| Furnace comparison, 497 and 330 kWh/t | **Real** | Bureau of Energy Efficiency forging report, 2021 |
| Power prices | Example based on Tamil Nadu time-of-day rates | Change below to match your bill |
| Grid factor 0.710 | Real, older edition (v21) | Central Electricity Authority. Version 22 came out in August 2026 |
| Diesel use | **Simulated** | Diesel factor of 2.68 kg CO₂e per litre is a common approximate value |

UrjaOS gives advice only. It does not control machines.
""")
    st.subheader("Change the settings")
    with st.form("cfg"):
        c = st.columns(3)
        new = {"base_rate": c[0].number_input("Power price (₹/kWh)", 1.0, 20.0, cfg["base_rate"], .25),
               "peak_pct": c[1].number_input("Peak-hour extra (%)", 0.0, 100.0, cfg["peak_pct"], 5.0),
               "night_pct": c[2].number_input("Night discount (%)", 0.0, 50.0, cfg["night_pct"], 5.0),
               "grid_factor": c[0].number_input("Grid factor (t CO₂/MWh)", .05, 1.5, cfg["grid_factor"], .001, format="%.3f"),
               "diesel_l_month": c[1].number_input("Diesel per month (litres)", 0.0, 5000.0, cfg["diesel_l_month"], 10.0),
               "diesel_factor": c[2].number_input("Diesel factor (kg CO₂e/litre)", .5, 5.0, cfg["diesel_factor"], .01)}
        if st.form_submit_button("Save settings", type="primary"):
            cfg.update(new)
            st.rerun()


# ---------------------------------------------------------------- navigation
P = {"tower": st.Page(control_tower, title="Plant Control Tower", icon=":material/dashboard:", default=True),
     "machine": st.Page(machine_page, title="Machine Intelligence", icon=":material/precision_manufacturing:", url_path="machines"),
     "optimiser": st.Page(optimiser_page, title="Smart Optimiser", icon=":material/schedule:", url_path="optimiser"),
     "action": st.Page(action_page, title="Action Centre", icon=":material/task_alt:", url_path="actions"),
     "savings": st.Page(savings_page, title="Savings & Performance", icon=":material/savings:", url_path="savings"),
     "passport": st.Page(passport_page, title="Carbon Passport", icon=":material/eco:", url_path="passport")}
st.logo(str(Path(__file__).parent / 'logo.svg'), size='large')
nav = st.navigation({"Demo factory": list(P.values()), "More": [
    st.Page(hipe_page, title="Real meter check", icon=":material/electric_meter:", url_path="real-meters"),
    st.Page(own_data_page, title="Use your own numbers", icon=":material/edit_note:", url_path="your-numbers"),
    st.Page(about_page, title="Data and settings", icon=":material/tune:", url_path="data")]})
with st.sidebar:
    st.write(f"{len(accepted)} of {len(fm.ACTIONS)} fixes accepted")
    if st.button("Restart the demo", icon=":material/restart_alt:", width="stretch"):
        store.reset(WS)
        st.session_state["cfg"] = dict(fm.DEFAULTS)
        st.rerun()
st.query_params["ws"] = WS
nav.run()
st.caption("Demo factory data is simulated. Real meter data: HIPE, KIT, CC BY 4.0.")
