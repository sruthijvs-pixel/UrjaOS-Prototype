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
import factory_model_29th_Dec as fm
import optimizer_module as opt
import reports_29th_Dec as reports
import savings_module
import store_29th_Dec as store
import ui_29th_Dec as ui
from ui_29th_Dec import FOREST, GREEN, GREY, LIME, cards, esc, fig, head, hero, lakh, plot, show

st.set_page_config(page_title="UrjaOS | Factory energy intelligence", page_icon="⚡", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)

HIPE = Path(__file__).parent / "data" / "processed" / "HIPE_3Month_Machine_Energy_Reference_v1.csv"

# ---------------------------------------------------------------- shared state
# The workspace id lives in the session and in the link, so decisions survive
# both page changes and a browser refresh.
if "ws" not in st.session_state:
    st.session_state["ws"] = st.query_params.get("ws") or uuid.uuid4().hex[:10]
WS = st.session_state["ws"]
if "cfg" not in st.session_state:
    saved = store.load_settings(WS)
    st.session_state["cfg"] = {k: saved.get(k, v) for k, v in fm.DEFAULTS.items()}
cfg = st.session_state["cfg"]


@st.cache_data(show_spinner="Building the demo factory...", max_entries=16)
def load_factory(accepted, version):
    return fm.simulate(accepted)


@st.cache_data(max_entries=16, show_spinner=False)
def analyse(accepted, cfg_items, version):
    c = dict(cfg_items)
    df = fm.price(load_factory(accepted, version), c)
    ver = fm.verify(df)
    return {"df": df, "base": fm.summary(df, "Baseline"), "after": fm.summary(df, "After"),
            "ver": ver, "ledger": fm.ledger(df, ver, c), "alerts": fm.alerts(df, c), "est": fm.estimates(df, c),
            "tonnes_year": fm.annual_tonnes(df)}


decisions = store.latest(WS)
accepted = tuple(k for k in fm.ACTIONS if decisions.get(k) == "Accepted")
# The version keeps saved results from an older model out of the new app
R = analyse(accepted, tuple(sorted(cfg.items())), fm.MODEL_VERSION)
DF, BASE, AFTER, V, AL, EST, L = (R[k] for k in ("df", "base", "after", "ver", "alerts", "est", "ledger"))
DONE = bool(accepted)
# Every page reads these yearly figures, so the numbers always agree
B, NOW = L["before"], L["after"] if DONE else L["before"]


def accept(keys, who, note=""):
    for k in keys:
        store.record(WS, k, "Accepted", who, note)


def next_page(key, label):
    st.page_link(P[key], label=f"Next: {label}", icon=":material/arrow_forward:")


EST_KWH, EST_INR = sum(e["kwh"] for e in EST.values()), sum(e["inr"] for e in EST.values())
YEAR = ({"inr": L["inr"], "co2": L["co2"], "basis": f"Measured, {len(accepted)} of {len(fm.ACTIONS)} fixes accepted"} if DONE else
        {"inr": EST_INR, "co2": EST_KWH * cfg["grid_factor"] / 1000, "basis": "Estimate for all 4 fixes, may overlap"})


def invest():
    """One payback rule for the whole app: upfront cost ÷ monthly saving after subscription."""
    up, save = cfg["kit"] + cfg["install"], YEAR["inr"] / 12
    net = save - cfg["sub"]
    return {"up": up, "save": save, "net": net, "pay": up / net if net > 0 else None, "three": net * 36 - up}


# ---------------------------------------------------------------- pages
def control_tower():
    head("Plant Control Tower", "Energy, cost, output and carbon for the whole factory on one screen.")
    if not DONE:
        hero("Simulated forging factory, September and October 2026",
             f"This plant spends {lakh(B['cost'])} a year on power. About {lakh(EST_INR)} of it looks avoidable.",
             f"UrjaOS found {len(AL)} problems. Accept the fixes in the Action Centre, or run the full loop now to see the verified result.")
        if st.button("Run the full loop", type="primary", icon=":material/play_arrow:"):
            accept(fm.ACTIONS, "Demo supervisor", "Accepted through the guided demo")
            st.rerun()
    else:
        hero(f"{len(accepted)} of {len(fm.ACTIONS)} actions accepted, checked over 30 days (simulated)",
             f"Verified saving: {lakh(L['inr'])} a year, {L['pct']:.1%} less energy for the same output.",
             "The saving is measured against what this plant would have used for the same tonnes, not against last month's bill.")
    parts, base_parts = fm.cost_per_part(NOW), fm.cost_per_part(B)
    d = lambda k: f"{B[k]:,.0f} before, {NOW[k] / B[k] - 1:+.1%}" if DONE else "Before any fix"
    tone = "good" if DONE else ""
    cards([
        ("Energy per tonne", f"{NOW['sec']:.0f} kWh", d("sec"), tone),
        ("Power cost per year", lakh(NOW["cost"]), f"{lakh(B['cost'])} before, {NOW['cost'] / B['cost'] - 1:+.1%}" if DONE else "Before any fix", tone),
        ("Output per year", f"{NOW['tonnes']:,.0f} tonnes", "Same before and after", ""),
        ("Carbon per year", f"{NOW['co2']:,.0f} t CO₂e", d("co2"), tone)])

    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.subheader("Energy per tonne, day by day")
        x = V["daily"][V["daily"].working]
        f = fig()
        for p, col, n in (("Baseline", LIME, "Before"), ("After", GREEN, "After the fixes" if DONE else "No action taken yet")):
            q = x[x.period == p]
            f.add_scatter(x=q.date, y=q.sec, mode="lines", line=dict(color=col, width=2.5), name=n,
                          hovertemplate="%{x|%d %b}: %{y:.0f} kWh/t<extra></extra>")
        f.add_hline(y=fm.PLANT_TARGET, line=dict(color=FOREST, dash="dot", width=1.5),
                    annotation_text=f"Target {fm.PLANT_TARGET}", annotation_position="bottom left")
        f.update_yaxes(title="kWh per tonne")
        plot(f, "sec")
    with c2:
        st.subheader("Energy cost in every part")
        f = fig(barmode="group")
        names = list(parts)
        f.add_bar(x=names, y=[base_parts[n]["inr"] for n in names], name="Before", marker_color=LIME,
                  text=[f"₹{base_parts[n]['inr']:.1f}" for n in names])
        if DONE:
            f.add_bar(x=names, y=[parts[n]["inr"] for n in names], name="After", marker_color=GREEN,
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
    for m, col in zip(fm.MACHINES, ["#12553A", LIME, "#3FA66B", "#D3E8A6", "#1F8A7A", "#B4C4B2"]):
        f.add_bar(x=list(range(24)), y=load[m].to_numpy(), name=m, marker_color=col,
                  hovertemplate=m + ", %{x}:00: %{y:.0f} kW<extra></extra>")
    for a, b in ((5.5, 9.5), (17.5, 21.5)):
        f.add_vrect(x0=a, x1=b, fillcolor=LIME, opacity=.10, line_width=0, layer="below",
                    annotation_text="Peak price", annotation_position="top left")
    f.update_layout(barmode="stack", bargap=.15, legend=dict(y=-.18, yanchor="top"))
    f.update_xaxes(title=None, dtick=3, ticksuffix=":00")
    f.update_yaxes(title="Average kW on working days")
    plot(f, "load")
    next_page("machine", "see what is wasting energy")


def machine_page():
    head("Machine Intelligence", "Simple, visible rules flag waste. Each alert shows its evidence and its yearly cost.", 1)
    st.subheader("Alerts, biggest cost first")
    st.caption("Raised on the 60-day baseline. Severity is the yearly cost as a share of the power bill: Critical 5% or more, High 2%, Medium 1%, Low below that.")
    for _, a in AL.iterrows():
        with st.container(border=True):
            c1, c2, c3 = st.columns([5, 2, 2], vertical_alignment="center")
            tag = {"Critical": "c", "High": "h", "Medium": "a", "Low": "g"}[a.severity]
            with c1:
                show(f'<span class="u-tag {tag}">{a.severity}</span> <b>{esc(a.machine)}: {esc(a.alert)}</b>'
                     f'<div class="u-ev"><span>Observed <b>{esc(a.observed)}</b></span><span>Target <b>{esc(a.target)}</b></span>'
                     f'<span>Gap <b>{esc(a.gap)}</b></span></div>'
                     f'<div style="color:{GREY};padding-bottom:12px">{esc(a.evidence)}. Rule: {esc(a.rule)}.</div>')
            c2.metric("Estimated yearly cost", lakh(a.inr_year))
            c3.write(f"**{decisions.get(a.action, 'Waiting for decision')}**")
    st.warning(f"Do not add these up as a promise. Some savings overlap: merging furnace batches also changes how much heating falls in peak hours. "
               f"Each one is a separate estimate; the simple total is {lakh(EST_INR)}." + (f" Measured together, the accepted fixes save {lakh(L['inr'])}." if DONE else
               " The Savings page measures the accepted fixes together, so nothing is counted twice."))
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
    colors = ["#E6EDE2", LIME, GREEN]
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
    st.subheader("Equipment health")
    st.caption("Early warnings from slow changes in power use. These are trend rules, not a trained failure model.")
    d, month, hit = fm.leak_trend(DF)
    rate = fm.heating_rate(DF[DF.period == "Baseline"])
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown("**Air compressor: leaks are growing**")
        f = fig(270)
        f.add_scatter(x=d.index, y=d, mode="lines", line=dict(color=LIME, width=2.5), hovertemplate="%{x|%d %b}: %{y:.2f} kW<extra></extra>")
        f.add_hline(y=3.5, line=dict(color=FOREST, dash="dot"), annotation_text="Service limit 3.5 kW", annotation_position="bottom left")
        f.update_yaxes(title="kW with no production", range=[0, 4])
        plot(f, "leak")
        st.write(f"Rising by {month:.2f} kW a month. " + (f"At this rate it passes the limit in {hit:%B %Y}." if hit is not None else "It is not close to the limit.")
                 + (" The leak repair has been accepted." if decisions.get("A3") == "Accepted" else " Repair is waiting in the Action Centre."))
    with c2:
        st.markdown("**Furnace 1: heating rate is steady**")
        f = fig(270)
        f.add_scatter(x=rate.index, y=rate, mode="lines", line=dict(color=GREEN, width=2.5), hovertemplate="%{x|%d %b}: %{y:.0f} kWh/t<extra></extra>")
        f.update_yaxes(title="kWh per tonne while heating", range=[300, 480])
        plot(f, "wear")
        st.write(f"Average {rate.mean():.0f} kWh/t while heating. The spikes are days with many small batches, so this points to scheduling and not to a worn furnace.")
    next_page("optimiser", "find a cheaper schedule")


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
        f.add_vrect(x0=a, x1=b, fillcolor=LIME, opacity=.12, line_width=0, layer="below",
                    annotation_text="Peak price", annotation_position="top left")
    for col, name, colr in (("Current_start_hour", "Today", "#A7B5A6"), ("Best", "Best plan", GREEN)):
        f.add_bar(y=j2.Batch, x=j2.Duration_h, base=j2[col], orientation="h", name=name, marker_color=colr,
                  hovertemplate="%{y}: starts %{base}:00, runs %{x} h<extra>" + name + "</extra>")
    f.update_layout(barmode="group", bargap=.3, legend=dict(y=-.12, yanchor="top"))
    f.update_xaxes(range=[0, 24], dtick=3, ticksuffix=":00")
    f.update_yaxes(autorange="reversed")
    plot(f, "gantt")
    st.subheader("Why each slot was chosen")
    show('<div class="u-table"><table><tr><th>Batch</th><th>Today</th><th>Best plan</th><th>Average price</th><th>Must finish by</th><th>Saves per day</th><th>Reason</th></tr>' + "".join(
        f"<tr><td>{esc(j.Batch)}<br><small>{esc(j.Machine)}</small></td>"
        f"<td>{int(j.Current_start_hour)}:00–{int(j.Current_start_hour + j.Duration_h)}:00</td><td><b>{int(j.Best)}:00–{int(j.Best + j.Duration_h)}:00</b></td>"
        f"<td>₹{np.mean(rates[int(j.Current_start_hour):int(j.Current_start_hour + j.Duration_h)]):.2f} → ₹{np.mean(rates[int(j.Best):int(j.Best + j.Duration_h)]):.2f}</td>"
        f"<td>{int(j.Deadline_hour)}:00</td>"
        f"<td>₹{j.Energy_kWh / j.Duration_h * (sum(rates[int(j.Current_start_hour):int(j.Current_start_hour + j.Duration_h)]) - sum(rates[int(j.Best):int(j.Best + j.Duration_h)])):,.0f}</td>"
        f"<td>{fm.plan_reason(j, int(j.Best), rates)}</td></tr>" for j in j2.itertuples()) + "</table></div>")
    busy = [(str(j.Machine).strip(), h) for j in j2.itertuples() for h in range(int(j.Best), int(j.Best + j.Duration_h))]
    checks = [("No machine runs two batches at once", len(busy) == len(set(busy))),
              ("Every batch starts and finishes inside its window", bool(((j2.Best >= j2.Earliest_start_hour) & (j2.Best + j2.Duration_h <= j2.Deadline_hour)).all())),
              (f"Power stays within {limit} kW", p1 <= limit + 1e-6)]
    show(" ".join(f'<span class="u-tag {"g" if ok else "r"}">{"✓" if ok else "✗"} {t}</span>' for t, ok in checks))
    st.caption("Every allowed combination was checked, so this is the cheapest plan." if optimal else
               "Best plan found within the search limit. A cheaper one may exist.")
    st.info(f"This is one example day where most batches start in peak hours, so do not multiply it by 365. The yearly estimate in the Action Centre "
            f"({lakh(EST['A4']['inr'])}) uses the average of 60 days and moves only part of the furnace work.")
    if decisions.get("A4") == "Accepted":
        st.success("The off-peak plan is already accepted in the Action Centre.")
        next_page("action", "review the decisions")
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
    iv = invest()
    st.markdown("**Energy saving is larger than the measurement uncertainty.**" if V["kwh"] > V["margin"] else
                "**The energy saving is too small to tell apart from normal day-to-day variation.**")
    cards([("Verified saving per year", lakh(L["inr"]), f"Estimate before acting: {lakh(est)}", "good"),
           ("Less energy, same output", f"{L['pct']:.1%}", f"{L['kwh']:,.0f} kWh a year", ""),
           ("Carbon avoided per year", f"{L['co2']:.0f} t CO₂", f"At {cfg['grid_factor']:.3f} t per MWh", ""),
           ("Payback", f"{iv['pay']:.1f} months" if iv["pay"] else "None", f"On {lakh(iv['up'])} upfront", "")])
    st.subheader("How the numbers connect")
    a = L["after"]
    row = lambda n, x, y, f, g=None: f"<tr><td>{n}</td><td>{f(x)}</td><td>{f(y)}</td><td>{g or f'{y / x - 1:+.1%}'}</td></tr>"
    num = lambda x: f"{x:,.0f}"
    show('<div class="u-table"><table><tr><th>One year, same output</th><th>Before</th><th>After</th><th>Change</th></tr>'
         + row("Output (tonnes)", B["tonnes"], a["tonnes"], num, "Same") + row("Energy per tonne (kWh)", B["sec"], a["sec"], lambda x: f"{x:.1f}")
         + row("Energy (kWh)", B["kwh"], a["kwh"], num) + row("Average power price (₹ per kWh)", B["rate"], a["rate"], lambda x: f"{x:.2f}")
         + row("Power cost (₹)", B["cost"], a["cost"], num) + row("Carbon from electricity (t CO₂)", B["s2"], a["s2"], lambda x: f"{x:,.1f}")
         + "</table></div>")
    show(f'<div class="u-sub" style="max-width:none">{lakh(L["inr_less"])} from using less energy + {lakh(L["inr_cheaper"])} from cheaper hours = <b>{lakh(L["inr"])}</b>. '
         f'All pages use this one table.</div>')
    st.subheader("Is it worth the money?")
    cards([("Paid on day one", lakh(iv["up"]), "Metering kit and installation", ""), ("Saving per month", lakh(iv["save"]), "From the table above", ""),
           ("Kept after subscription", f"₹{iv['net']:,.0f}", f"₹{cfg['sub']:,.0f} a month subscription", ""),
           ("Gain over three years", lakh(iv["three"]), "After all costs, if savings hold", "good" if iv["three"] > 0 else "bad")])
    if iv["pay"] and iv["pay"] <= 12:
        st.success("Recommendation: go ahead with a pilot. The money comes back within 12 months, which is the limit set in the Rollout plan.")
    else:
        st.warning("Recommendation: wait. The money does not come back within 12 months, which is the limit set in the Rollout plan.")
    st.page_link(P["rollout"], label="Change these costs in the Rollout plan", icon=":material/tune:")
    st.subheader("Output and quality check")
    d = V["daily"][V["daily"].working]
    q0, q1 = (d[d.period == p] for p in ("Baseline", "After"))
    good0, good1 = BASE["good"] / BASE["tonnes"], AFTER["good"] / AFTER["tonnes"]
    show('<div class="u-table"><table><tr><th>Check</th><th>Before</th><th>After</th></tr>'
         f'<tr><td>Tonnes per working day</td><td>{q0.tonnes.mean():.2f}</td><td>{q1.tonnes.mean():.2f}</td></tr>'
         f'<tr><td>Good parts</td><td>{good0:.1%}</td><td>{good1:.1%}</td></tr>'
         '</table></div>')
    st.caption("The simulation holds average output and rejects equal, to compare like for like. It does not prove the fixes protect quality. A pilot must confirm that on a real line.")
    st.subheader("Expected use against actual use")
    d = V["daily"]
    f = fig(360)
    f.add_scatter(x=d.date, y=d.expected, name="Expected for this output", line=dict(color=GREY, dash="dot", width=2),
                  hovertemplate="%{x|%d %b}: %{y:,.0f} kWh<extra>Expected</extra>")
    f.add_scatter(x=d.date, y=d.kwh, name="Actual", line=dict(color=GREEN, width=2.5), hovertemplate="%{x|%d %b}: %{y:,.0f} kWh<extra>Actual</extra>")
    f.add_vline(x=fm.AFTER_START.timestamp() * 1000, line=dict(color=LIME, width=1.5), annotation_text="Fixes start", annotation_position="top right")
    f.update_yaxes(title="kWh per day", rangemode="tozero")
    plot(f, "ver")
    st.caption(f"In the 30-day check the plant used {V['actual']:,.0f} kWh against {V['expected']:,.0f} kWh expected: {V['kwh']:,.0f} ± {V['margin']:,.0f} kWh saved.")
    st.caption(f"Baseline model: daily energy from tonnes made and working days. On working days it explains {V['r2_work']:.0%} of the variation; "
               f"typical error is {V['cv']:.1%} of daily use. The dips are Sundays.")
    st.subheader("Where the energy saving came from")
    m0, m1 = fm.machine_sec(DF, "Baseline"), fm.machine_sec(DF, "After")
    # Scaled so the bars end at the same-output figure used on every page
    diff = ((m1 - m0) * (L["after"]["sec"] - B["sec"]) / (m1.sum() - m0.sum()))[lambda s: s.abs() >= 0.5].sort_values()
    f = fig(360)
    f.add_waterfall(x=["Before", *diff.index, "After"], measure=["absolute"] + ["relative"] * len(diff) + ["total"],
                    y=[m0.sum(), *diff, 0], text=[f"{m0.sum():.0f}", *[f"{v:+.0f}" for v in diff], f"{L['after']['sec']:.0f}"],
                    textposition="outside", cliponaxis=False, connector=dict(line=dict(color=ui.LINE)),
                    decreasing=dict(marker_color=GREEN), increasing=dict(marker_color=LIME), totals=dict(marker_color=FOREST),
                    hovertemplate="%{x}: %{text} kWh/t<extra></extra>")
    lo = np.floor(min(m0.sum(), m1.sum()) / 50 - 1) * 50
    f.update_yaxes(range=[lo, m0.sum() * 1.03], title="kWh per tonne (axis is cut)")
    f.update_layout(showlegend=False)
    plot(f, "bridge")
    rows = [("Accepted actions", ", ".join(fm.ACTIONS[k]["title"] for k in accepted)),
            ("Output per year (same before and after)", f"{B['tonnes']:,.0f} tonnes"),
            ("Energy per tonne", f"{B['sec']:.1f} to {a['sec']:.1f} kWh ({-L['pct']:.1%})"),
            ("Power cost per year", f"Rs {B['cost']:,.0f} to Rs {a['cost']:,.0f}"),
            ("Verified saving per year", f"Rs {L['inr']:,.0f}"), ("Energy saved per year", f"{L['kwh']:,.0f} kWh"),
            ("Saved in the 30-day check", f"{V['kwh']:,.0f} +/- {V['margin']:,.0f} kWh"),
            ("Carbon avoided per year", f"{L['co2']:.1f} t CO2")]
    money = [("Paid on day one", f"Rs {iv['up']:,.0f}"), ("Subscription", f"Rs {cfg['sub']:,.0f} a month"),
             ("Payback after subscription", f"{iv['pay']:.1f} months" if iv["pay"] else "Not reached"), ("Gain over three years", f"Rs {iv['three']:,.0f}")]
    st.download_button("Download the loan-ready savings report (PDF)", reports.make_pdf(
        "UrjaOS savings report", f"Simulated forging factory. Prepared {date.today():%d %b %Y}", [("Result", rows), ("Investment", money)],
        ["Baseline: 60 days. Check period: 30 days, scaled to a year.",
         "Expected use is a regression of daily kWh on tonnes and working days.",
         "Rupee saving = yearly power cost before, less yearly power cost after, at the same output.",
         f"Prices: Rs {cfg['base_rate']:.2f} per kWh, +{cfg['peak_pct']:.0f}% in peak hours, -{cfg['night_pct']:.0f}% at night."]),
        "UrjaOS_savings_report.pdf", "application/pdf", type="primary")
    next_page("passport", "share the carbon result with a buyer")


def passport_page():
    head("Carbon Passport", "One page an OEM buyer can read: the carbon in each part and how it is falling.", 5)
    s1, s2, i0, i1 = NOW["s1"], NOW["s2"], B["co2_kg"], NOW["co2_kg"]
    period = "Yearly figures, from the November 2026 check" if DONE else "Yearly figures, from September and October 2026"
    parts = pd.DataFrame([{"Part": n, "Weight (kg)": p["kg"], "Before (kg CO₂e)": round(i0 * p["kg"], 2),
                           "Now (kg CO₂e)": round(i1 * p["kg"], 2)} for n, p in fm.PARTS.items()])
    show(f'<div class="u-pass"><div class="top"><div><b>Supplier Carbon Passport</b><br>Demo Forging Works (fictional)</div>'
         f'<div style="text-align:right">{period}<br>Simulated data, not verified</div></div><div class="body"><div class="u-grid" style="margin:0">'
         + "".join(f'<div><div style="color:{GREY}">{l}</div><div style="font:700 1.5rem Poppins,sans-serif">{v}</div></div>' for l, v in [
             ("Per kg of good product", f"{i1:.2f} kg CO₂e"), ("Change from baseline", f"{i1 / i0 - 1:+.1%}" if DONE else "Baseline"),
             ("Fuel burned on site (Scope 1)", f"{s1:.1f} t a year"), ("Bought electricity (Scope 2)", f"{s2:,.0f} t a year")]) + "</div></div></div>")
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.subheader("Carbon in each part")
        f = fig(300, barmode="group")
        f.add_bar(x=parts.Part, y=parts["Before (kg CO₂e)"], name="Before", marker_color=LIME, text=parts["Before (kg CO₂e)"])
        if DONE:
            f.add_bar(x=parts.Part, y=parts["Now (kg CO₂e)"], name="After", marker_color=GREEN, text=parts["Now (kg CO₂e)"])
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
    st.subheader("What is counted")
    show('<div class="u-table"><table><tr><th>Part</th><th>Counted?</th><th>How</th></tr>'
         f'<tr><td>Scope 1: fuel burned on site</td><td><span class="u-tag g">Yes</span></td><td>Diesel, {cfg["diesel_l_month"]:.0f} litres a month × {cfg["diesel_factor"]} kg CO₂e per litre (assumed use)</td></tr>'
         f'<tr><td>Scope 2: bought electricity</td><td><span class="u-tag g">Yes</span></td><td>kWh × {cfg["grid_factor"]:.3f} t CO₂ per MWh, location-based</td></tr>'
         '<tr><td>Scope 3: steel, transport, other suppliers</td><td><span class="u-tag r">No</span></td><td>Usually the largest share of a forging. A buyer must add it.</td></tr>'
         '<tr><td>Sharing between parts</td><td>By weight</td><td>Total carbon ÷ good output in kg × part weight. Rejected parts are charged to the good ones.</td></tr></table></div>')
    if DONE:
        st.caption(f"Total carbon falls {1 - i1 / i0:.1%}, slightly less than the {L['pct']:.1%} energy saving, because site diesel does not change.")
    doc = {"product_footprints": [{"part": r["Part"], "unit": "piece", "kg_co2e": r["Now (kg CO₂e)"]} for r in parts.to_dict("records")],
           "period": period, "boundary": "gate-to-gate, Scope 1 and 2 only; Scope 3 excluded", "allocation": "by weight, good output only",
           "scope1_t_per_year": round(s1, 3), "scope2_t_per_year": round(s2, 3),
           "grid_factor_t_per_mwh": cfg["grid_factor"], "status": "simulated, unverified prototype"}
    rows = [("Per kg of good product", f"{i1:.3f} kg CO2e"), ("Scope 1, site diesel", f"{s1:.2f} t CO2e a year"),
            ("Scope 2, electricity", f"{s2:.1f} t CO2e a year"), ("Scope 3, including steel", "Not included")]
    prow = [(f"{r['Part']} ({r['Weight (kg)']} kg)", f"{r['Now (kg CO₂e)']} kg CO2e (baseline {r['Before (kg CO₂e)']})") for r in parts.to_dict("records")]
    c1, c2, _ = st.columns([2, 2, 2])
    c1.download_button("Download passport (PDF)", reports.make_pdf(
        "Supplier Carbon Passport", f"Demo Forging Works (fictional). Period: {period}", [("Factory", rows), ("Parts", prow)],
        [f"Grid factor: {cfg['grid_factor']:.3f} t CO2/MWh (default: CEA CO2 Baseline Database v22.0, FY 2025-26). Diesel: {cfg['diesel_factor']} kg CO2e per litre.",
         "Emissions are shared between parts by weight and charged to good parts only.", "Steel production and other Scope 3 emissions are excluded."]),
        "UrjaOS_carbon_passport.pdf", "application/pdf", type="primary", width="stretch")
    c2.download_button("Download data (JSON)", json.dumps(doc, indent=2, ensure_ascii=False), "UrjaOS_carbon_passport.json", "application/json", width="stretch")
    next_page("clean", "cut carbon further with solar")


def clean_page():
    head("Solar and fuel switch", "The next step after cutting waste: cleaner energy, matched to this plant's working hours.")
    st.subheader("Rooftop solar")
    c = st.columns(3)
    kwp = c[0].slider("Solar size (kWp)", 0, 200, 60, 5)
    price = c[1].number_input("Installed price (₹ per kWp)", 20000, 100000, 45000, 1000, help="Assumption. Replace with a supplier quote.")
    sun = c[2].number_input("Units made per kWp per day", 2.0, 6.0, 4.0, .1, help="Assumption. About 4 is common in India; depends on the site.")
    s = fm.solar(DF, cfg, kwp, sun, "After" if DONE else "Baseline")
    cost = kwp * price
    cards([("Saving per year", lakh(s["inr"]), "Only solar used on site is counted", "good" if kwp else ""),
           ("Share of power from solar", f"{s['used'] / s['load']:.0%}", f"{s['used']:,.0f} kWh a year", ""),
           ("Carbon avoided per year", f"{s['used'] * cfg['grid_factor'] / 1000:.0f} t CO₂", "On top of the efficiency savings", ""),
           ("Payback", f"{cost / s['inr']:.1f} years" if s["inr"] > 0 else "None", f"On {lakh(cost)}", "")])
    f = fig(320)
    h = s["by_hour"]
    f.add_bar(x=h.index, y=h.kwh, name="Plant load", marker_color="#CAD7C6", hovertemplate="%{x}:00: %{y:.0f} kWh<extra>Load</extra>")
    f.add_scatter(x=h.index, y=h.sun, name="Solar", line=dict(color=LIME, width=3), hovertemplate="%{x}:00: %{y:.0f} kWh<extra>Solar</extra>")
    f.update_xaxes(dtick=3, ticksuffix=":00")
    f.update_yaxes(title="kWh per hour, average day")
    plot(f, "solar")
    if s["made"]:
        st.caption(f"{1 - s['used'] / s['made']:.0%} of the solar power is not used, mostly on Sundays. It is given no value here.")
    st.subheader("Switching from an oil furnace to an induction heater")
    st.write("The demo plant already heats with electricity. Many forging units still burn oil, so this shows what they would gain.")
    c = st.columns(3)
    t = c[0].number_input("Tonnes per year", 50, 20000, 1000, 50)
    oil = c[1].number_input("Oil price (₹ per kg)", 20.0, 150.0, 55.0, 1.0, help="Assumption. Replace with your own price.")
    kgoe = c[2].number_input("Oil furnace energy (kg oil equivalent per tonne)", 50.0, 500.0, 185.0, 5.0, help="BEE forging sector average for oil-fired furnaces: 0.185 toe per tonne.")
    # 1 kgoe = 41.868 MJ; residual fuel oil: 40.4 MJ/kg and 77.4 kg CO2/GJ (IPCC 2006 defaults)
    co_oil = kgoe * 41.868 / 1000 * 77.4 * t / 1000
    co_el = fm.BEE_PUNE_IBH * t / 1000 * cfg["grid_factor"]
    inr_oil, inr_el = kgoe * 41.868 / 40.4 * oil * t, fm.BEE_PUNE_IBH * t * BASE["rate"]
    show('<div class="u-table"><table><tr><th>Per year</th><th>Oil furnace</th><th>Induction heater</th><th>Change</th></tr>'
         f'<tr><td>Carbon</td><td>{co_oil:,.0f} t CO₂</td><td>{co_el:,.0f} t CO₂</td><td>{co_el / co_oil - 1:+.0%}</td></tr>'
         f'<tr><td>Energy cost</td><td>{lakh(inr_oil)}</td><td>{lakh(inr_el)}</td><td>{inr_el / inr_oil - 1:+.0%}</td></tr></table></div>')
    st.caption(f"Uses BEE averages: {kgoe:.0f} kg oil equivalent per tonne for oil, {fm.BEE_PUNE_IBH} kWh per tonne for induction (Pune). The price of a new heater is not included.")
    next_page("rollout", "what it costs and how it scales")


def rollout_page():
    head("Rollout plan", "What one factory pays, how fast it earns that back, and what happens at scale.")
    st.subheader("One factory")
    c = st.columns(3)
    cfg["kit"] = c[0].number_input("Metering kit (₹)", 50000, 1000000, int(cfg["kit"]), 10000)
    cfg["install"] = c[1].number_input("Installation (₹)", 0, 500000, int(cfg["install"]), 5000)
    cfg["sub"] = sub = c[2].number_input("Subscription (₹ per month)", 0, 50000, int(cfg["sub"]), 500)
    store.save_settings(WS, cfg)
    iv = invest()
    up, save, net, pay = iv["up"], iv["save"], iv["net"], iv["pay"]
    cards([("Paid on day one", lakh(up), "Kit and installation", ""),
           ("Saving per month", lakh(save), YEAR["basis"], "good"),
           ("Kept after subscription", f"₹{net:,.0f}", "Per month", "good" if net > 0 else "bad"),
           ("Money back in", f"{pay:.1f} months" if pay else "Not reached", "Upfront cost ÷ monthly amount kept", "")])
    m = np.arange(0, 37)
    f = fig(320)
    y = -up + net * m
    f.add_bar(x=m, y=y / 1e5, marker_color=np.where(y < 0, LIME, GREEN), hovertemplate="Month %{x}: ₹%{y:.1f} lakh<extra></extra>")
    f.update_xaxes(title="Months after installation", dtick=6)
    f.update_yaxes(title="Total money gained (₹ lakh)")
    plot(f, "cash")
    st.caption("Assumes savings start in month one and stay level. The Savings page uses these same costs.")
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.subheader("Pay with a loan")
        rate = st.slider("Loan interest (% per year)", 0.0, 20.0, 11.0, .5, help="Assumption")
        n = st.select_slider("Loan length (months)", [12, 18, 24, 36], 24)
        i = rate / 1200
        emi = up / n if i == 0 else up * i / (1 - (1 + i) ** -n)
        st.metric("Monthly loan payment", f"₹{emi:,.0f}")
        st.write(f"**{'The savings cover the loan and the subscription.' if net > emi else 'The savings do not cover the loan and the subscription.'}** "
                 f"Left over each month: ₹{net - emi:,.0f}.")
    with c2:
        st.subheader("Many factories")
        plants = st.slider("Factories using UrjaOS", 10, 2000, 700, 10)
        hit = st.slider("Share of the demo saving they reach (%)", 20, 100, 60, 5, help="Real plants vary, so the default is cautious.") / 100
        show('<div class="u-table"><table>'
             f'<tr><td>Saved by factories</td><td><b>₹{plants * hit * YEAR["inr"] / 1e7:,.0f} crore a year</b></td></tr>'
             f'<tr><td>Carbon avoided</td><td><b>{plants * hit * YEAR["co2"]:,.0f} t CO₂ a year</b></td></tr>'
             f'<tr><td>UrjaOS subscription income</td><td><b>₹{plants * sub * 12 / 1e7:,.1f} crore a year</b></td></tr></table></div>')
    st.subheader("How it reaches factories")
    show('<div class="u-grid u-three">' + "".join(
        f'<div class="u-card"><div class="l">{a}</div><b style="font-size:1.05rem">{b}</b><div class="d">{t}</div></div>' for a, b, t in [
            ("Step 1: pilot, 12 months", "5 plants first, 40 as the year 1 target, near Pune", "Grow from 5 to 40 only if 4 of the 5 cut energy per tonne by at least 10%. Go to step 2 only if 70% of year 1 plants do."),
            ("Step 2: grow", "More suppliers through OEM buyers", "Go ahead only if payback stays under 12 months and under 10% of plants leave."),
            ("Step 3: scale", "Other industries", "Foundries, textiles, ceramics and food plants, using the same meters and rules.")]) + "</div>")
    next_page("how", "see how it is built")


def how_page():
    head("How it works", "From the machine to the buyer's report. Green parts are built in this prototype. Yellow-green parts are designed, not built.")
    cols = [("1. Factory floor", "Collect", [("Clip-on power meters", 0), ("Shift output and rejects", 0), ("Electricity bill and tariff", 1)]),
            ("2. Edge box", "Send", [("Reads meters every 15 minutes", 0), ("Keeps data if internet drops", 0), ("Sends over 4G", 0)]),
            ("3. UrjaOS engine", "Think", [("One 15-minute data table", 1), ("Waste and health rules", 1), ("Batch schedule search", 1), ("Savings model (regression)", 1)]),
            ("4. App", "Act", [("Dashboards for managers", 1), ("Accept or reject fixes", 1), ("Decision history", 1)]),
            ("5. Outside", "Prove", [("Carbon passport for buyers", 1), ("Savings report for lenders", 1), ("ERP connection", 0)])]
    show('<div class="u-flow">' + "".join(
        f'<div class="u-col"><div class="h">{a}</div><div class="s">{b}</div>' + "".join(
            f'<div class="{"built" if ok else "plan"}">{x}</div>' for x, ok in items) + "</div>" for a, b, items in cols) + "</div>")
    show('<span class="u-tag g">Built and working here</span> <span class="u-tag a">Designed for the pilot</span>')
    st.write("In this prototype a simulated factory takes the place of the meters and the edge box. A real plant's meter file can be uploaded under **Use your own data**.")
    st.subheader("What it is built with")
    st.markdown("""
| Part | Tool |
| --- | --- |
| App and hosting | Python, Streamlit, Streamlit Community Cloud |
| Data and calculations | pandas, NumPy |
| Savings model | Linear regression on tonnes and working days |
| Schedule | Search with limits on machines, delivery times and power |
| Charts and reports | Plotly, ReportLab |
| Decision history | SQLite |
| Planned hardware | Modbus RS-485 meters, clip-on current sensors, 4G edge gateway |
""")
    st.subheader("How it answers the challenge")
    st.markdown("""
| The challenge asks for | Where to see it |
| --- | --- |
| Less energy per unit, same output and quality | Savings & Performance |
| Live view of energy and equipment health | Plant Control Tower, Machine Intelligence |
| Off-peak scheduling | Smart Optimiser |
| Direct and indirect emissions | Carbon Passport |
| Renewables and fuel switching | Solar and fuel switch |
| Affordable for small factories | Rollout plan |
""")


def upload_tab():
    st.subheader("Upload a meter file")
    st.write("Use a CSV with three columns: **timestamp**, **machine** and **kwh** (energy used in each interval). "
             "Dates like 01/09/2026 are read as 1 September.")
    w = DF[(DF.period == "Baseline") & (DF.date < fm.BASE_START + pd.Timedelta(days=14))]
    sample = w[["ts", "machine", "kwh"]].rename(columns={"ts": "timestamp"}).round(3).to_csv(index=False)
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    up = c1.file_uploader("Meter file (CSV)", type="csv")
    c2.download_button("Get a sample file", sample, "UrjaOS_sample_meter_file.csv", "text/csv", width="stretch")
    if up is None:
        return
    try:
        x = pd.read_csv(up, sep=None, engine="python", encoding="utf-8-sig", dtype=str)
        x.columns = [str(k).strip().lower() for k in x.columns]
        miss = {"timestamp", "machine", "kwh"} - set(x.columns)
        if miss:
            st.error(f"Missing column: {', '.join(sorted(miss))}.")
            return
        x["ts"], style = fm.read_times(x.timestamp)
        x["kwh"] = fm.read_numbers(x.kwh)
        n = len(x)
        x = x.dropna(subset=["ts", "machine", "kwh"])
        x = x[x.kwh >= 0].sort_values("ts")
        x["machine"] = x.machine.astype(str).str.strip()
        x = x.drop_duplicates(["ts", "machine"])
        step = x.groupby("machine").ts.diff().dt.total_seconds().median() / 3600
        if x.empty or not step > 0:
            st.error("No usable rows found. Check the dates and numbers.")
            return
    except Exception:
        st.error("This file could not be read. Please check that it is a CSV in the sample format.")
        return
    x["kw"] = x.kwh / step
    if x.kw.max() > 1000:
        st.warning("Check the unit. At least one machine shows more than 1,000 kW, which is very high for a small plant. "
                   "The kwh column must hold energy in kWh, not Wh or kW. The figures below use the file as it is.")
    x["state"] = fm.classify(x)
    x["cost"] = x.kwh * fm.tariff_by_hour(cfg)[x.ts.dt.hour.to_numpy()]
    idle = x[x.state == "Idle"]
    cards([("Energy", f"{x.kwh.sum():,.0f} kWh", f"{x.ts.min():%d %b %Y} to {x.ts.max():%d %b %Y}", ""),
           ("Energy cost", lakh(x.cost.sum()), "At the prices in Data and settings", ""),
           ("Used while idle", f"{idle.kwh.sum() / x.kwh.sum():.0%}" if x.kwh.sum() else "0%", f"{lakh(idle.cost.sum())} worth checking", "bad" if len(idle) else ""),
           ("Used in peak hours", f"{x[fm.is_peak(x.ts.dt.hour)].kwh.sum() / x.kwh.sum():.0%}" if x.kwh.sum() else "0%", "6–10 am and 6–10 pm", "")])
    g = x.pivot_table(index="machine", columns="state", values="kwh", aggfunc="sum", fill_value=0)
    g = g.loc[g.sum(axis=1).sort_values().index]
    f = fig(120 + 42 * len(g), barmode="stack")
    for k, col in (("Running", GREEN), ("Idle", LIME), ("Off", "#CAD7C6")):
        if k in g:
            f.add_bar(y=g.index, x=g[k], name=k, orientation="h", marker_color=col, hovertemplate="%{y}: %{x:,.0f} kWh<extra>" + k + "</extra>")
    f.update_xaxes(title="kWh")
    plot(f, "upload")
    span = x.groupby("machine").ts.agg(["min", "max", "nunique"])
    want = int(((span["max"] - span["min"]).dt.total_seconds() / 3600 / step).round().sum() + len(span))
    have = int(span["nunique"].sum())
    st.markdown("**Data quality**")
    cards([("Coverage", f"{min(1, have / want):.1%}", f"{have:,} of {want:,} readings expected", ""), ("Missing readings", f"{max(0, want - have):,}", "Left empty, not estimated", ""),
           ("Rows not used", f"{n - len(x):,}", "Blank, unreadable, repeated or below zero", ""), ("Last reading", f"{x.ts.max():%d %b %Y}", f"{x.ts.max():%H:%M}, every {step * 60:.0f} minutes", "")])
    st.caption(f"{len(x):,} of {n:,} rows used. Dates were read as {style}. Idle means power between 5% and 30% of a machine's own high load, so check it on the floor before acting. The file is not saved.")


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
    head("Real meter check", "A simple idle check on real machines, using three months of meter data from a German electronics factory.")
    st.info("Real data, but not from India and not from a forging plant. It shows that the meter rules work on real machines. None of the demo savings come from it.")
    try:
        d = load_hipe()
    except Exception as e:
        st.error(f"Could not load the HIPE file: {e}")
        return
    main = d[d.machine == "MainTerminal"]
    mach = d[(d.machine != "MainTerminal") & d.observed].copy()
    mach["state"] = fm.classify(mach)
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
    f.add_bar(y=t.index, x=t.kwh - t.idle, orientation="h", name="Running or off", marker_color=GREEN, hovertemplate="%{y}: %{x:,.0f} kWh<extra></extra>")
    f.add_bar(y=t.index, x=t.idle, orientation="h", name="On but idle", marker_color=LIME, hovertemplate="%{y}: %{x:,.0f} kWh idle<extra></extra>")
    f.update_xaxes(title="kWh in three months", showgrid=True, gridcolor="#E3EDDF")
    plot(f, "hipe")
    m = st.selectbox("See one machine's average day", list(t.index[::-1]))
    x = mach[mach.machine == m]
    x = x.assign(h=x.ts.dt.hour, day=np.where(x.ts.dt.dayofweek >= 5, "Weekend", "Weekday")).groupby(["day", "h"]).kw.mean()
    f = fig(300)
    for k, c in (("Weekday", GREEN), ("Weekend", LIME)):
        if k in x.index.get_level_values(0):
            f.add_scatter(x=x[k].index, y=x[k].to_numpy(), name=k, line=dict(color=c, width=2.5))
    f.update_yaxes(title="Average kW", rangemode="tozero")
    f.update_xaxes(dtick=3, ticksuffix=":00")
    plot(f, "hipe_day")
    st.subheader("Data quality")
    q = d.groupby("machine").agg(n=("observed", "size"), ok=("observed", "sum"), last=("ts", "max"))
    q["miss"], q["neg"] = q.n - q.ok, d[d.observed & (d.kw < 0)].groupby("machine").size().reindex(q.index).fillna(0).astype(int)
    q = pd.DataFrame({"Meter": q.index, "Readings expected": q.n, "Readings present": q.ok, "Missing": q["miss"], "Coverage (%)": (q.ok / q.n * 100).round(2),
                      "Estimated": 0, "Below zero": q.neg, "Last reading": q["last"].dt.strftime("%d %b %Y %H:%M")})
    st.dataframe(q, hide_index=True, width="stretch")
    st.caption("Missing readings are left empty and never estimated. Readings below zero are kept in the file and counted as zero energy.")
    st.caption("Idle here means switched on but below 30% of the machine's own high load. This is a screening rule, not proof of waste. "
               "Source: HIPE dataset, Karlsruhe Institute of Technology, CC BY 4.0. It is not Indian forging data.")


def own_data_page():
    head("Use your own data", "Upload a meter file or type in any factory's figures. Works for forging, textiles, ceramics, plastics and more.")
    u, a, b, c = st.tabs(["Meter file", "Factory KPIs", "Before and after", "Carbon calculator"])
    with u:
        upload_tab()
    with a:
        factory_kpis.render_factory_kpis()
    with b:
        savings_module.render_savings_module()
    with c:
        carbon_passport.render_carbon_passport()


def about_page():
    head("Data and settings", "What is real, what is simulated, and the numbers you can change.")
    st.caption("Sources last checked: 29 December 2026.")
    kind = {"Real": "g", "Simulated": "a", "Assumed": "r"}
    rows = [
        ("Demo factory: machines, output, rejects", "Simulated", "Built in this app", "Sep to Nov 2026"),
        ("The 30 days after the fixes", "Simulated", "Effect of each fix is assumed, then measured by the savings model", "Nov 2026"),
        ("Real meter check", "Real", '<a href="https://www.energystatusdata.kit.edu/hipe.php">HIPE dataset v1.0.1, KIT Germany (CC BY 4.0)</a>', "Oct to Dec 2017"),
        ("Grid factor, 0.675 t CO₂ per MWh", "Real", '<a href="https://cea.nic.in/api/cdm-report-version/view-pdf/en/82">CEA CO₂ Baseline Database v22.0, August 2026</a>', "FY 2025-26"),
        ("Power price, ₹7.50, +25% peak, −5% night", "Real", "Tamil Nadu High Tension industry (HT I) rate, TNERC. Demand charge and electricity tax are not included", "FY 2026-27"),
        ("Furnace averages: 497 and 330 kWh/t; oil 185 kg oil equivalent/t", "Real", '<a href="https://beeindia.gov.in/sites/default/files/Forging_Sector_Energy_Mapping_Report.pdf">BEE Forging Sector Energy Mapping</a>', "2021"),
        ("Machine targets", "Assumed", "Set for this demo plant", "2026"),
        ("Diesel: 120 litres a month, 2.68 kg CO₂e per litre", "Assumed", "Common approximate factor", "Not dated"),
        ("Solar price and yield, oil price, loan rate", "Assumed", "Change them on their pages", "2026"),
        ("Kit, installation and subscription prices", "Assumed", "UrjaOS price plan", "2026")]
    show('<div class="u-table"><table><tr><th>Item</th><th>Type</th><th>Source</th><th>Period</th></tr>' + "".join(
        f'<tr><td>{a}</td><td><span class="u-tag {kind[b]}">{b}</span></td><td>{c}</td><td>{d}</td></tr>' for a, b, c, d in rows) + "</table></div>")
    st.write("If you change a setting below, the app uses your value and not the source shown here. UrjaOS gives advice only. It does not control machines.")
    st.subheader("Change the settings")
    with st.form("settings_form"):
        c = st.columns(3)
        new = {"base_rate": c[0].number_input("Power price (₹/kWh)", 1.0, 20.0, cfg["base_rate"], .25),
               "peak_pct": c[1].number_input("Peak-hour extra (%)", 0.0, 100.0, cfg["peak_pct"], 5.0),
               "night_pct": c[2].number_input("Night discount (%)", 0.0, 50.0, cfg["night_pct"], 5.0),
               "grid_factor": c[0].number_input("Grid factor (t CO₂/MWh)", .05, 1.5, cfg["grid_factor"], .001, format="%.3f"),
               "diesel_l_month": c[1].number_input("Diesel per month (litres)", 0.0, 5000.0, cfg["diesel_l_month"], 10.0),
               "diesel_factor": c[2].number_input("Diesel factor (kg CO₂e/litre)", .5, 5.0, cfg["diesel_factor"], .01)}
        if st.form_submit_button("Save settings", type="primary"):
            cfg.update(new)
            store.save_settings(WS, cfg)
            st.rerun()


# ---------------------------------------------------------------- navigation
def pg(fn, title, icon, path=None):
    return st.Page(fn, title=title, icon=f":material/{icon}:", url_path=path, default=path is None)


P = {"tower": pg(control_tower, "Plant Control Tower", "dashboard"),
     "machine": pg(machine_page, "Machine Intelligence", "precision_manufacturing", "machines"),
     "optimiser": pg(optimiser_page, "Smart Optimiser", "schedule", "optimiser"),
     "action": pg(action_page, "Action Centre", "task_alt", "actions"),
     "savings": pg(savings_page, "Savings & Performance", "savings", "savings"),
     "passport": pg(passport_page, "Carbon Passport", "eco", "passport"),
     "clean": pg(clean_page, "Solar and fuel switch", "solar_power", "clean-energy"),
     "rollout": pg(rollout_page, "Rollout plan", "rocket_launch", "rollout"),
     "how": pg(how_page, "How it works", "account_tree", "how-it-works"),
     "hipe": pg(hipe_page, "Real meter check", "electric_meter", "real-meters"),
     "own": pg(own_data_page, "Use your own data", "upload_file", "your-numbers"),
     "data": pg(about_page, "Data and settings", "tune", "data")}
st.logo(str(Path(__file__).parent / "logo_29th_Dec.svg"), size="large")
nav = st.navigation({"Demo factory": [P[k] for k in ("tower", "machine", "optimiser", "action", "savings", "passport")],
                     "Plan ahead": [P[k] for k in ("clean", "rollout")],
                     "Behind the demo": [P[k] for k in ("how", "hipe", "own", "data")]}, expanded=True)
with st.sidebar:
    st.write(f"{len(accepted)} of {len(fm.ACTIONS)} fixes accepted")
    if st.button("Restart the demo", icon=":material/restart_alt:", width="stretch"):
        store.reset(WS)
        st.session_state["cfg"] = dict(fm.DEFAULTS)
        st.rerun()
st.query_params["ws"] = WS
if accepted or decisions or cfg != fm.DEFAULTS:
    st.sidebar.caption("Your decisions and settings are saved in this page's link.")
nav.run()
st.caption("Demo factory data is simulated. Real meter data: HIPE, KIT, CC BY 4.0.")
