"""UrjaOS demo factory: one shared 15-minute data model used by every module.

The factory is SIMULATED. Machine power comes from a physical schedule (heating,
holding, idling, leaks) and production comes from running hours, so specific
energy consumption (SEC) is an outcome of the model and not an input.
"""
import numpy as np
import pandas as pd

MODEL_VERSION = "2026-12-29.4"  # change this whenever the simulation changes
BASE_START = pd.Timestamp("2026-09-01")
BASE_DAYS, AFTER_DAYS = 60, 30
AFTER_START = BASE_START + pd.Timedelta(days=BASE_DAYS)
SLOTS = 96
FURNACE = "Furnace 1"
MACHINES = [FURNACE, "Forging press", "Heat-treatment furnace",
            "CNC cell", "Air compressor", "Shot blast"]
IDLERS = ["Forging press", "CNC cell", "Shot blast"]

# Design targets for this plant (kWh per tonne)
TARGET_SEC = {FURNACE: 430, "Forging press": 83, "Heat-treatment furnace": 90,
              "CNC cell": 46, "Air compressor": 50, "Shot blast": 28}
PLANT_TARGET = sum(TARGET_SEC.values())
BEE_PUNE_IBH, BEE_BEST_IBH = 497, 330  # BEE forging sector report, 2021

PARTS = {"Component A": {"kg": 5.9, "share": 0.45},
         "Component B": {"kg": 9.4, "share": 0.55}}

DEFAULTS = {"base_rate": 7.50, "peak_pct": 25.0, "night_pct": 5.0,
            "grid_factor": 0.675, "kit": 200000, "install": 50000, "sub": 10000,
            "diesel_l_month": 120.0, "diesel_factor": 2.68}

ACTIONS = {
    "A1": {"title": "Merge small furnace batches", "machine": FURNACE,
           "module": "Smart Optimiser", "owner": "Furnace supervisor",
           "why": "Furnace 1 is kept hot and empty between many small batches.",
           "do": "Run two long batches a day instead of eight or more short ones."},
    "A2": {"title": "Switch off machines that sit idle", "machine": "Press, CNC, shot blast",
           "module": "Machine Intelligence", "owner": "Shift in-charge",
           "why": "The press, CNC cell and shot blast keep drawing power between runs.",
           "do": "Power down any machine that is idle for more than 15 minutes."},
    "A3": {"title": "Repair compressed-air leaks", "machine": "Air compressor",
           "module": "Machine Intelligence", "owner": "Maintenance",
           "why": "The compressor draws steady power at night and on Sundays, when nothing is made.",
           "do": "Tag and fix leaks on the main air line, then re-check the night load."},
    "A4": {"title": "Move furnace runs out of peak hours", "machine": FURNACE,
           "module": "Smart Optimiser", "owner": "Production planner",
           "why": "Half of the furnace heating falls in peak-price hours.",
           "do": "Start the first batch at 08:30 instead of 06:00."},
}


def tariff_by_hour(cfg):
    r = np.full(24, cfg["base_rate"], float)
    for h in (6, 7, 8, 9, 18, 19, 20, 21):
        r[h] *= 1 + cfg["peak_pct"] / 100
    for h in (22, 23, 0, 1, 2, 3, 4):
        r[h] *= 1 - cfg["night_pct"] / 100
    return r


def is_peak(hour):
    return ((hour >= 6) & (hour < 10)) | ((hour >= 18) & (hour < 22))


def _spread(n_run, n_batches, start, end):
    """Boolean day mask with n_run slots split into batches across a window."""
    mask = np.zeros(SLOTS, bool)
    n_batches = max(1, min(n_batches, n_run))
    sizes = np.full(n_batches, n_run // n_batches)
    sizes[: n_run % n_batches] += 1
    gaps = max(0, (end - start) - n_run)
    gap = gaps / max(1, n_batches - 1) if n_batches > 1 else 0
    pos = float(start)
    for s in sizes:
        a = int(round(pos))
        mask[a:min(a + s, SLOTS)] = True
        pos += s + gap
    return mask


def simulate(accepted=()):
    """90 days of 15-minute data. Accepted actions only change days 61 to 90."""
    accepted = set(accepted)
    rng = np.random.default_rng(42)
    total = BASE_DAYS + AFTER_DAYS
    tonnes_day = rng.normal(3.2, 0.32, total).clip(2.3, 4.0)
    rejects = rng.normal(0.035, 0.006, total).clip(0.015, 0.06)
    # Same average output and rejects before and after, so the comparison is like for like
    wd = np.array([(BASE_START + pd.Timedelta(days=i)).dayofweek != 6 for i in range(total)])
    b, a = wd & (np.arange(total) < BASE_DAYS), wd & (np.arange(total) >= BASE_DAYS)
    tonnes_day[a] += tonnes_day[b].mean() - tonnes_day[a].mean()
    rejects[a] += np.average(rejects[b], weights=tonnes_day[b]) - np.average(rejects[a], weights=tonnes_day[a])
    noise = rng.normal(1, 0.03, (total, len(MACHINES), SLOTS))
    poor = np.zeros(total, bool)
    poor[[9, 23, 37, 51, 65, 79]] = True  # days with very fragmented batching
    frames = []
    for d in range(total):
        day = BASE_START + pd.Timedelta(days=d)
        after = d >= BASE_DAYS
        act = accepted if after else set()
        work = day.dayofweek != 6
        kw = np.zeros((len(MACHINES), SLOTS))
        state = np.full((len(MACHINES), SLOTS), "Off", dtype=object)
        ton = np.zeros(SLOTS)
        if work:
            T = tonnes_day[d]
            n = int(round(T / 0.4 * 4))
            if "A1" in act:
                start = 34 if "A4" in act else 24
                end, batches = start + n + 11, 2
            else:
                start = 34 if "A4" in act else 24
                end, batches = start + 64, 8
                if poor[d]:
                    end, batches = 96, 12
                end = min(end, 96)
            heat = _spread(n, batches, start, end)
            on = np.zeros(SLOTS, bool)
            on[start:end] = True
            eff = 425 if (poor[d] and "A1" not in act) else 398
            kw[0, heat] = eff * T / heat.sum() * 4
            kw[0, on & ~heat] = 36
            state[0, heat], state[0, on & ~heat] = "Running", "Idle"
            ton[heat] = T / heat.sum()
            # Downstream machines work from a buffer through the two shifts
            idle_kw = {1: 9.6, 3: 4.8, 5: 1.6}
            run_sec = {1: 71, 3: 40, 5: 26}
            for m, sec in run_sec.items():
                run = _spread(n, 6, 24, 88)
                win = np.zeros(SLOTS, bool)
                win[24:88] = True
                kw[m, run] = sec * T / run.sum() * 4
                kw[m, win & ~run] = idle_kw[m] * (0.5 if "A2" in act else 1)
                state[m, run], state[m, win & ~run] = "Running", "Idle"
            ht = np.zeros(SLOTS, bool)
            ht[36:76] = True
            kw[2, ht] = 90 * T / ht.sum() * 4
            state[2, ht] = "Running"
            comp = np.zeros(SLOTS, bool)
            comp[24:88] = True
            kw[4, comp] = 41 * T / comp.sum() * 4
            state[4, comp] = "Running"
        leak = (2.2 + 0.01 * d) * (0.45 if "A3" in act else 1)  # leaks grow slowly
        kw[4] += leak
        state[4][state[4] == "Off"] = "Idle"
        kw *= noise[d]
        ts = day + pd.to_timedelta(np.arange(SLOTS) * 15, unit="min")
        for m, name in enumerate(MACHINES):
            frames.append(pd.DataFrame({
                "ts": ts, "machine": name, "kwh": kw[m] / 4, "state": state[m],
                "tonnes": ton if m == 0 else 0.0,
                "good_tonnes": ton * (1 - rejects[d]) if m == 0 else 0.0,
                "period": "After" if after else "Baseline", "working": work}))
    df = pd.concat(frames, ignore_index=True)
    df["hour"] = df.ts.dt.hour
    df["date"] = df.ts.dt.normalize()
    return df


def price(df, cfg):
    df = df.copy()
    df["cost"] = df.kwh * tariff_by_hour(cfg)[df.hour.to_numpy()]
    return df


def daily(df):
    g = df.groupby("date").agg(kwh=("kwh", "sum"), cost=("cost", "sum"),
                               tonnes=("tonnes", "sum"), good=("good_tonnes", "sum"),
                               working=("working", "first"), period=("period", "first"))
    g["sec"] = np.where(g.tonnes > 0, g.kwh / g.tonnes.replace(0, np.nan), np.nan)
    return g.reset_index()


def summary(df, period):
    d = df[df.period == period]
    k, t, g, c = d.kwh.sum(), d.tonnes.sum(), d.good_tonnes.sum(), d.cost.sum()
    return {"kwh": k, "tonnes": t, "good": g, "cost": c, "sec": k / t,
            "rate": c / k, "days": d.date.nunique()}


def machine_sec(df, period):
    d = df[df.period == period]
    return (d.groupby("machine").kwh.sum() / d.tonnes.sum()).reindex(MACHINES)


def cost_per_part(s):
    """Energy is shared between parts by weight and charged to good parts only."""
    return {n: {"kwh": s["kwh"] / (s["good"] * 1000) * p["kg"], "inr": s["cost"] / (s["good"] * 1000) * p["kg"]}
            for n, p in PARTS.items()}


def plan_reason(job, start, rates):
    """Plain-language reason for a slot, from the tariff and the batch's own window."""
    d, e, dl = int(job.Duration_h), int(job.Earliest_start_hour), int(job.Deadline_hour)
    cost = lambda s: sum(rates[h] for h in range(s, s + d))
    cheapest = min(cost(s) for s in range(e, dl - d + 1))
    peak = sum(is_peak(h) for h in range(start, start + d))
    if cost(start) > cheapest + 1e-9:
        return "Its cheapest slot would clash with another batch or break the power limit, so this is the best that fits"
    if peak == 0:
        return "Cheapest slot in its window, with no peak-price hours"
    return f"Cheapest slot in its window; {peak} peak hour(s) cannot be avoided"


def annual_tonnes(df):
    s = summary(df, "Baseline")
    return s["tonnes"] / s["days"] * 365


def estimates(df, cfg):
    """Expected yearly saving per action, worked out from baseline data only."""
    b = df[df.period == "Baseline"]
    t, yr = b.tonnes.sum(), 365 / BASE_DAYS
    f = b[b.machine == FURNACE]
    hold = f[f.state == "Idle"]
    a1 = max(0.0, hold.kwh.sum() - 30 * t) * yr
    idle = b[b.machine.isin(IDLERS) & (b.state == "Idle")]
    a2 = idle.kwh.sum() * 0.5 * yr
    c = b[(b.machine == "Air compressor") & (b.state == "Idle")]
    a3 = c.kwh.mean() * SLOTS * 365 * 0.5
    run = f[(f.state == "Running") & is_peak(f.hour)]
    a4 = run.kwh.sum() * yr * 0.33 * cfg["base_rate"] * cfg["peak_pct"] / 100
    avg = lambda x: x.cost.sum() / x.kwh.sum()
    return {"A1": {"kwh": a1, "inr": a1 * avg(hold)}, "A2": {"kwh": a2, "inr": a2 * avg(idle)},
            "A3": {"kwh": a3, "inr": a3 * avg(b[b.machine == "Air compressor"])},
            "A4": {"kwh": 0.0, "inr": a4}}


def severity(inr, bill):
    """Ranked by the yearly cost as a share of the power bill."""
    s = inr / bill
    return "Critical" if s >= .05 else "High" if s >= .02 else "Medium" if s >= .01 else "Low"


def alerts(df, cfg):
    """Transparent if-then rules on baseline data. No black box."""
    b = df[df.period == "Baseline"]
    t, est, out = b.tonnes.sum(), estimates(df, cfg), []
    bill = b.cost.sum() * 365 / BASE_DAYS
    f = b[b.machine == FURNACE]
    fsec = f.kwh.sum() / t
    if fsec > TARGET_SEC[FURNACE] * 1.10:
        dd = f.groupby("date").agg(k=("kwh", "sum"), t=("tonnes", "sum"))
        worst = (dd.k / dd.t.replace(0, np.nan)).max()
        out.append((FURNACE, "Energy per tonne above target", f"{fsec:.0f} kWh/t", f"{TARGET_SEC[FURNACE]} kWh/t",
                    f"{fsec - TARGET_SEC[FURNACE]:.0f} kWh/t", f"The worst day reached {worst:.0f} kWh/t",
                    "energy per tonne is more than 10% above target", "A1"))
    worst_m, share = None, 0
    for m in IDLERS:
        x = b[(b.machine == m) & (b.state != "Off")]
        s = (x.state == "Idle").mean()
        if s > share:
            worst_m, share = m, s
    if share > 0.35:
        out.append(("Press, CNC, shot blast", "Long idle time", f"{share:.0%} of on-time", "35% or less",
                    f"{(share - .35) * 100:.0f} points", "Switched on and drawing power, but making nothing",
                    "idle for more than 35% of switched-on time", "A2"))
    c = b[b.machine == "Air compressor"]
    off = c[c.state == "Idle"].kwh.mean() * 4
    if off > 1.5:
        out.append(("Air compressor", "Power draw with no production", f"{off:.1f} kW", "1.5 kW or less",
                    f"{off - 1.5:.1f} kW", "Steady draw all night and on Sundays, a sign of air leaks",
                    "more than 1.5 kW outside shifts", "A3"))
    r = f[f.state == "Running"]
    pk = r[is_peak(r.hour)].kwh.sum() / r.kwh.sum()
    if pk > 0.40:
        out.append((FURNACE, "Heating in peak-price hours", f"{pk:.0%} of heating", "40% or less",
                    f"{(pk - .40) * 100:.0f} points", f"This share is billed at the +{cfg['peak_pct']:.0f}% rate",
                    "more than 40% of heating in peak hours", "A4"))
    a = pd.DataFrame(out, columns=["machine", "alert", "observed", "target", "gap", "evidence", "rule", "action"])
    a["inr_year"] = [est[k]["inr"] for k in a.action]
    a["severity"] = [severity(x, bill) for x in a.inr_year]
    return a.sort_values("inr_year", ascending=False).reset_index(drop=True)


def verify(df):
    """Fit daily kWh to tonnes and working days on the baseline, then compare."""
    d = daily(df)
    X = np.column_stack([np.ones(len(d)), d.tonnes, d.working.astype(float)])
    b = (d.period == "Baseline").to_numpy()
    coef, *_ = np.linalg.lstsq(X[b], d.kwh[b].to_numpy(), rcond=None)
    d["expected"] = X @ coef
    res = d.kwh[b] - d.expected[b]
    ss = ((d.kwh[b] - d.kwh[b].mean()) ** 2).sum()
    # Fit quality on working days only: Sundays would flatter it
    w = b & d.working.to_numpy()
    rw = d.kwh[w] - d.expected[w]
    ssw = ((d.kwh[w] - d.kwh[w].mean()) ** 2).sum()
    rmse = float(np.sqrt((res ** 2).sum() / (b.sum() - 3)))
    a = d[~b]
    base_rate = d.cost[b].sum() / d.kwh[b].sum()
    saved = a.expected.sum() - a.kwh.sum()
    inr = a.expected.sum() * base_rate - a.cost.sum()
    return {"daily": d, "r2": float(1 - (res ** 2).sum() / ss),
            "r2_work": float(1 - (rw ** 2).sum() / ssw),
            "cv": rmse / d.kwh[b].mean(), "kwh": saved, "expected": a.expected.sum(), "actual": a.kwh.sum(),
            "pct": saved / a.expected.sum(), "margin": 1.96 * rmse * np.sqrt(len(a))}


def ledger(df, ver, cfg):
    """The one set of yearly figures every page uses, at the baseline's yearly output.

    After = baseline energy less the measured saving %, at the measured new price.
    """
    b, a = summary(df, "Baseline"), summary(df, "After")
    yr = 365 / b["days"]
    s1 = cfg["diesel_l_month"] * 12 * cfg["diesel_factor"] / 1000
    out = {}
    for k, kwh, rate in (("before", b["kwh"] * yr, b["rate"]), ("after", b["kwh"] * yr * (1 - ver["pct"]), a["rate"])):
        s2 = kwh * cfg["grid_factor"] / 1000
        out[k] = {"tonnes": b["tonnes"] * yr, "good": b["good"] * yr, "kwh": kwh, "rate": rate, "cost": kwh * rate,
                  "sec": kwh / (b["tonnes"] * yr), "s1": s1, "s2": s2, "co2": s1 + s2,
                  "co2_kg": (s1 + s2) / (b["good"] * yr)}
    x, y = out["before"], out["after"]
    out["kwh"], out["inr"], out["co2"] = x["kwh"] - y["kwh"], x["cost"] - y["cost"], x["co2"] - y["co2"]
    out["pct"] = ver["pct"]
    out["inr_less"], out["inr_cheaper"] = out["kwh"] * x["rate"], y["kwh"] * (x["rate"] - y["rate"])
    return out


def leak_trend(df, limit=3.5):
    """Weekly compressor load with no production, and when it reaches a limit."""
    c = df[(df.machine == "Air compressor") & (df.state == "Idle") & (df.period == "Baseline")]
    d = c.groupby("date").kwh.mean() * 4
    x = (d.index - BASE_START).days.to_numpy()
    slope, icept = np.polyfit(x, d.to_numpy(), 1)
    days = (limit - icept) / slope if slope > 0 else np.inf
    hit = BASE_START + pd.Timedelta(days=float(days)) if days < 730 else None
    return d, slope * 30, hit


def heating_rate(df):
    """Furnace kWh per tonne while heating only, day by day (a wear signal)."""
    r = df[(df.machine == FURNACE) & (df.state == "Running")]
    g = r.groupby("date").agg(k=("kwh", "sum"), t=("tonnes", "sum"))
    return g.k / g.t


def solar(df, cfg, kwp, daily_yield, period):
    """Match rooftop solar to the plant load, 15 minutes at a time."""
    x = df[df.period == period].groupby("ts").agg(kwh=("kwh", "sum")).reset_index()
    h = x.ts.dt.hour + x.ts.dt.minute / 60 + 0.125
    shape = np.sin(np.pi * (h - 6) / 12).where((h > 6) & (h < 18), 0.0)
    x["sun"] = shape / (shape.sum() / x.ts.dt.normalize().nunique()) * kwp * daily_yield
    x["used"] = np.minimum(x.sun, x.kwh)
    rate = tariff_by_hour(cfg)[x.ts.dt.hour.to_numpy()]
    yr = 365 / x.ts.dt.normalize().nunique()
    return {"by_hour": x.assign(h=x.ts.dt.hour).groupby("h")[["kwh", "sun", "used"]].sum() / x.ts.dt.normalize().nunique(),
            "made": x.sun.sum() * yr, "used": x.used.sum() * yr, "load": x.kwh.sum() * yr, "inr": (x.used * rate).sum() * yr}


def classify(x):
    """Off, idle or running from power alone: 5% and 30% of each machine's high load."""
    high = x.groupby("machine").kw.transform(lambda s: s.quantile(.99))
    return np.select([x.kw < .05 * high, x.kw < .30 * high], ["Off", "Idle"], "Running")


def read_times(s):
    """Read dates safely: year-first as written, otherwise day/month/year as used in India.

    Falls back to month/day/year only when that reads more rows. Returns times and the format used.
    """
    t = s.astype(str).str.strip()
    iso = t.str.match(r"^\d{4}[-/]")
    if iso.mean() > .5:
        return pd.to_datetime(t, errors="coerce", format="mixed"), "year-month-day"
    dmy = pd.to_datetime(t, errors="coerce", format="mixed", dayfirst=True)
    mdy = pd.to_datetime(t, errors="coerce", format="mixed", dayfirst=False)
    # pandas quietly swaps day and month when one is impossible, so test the text itself
    first = pd.to_numeric(t.str.extract(r"^(\d{1,2})[-/.]")[0], errors="coerce")
    second = pd.to_numeric(t.str.extract(r"^\d{1,2}[-/.](\d{1,2})[-/.]")[0], errors="coerce")
    if (second > 12).any() and not (first > 12).any():
        return mdy, "month/day/year"
    return dmy, "day/month/year"


def read_numbers(s):
    """Numbers as typed in spreadsheets, such as 1,234.5"""
    return pd.to_numeric(s.astype(str).str.replace(",", "", regex=False).str.strip(), errors="coerce")
