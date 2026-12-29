"""Independent checks of the UrjaOS numbers. Run: python test_calculations_29th_Dec.py

Recomputes the headline figures from the raw 15-minute rows with separate code.
"""
import math

import factory_model_29th_Dec as fm

ALL = ("A1", "A2", "A3", "A4")
cfg = dict(fm.DEFAULTS)


def price_at(h):
    p = 7.50
    if 6 <= h < 10 or 18 <= h < 22:
        return p * 1.25
    return p * 0.95 if h >= 22 or h < 5 else p


def check(name, got, want, tol=1e-6):
    ok = math.isclose(got, want, rel_tol=tol, abs_tol=1e-6)
    print(("PASS " if ok else "FAIL ") + f"{name}: {got:,.3f} vs {want:,.3f}")
    assert ok, name


df = fm.price(fm.simulate(ALL), cfg)
ver = fm.verify(df)
L = fm.ledger(df, ver, cfg)
b, a = df[df.period == "Baseline"], df[df.period == "After"]
B, A = L["before"], L["after"]

cost_b = sum(k * price_at(h) for k, h in zip(b.kwh, b.hour))
cost_a = sum(k * price_at(h) for k, h in zip(a.kwh, a.hour))
yr = 365 / 60
check("Yearly energy before", B["kwh"], b.kwh.sum() * yr)
check("Yearly cost before", B["cost"], cost_b * yr)
check("Energy per tonne before", B["sec"], b.kwh.sum() / b.tonnes.sum())
check("Yearly energy after", A["kwh"], B["kwh"] * (1 - ver["pct"]))
check("Average price after", A["rate"], cost_a / a.kwh.sum())
check("Saving = cost before - cost after", L["inr"], B["cost"] - A["cost"])
check("Saving = less energy + cheaper hours", L["inr"], L["inr_less"] + L["inr_cheaper"])
check("Carbon saved = energy saved x grid factor", L["co2"], L["kwh"] * 0.675 / 1000)
check("Diesel carbon a year", B["s1"], 120 * 12 * 2.68 / 1000)
check("Same output before and after", A["tonnes"], B["tonnes"])
check("Daily output equal (tonnes)", a[a.working].groupby("date").tonnes.sum().mean(), b[b.working].groupby("date").tonnes.sum().mean(), 1e-3)
check("Normalised saving vs raw kWh per tonne (within 0.5%)", A["sec"], a.kwh.sum() / a.tonnes.sum(), 5e-3)
for name, s in (("before", B), ("after", A)):
    parts = fm.cost_per_part(s)
    good_kg = s["good"] * 1000
    total = sum(parts[n]["inr"] * good_kg * p["share"] / p["kg"] for n, p in fm.PARTS.items())
    check(f"Part costs add up to the full bill ({name})", total, s["cost"])
    carbon = sum(s["co2_kg"] * p["kg"] * good_kg * p["share"] / p["kg"] / 1000 for p in fm.PARTS.values())
    check(f"Part carbon adds up to total carbon ({name})", carbon, s["co2"])
none = fm.price(fm.simulate(()), cfg)
v0 = fm.verify(none)
assert abs(v0["pct"]) < 0.01, "No fixes must show almost no saving"
print(f"PASS With no fixes accepted the measured saving is {v0['pct']:+.1%}, close to zero")
print(f"\nHeadline: {B['sec']:.0f} to {A['sec']:.0f} kWh/t, Rs {L['inr'] / 1e5:.1f} lakh, {L['co2']:.0f} t CO2, bill Rs {B['cost'] / 1e5:.1f} lakh")
