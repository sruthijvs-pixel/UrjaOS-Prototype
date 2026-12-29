"""Shared look: colours, cards, the loop strip and chart defaults."""
import html

import plotly.graph_objects as go
import streamlit as st

NAVY, ORANGE, RUST, TEAL = "#16233A", "#EE6A2C", "#C2491A", "#17806F"
GREY, LINE, SAND = "#66707F", "#E7DFD4", "#F6F1EA"
STEPS = ["Detect", "Diagnose", "Recommend", "Act", "Verify", "Report"]

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;700&family=Poppins:wght@600;700&display=swap');
.stApp p,.stApp li,.stApp label,.stApp input,.stApp textarea,.u{font-family:'DM Sans',sans-serif}
.stApp h1,.stApp h2,.stApp h3{font-family:'Poppins',sans-serif;letter-spacing:-.01em;color:#16233A}
.stApp h1{font-size:2rem;padding:.2rem 0 .1rem}.stApp h2{font-size:1.35rem}.stApp h3{font-size:1.1rem}
.block-container{padding-top:3.4rem;max-width:1240px}
[data-testid="stSidebar"]{background:#16233A}
[data-testid="stSidebar"] *{color:#E9EDF3}
[data-testid="stSidebar"] img,[data-testid="stHeader"] img{height:2.4rem}
[data-testid="stSidebar"] a[aria-current="page"]{background:#2A3B58}
[data-testid="stSidebar"] button{background:#22314C;border-color:#3C4D6B}
.u-sub{color:#66707F;font-size:1.02rem;margin:0 0 1rem;max-width:70ch}
.u-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:.4rem 0 1.1rem}
.u-three{grid-template-columns:repeat(auto-fit,minmax(250px,1fr))}
.u-card{background:#fff;border:1px solid #E7DFD4;border-radius:12px;padding:14px 16px}
.u-card .l{color:#66707F;font-size:.86rem}
.u-card .v{font-family:'Poppins',sans-serif;font-weight:700;font-size:1.6rem;color:#16233A;line-height:1.3;font-variant-numeric:tabular-nums}
.u-card .d{font-size:.86rem;color:#66707F}.u-card .d.good{color:#17806F;font-weight:700}.u-card .d.bad{color:#C2491A;font-weight:700}
.u-hero{background:#16233A;border-radius:16px;padding:22px 26px;margin:.3rem 0 1rem;color:#fff}
.u-hero .k{color:#F7B08D;font-size:.95rem}.u-hero .h{font-family:'Poppins',sans-serif;font-weight:700;font-size:1.75rem;line-height:1.25;margin:.15rem 0 .3rem}
.u-hero .t{color:#CBD4E1;max-width:75ch}
.u-loop{display:flex;flex-wrap:wrap;gap:6px;margin:.2rem 0 1rem}
.u-loop span{flex:1;min-width:92px;text-align:center;padding:7px 6px;border-radius:8px;font-size:.88rem;background:#F6F1EA;color:#66707F}
.u-loop .done{background:#DDEFEA;color:#0F5E51}.u-loop .now{background:#C2491A;color:#fff;font-weight:700}
.u-m{display:flex;justify-content:space-between;align-items:center;gap:8px}
.u-tag{font-size:.78rem;font-weight:700;border-radius:6px;padding:2px 8px;white-space:nowrap}
.u-tag.c{background:#A53A11;color:#fff}.u-tag.r{background:#FBE3D8;color:#A53A11}.u-tag.a{background:#FCF0D2;color:#7A5605}.u-tag.g{background:#DDEFEA;color:#0F5E51}
.u-table{overflow-x:auto;margin:.3rem 0 .8rem}.u-table table{width:100%;border-collapse:collapse;background:#fff}
.u-table th,.u-table td{border:1px solid #E7DFD4;padding:9px 14px;text-align:left;font-variant-numeric:tabular-nums}.u-table th{background:#F6F1EA}
.u-flow{display:flex;gap:18px;flex-wrap:wrap;margin:.4rem 0 .8rem}
.u-col{flex:1;min-width:132px;background:#F6F1EA;border-radius:12px;padding:11px;position:relative}
.u-col:not(:last-child)::after{content:"→";position:absolute;right:-17px;top:44%;color:#C2491A;font-weight:700;font-size:1.2rem}
.u-col .h{font-weight:700}.u-col .s{color:#66707F;font-size:.88rem;margin-bottom:8px}
.u-col .built,.u-col .plan{border-radius:8px;padding:8px 10px;margin-top:8px;font-size:.92rem;line-height:1.35}
.u-col .built{background:#DDEFEA;color:#0F5E51}.u-col .plan{background:#FCF0D2;color:#7A5605}
[data-testid="stMain"] [data-testid="stPageLink"] a{background:#FBE3D8;border-radius:8px;padding:8px 14px;width:fit-content}
.u-ev{display:flex;flex-wrap:wrap;gap:4px 18px;margin:5px 0 3px}
.u-pass{border:2px solid #16233A;border-radius:16px;overflow:hidden;background:#fff;margin:.4rem 0 1rem}
.u-pass .top{background:#16233A;color:#fff;padding:16px 22px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px}
.u-pass .top b{font-family:'Poppins',sans-serif;font-size:1.2rem}
.u-pass .body{padding:16px 22px}
</style>
"""


def esc(x):
    return html.escape(str(x))


def show(markup):
    st.markdown(f'<div class="u">{markup}</div>', unsafe_allow_html=True)


def head(title, sub, step=None):
    st.title(title)
    show(f'<div class="u-sub">{esc(sub)}</div>')
    if step is not None:
        loop(step)


def loop(step):
    cells = "".join(
        f'<span class="{"now" if i == step else "done" if i < step else ""}">{s}</span>'
        for i, s in enumerate(STEPS))
    show(f'<div class="u-loop">{cells}</div>')


def cards(items):
    """items: (label, value, note, tone) where tone is '', 'good' or 'bad'."""
    show('<div class="u-grid">' + "".join(
        f'<div class="u-card"><div class="l">{esc(l)}</div><div class="v">{esc(v)}</div>'
        f'<div class="d {t}">{esc(n)}</div></div>' for l, v, n, t in items) + "</div>")


def hero(kicker, headline, text):
    show(f'<div class="u-hero"><div class="k">{esc(kicker)}</div><div class="h">{esc(headline)}</div>'
         f'<div class="t">{esc(text)}</div></div>')


def lakh(x):
    return f"₹{x / 1e5:.1f} lakh" if abs(x) >= 1e5 else f"₹{x:,.0f}"


def fig(height=340, **kw):
    f = go.Figure()
    f.update_layout(
        height=height, margin=dict(l=8, r=8, t=34, b=8), paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font=dict(family="DM Sans, sans-serif", color=NAVY, size=13),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0), hoverlabel=dict(bgcolor="white"), **kw)
    f.update_xaxes(showgrid=False, linecolor=LINE)
    f.update_yaxes(gridcolor="#EFE8DE", zeroline=False)
    return f


def plot(f, key):
    st.plotly_chart(f, width="stretch", key=key, config={"displayModeBar": False})
