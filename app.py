"""NG Desk: natural gas trading dashboard (Streamlit).

Run:  ~/ng-dashboard-env/bin/streamlit run app.py
"""

import html
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ngdash import (backtest, data, decision, fundamentals, indicators, journal, plain, risk,
                    signal, weather)

st.set_page_config(page_title="NG Desk", page_icon="🔥", layout="wide")

# Design tokens (same values as .streamlit/config.toml). Layout: a decision strip on top,
# KPI tiles, then tabs of evidence; dark "trading desk" palette, mono numerals.
TOKENS = {
    "bg": "#0b1220", "panel": "#131c2e", "line": "#22304a", "text": "#e7ecf4",
    "muted": "#8a97ad", "accent": "#5b9cff", "good": "#2fbf71", "bad": "#ef5a5a",
    "warn": "#f2b84b", "accent2": "#b48cff",
}
GOOD, BAD, WARN, MUTED, ACCENT = (TOKENS[k] for k in ("good", "bad", "warn", "muted", "accent"))
C_PRICE, C_SMA50, C_SMA200 = ACCENT, "#41c7c7", TOKENS["warn"]
C_AVG, C_BAND, C_NOW = MUTED, "rgba(138,151,173,0.18)", ACCENT

st.markdown("""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp button, .stApp td, .stApp th,
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {
  font-family: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
}
.block-container { padding-top: 3.2rem; max-width: 1500px; }
[data-testid="stMetric"] { background: %(panel)s; border: 1px solid %(line)s; border-radius: 8px;
  padding: .7rem .9rem; height: 100%%; }
[data-testid="stMetricValue"] { font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums; font-size: 1.55rem; }
[data-testid="stMetricLabel"] p { color: %(muted)s; text-transform: uppercase;
  letter-spacing: .06em; font-size: .72rem; }
.stTabs [data-baseweb="tab-list"] { gap: .25rem; border-bottom: 1px solid %(line)s; }
.stTabs [data-baseweb="tab"] { padding: .5rem .9rem; }
.desk-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: .4rem 1.2rem;
  margin-bottom: .9rem; }
.desk-head .brand { font-size: 1.5rem; font-weight: 700; letter-spacing: -.01em; }
.desk-head .brand span { color: %(accent)s; }
.desk-head .meta { color: %(muted)s; font-size: .85rem; }
.desk-head .px { font-family: "IBM Plex Mono", monospace; font-size: 1.05rem; }
.decision { background: %(panel)s; border: 1px solid %(line)s; border-left: 6px solid var(--tone);
  border-radius: 8px; padding: 1rem 1.2rem; }
.decision .label { color: %(muted)s; text-transform: uppercase; letter-spacing: .08em;
  font-size: .72rem; }
.decision .verdict { font-size: 1.9rem; font-weight: 700; color: var(--tone); line-height: 1.2; }
.decision .headline { margin: .2rem 0 .8rem; color: %(text)s; }
.checks { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: .5rem; }
.check { display: flex; gap: .6rem; align-items: flex-start; padding: .55rem .7rem;
  border: 1px solid %(line)s; border-radius: 6px; background: %(bg)s; }
.check .ic { flex: none; width: 1.35rem; height: 1.35rem; border-radius: 50%%; display: grid;
  place-items: center; font-size: .8rem; font-weight: 700; color: %(bg)s; margin-top: .1rem; }
.check.pass .ic { background: %(good)s; } .check.fail .ic { background: %(bad)s; }
.check.info .ic { background: %(muted)s; }
.check .nm { font-weight: 600; font-size: .9rem; }
.check .dt { color: %(muted)s; font-size: .8rem; line-height: 1.35; }
.plan { display: flex; flex-wrap: wrap; gap: .4rem 1.4rem; margin-top: .8rem;
  font-family: "IBM Plex Mono", monospace; font-size: .9rem; }
.plan b { color: %(muted)s; font-weight: 500; font-family: "IBM Plex Sans", sans-serif; }
table.evidence { width: 100%%; border-collapse: collapse; font-size: .88rem; }
table.evidence th { text-align: left; color: %(muted)s; font-weight: 500; text-transform: uppercase;
  letter-spacing: .06em; font-size: .7rem; padding: .45rem .5rem; border-bottom: 1px solid %(line)s; }
table.evidence td { padding: .55rem .5rem; border-bottom: 1px solid %(line)s; vertical-align: top; }
table.evidence td.num { font-family: "IBM Plex Mono", monospace; font-variant-numeric: tabular-nums;
  white-space: nowrap; }
.chip { display: inline-block; padding: .08rem .5rem; border-radius: 999px; font-size: .75rem;
  font-weight: 600; white-space: nowrap; border: 1px solid currentColor; }
.chip.good { color: %(good)s; } .chip.bad { color: %(bad)s; } .chip.neutral { color: %(muted)s; }
.grp { color: %(muted)s; font-size: .72rem; text-transform: uppercase; letter-spacing: .06em; }
.simple-head { display: flex; flex-wrap: wrap; gap: .3rem 1rem; align-items: baseline;
  margin-bottom: 1rem; }
.simple-head .brand { font-size: 1.4rem; font-weight: 700; }
.simple-head .brand span { color: %(accent)s; }
.simple-head .meta { color: %(muted)s; }
.answer { display: flex; gap: 1.1rem; background: %(panel)s; border: 1px solid %(line)s;
  border-radius: 10px; padding: 1.2rem 1.4rem; max-width: 60rem; }
.answer .light { flex: none; width: 3.2rem; height: 3.2rem; border-radius: 50%%;
  background: var(--tone); box-shadow: 0 0 22px var(--tone); margin-top: .2rem; }
.answer .say { font-size: 1.9rem; font-weight: 700; line-height: 1.2; }
.answer ul { margin: .6rem 0 .4rem 1.1rem; padding: 0; line-height: 1.55; font-size: 1.02rem; }
.answer .rule { font-weight: 700; margin-top: .3rem; font-size: 1.05rem; }
.answer .next { margin-top: .7rem; color: %(muted)s; }
.answer .next b { color: %(text)s; }
.plan-simple { margin-top: .7rem; max-width: 60rem; padding: .7rem 1rem; border-radius: 8px;
  border: 1px dashed %(good)s; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: .8rem;
  margin: 1.2rem 0 .3rem; }
.card { background: %(panel)s; border: 1px solid %(line)s; border-top: 4px solid var(--tone);
  border-radius: 8px; padding: .8rem 1rem; }
.card .t { color: %(muted)s; font-size: .8rem; text-transform: uppercase; letter-spacing: .06em; }
.card .q { display: inline-grid; place-items: center; width: 1.1rem; height: 1.1rem;
  border-radius: 50%%; border: 1px solid %(muted)s; font-size: .7rem; cursor: help;
  text-transform: none; margin-left: .2rem; }
.card .v { font-size: 1.3rem; font-weight: 700; margin: .25rem 0; }
.card .x { color: %(muted)s; font-size: .9rem; line-height: 1.4; }
.lesson { margin-top: .6rem; padding: .9rem 1.1rem; border-radius: 8px; background: %(panel)s;
  border-left: 4px solid %(warn)s; max-width: 60rem; }
.lesson .t { font-weight: 700; margin-bottom: .2rem; }
@media (max-width: 640px) {
  .answer { flex-direction: column; gap: .6rem; padding: 1rem; }
  .answer .light { width: 2rem; height: 2rem; }
  .answer .say { font-size: 1.5rem; }
}
.section-title { font-size: 1.05rem; font-weight: 600; margin: 1.2rem 0 .4rem; }
</style>
""" % TOKENS, unsafe_allow_html=True)


def style(fig, height=None, title=None):
    """One chart look for the whole app: dark panel, faint grid, mono hover."""
    fig.update_layout(
        template="plotly_dark", paper_bgcolor=TOKENS["panel"], plot_bgcolor=TOKENS["panel"],
        font=dict(family="IBM Plex Sans, sans-serif", color=TOKENS["text"], size=12),
        hoverlabel=dict(font_family="IBM Plex Mono, monospace", bgcolor=TOKENS["bg"]),
    )
    # legend below the plot, so it never collides with the title
    fig.update_layout(legend=dict(orientation="h", y=-0.12, yanchor="top", x=0,
                                  bgcolor="rgba(0,0,0,0)"))
    if fig.layout.margin.l is None:
        fig.update_layout(margin=dict(l=12, r=12, t=48 if (title or fig.layout.title.text) else 16,
                                      b=12))
    fig.update_xaxes(gridcolor=TOKENS["line"], zeroline=False, linecolor=TOKENS["line"])
    fig.update_yaxes(gridcolor=TOKENS["line"], zeroline=False, linecolor=TOKENS["line"])
    if height:
        fig.update_layout(height=height)
    if title:
        fig.update_layout(title=dict(text=title, font=dict(size=14)))
    return fig


def chart(fig):
    st.plotly_chart(style(fig), width="stretch", config={"displayModeBar": False})


# ------------------------------------------------------------------ data

@st.cache_data(ttl=3600, show_spinner="Downloading prices, EIA storage and weather...")
def load_all():
    prices, price_src = data.get_prices("NG=F")
    storage, next_release, storage_src = data.get_storage()
    storage = fundamentals.add_five_year_stats(storage)
    try:
        wx, wx_src = weather.get_weather()
    except RuntimeError as exc:  # the rest of the dashboard still works without weather
        wx, wx_src = None, "unavailable (%s)" % exc
    comp = signal.compute_components(prices, storage, wx)
    return prices, storage, next_release, comp, price_src, storage_src, wx, wx_src


@st.cache_data(ttl=3600, show_spinner=False)
def load_ung():
    try:
        return data.get_prices("UNG", period="1y")[0]
    except RuntimeError:
        return None


try:
    prices, storage, next_release, comp, price_src, storage_src, wx, wx_src = load_all()
except RuntimeError as exc:
    st.error("Could not load data: %s. Check your internet connection and reload." % exc)
    st.stop()

comp["score"] = signal.score(comp)
today = comp.iloc[-1]
last_date = comp.index[-1]

# ------------------------------------------------------------------ sidebar: my setup

with st.sidebar:
    expert = st.toggle("Expert mode", value=False, key="expert",
                       help="Off: one simple answer in plain words. On: every check, chart, "
                            "backtest and tool.")
    with st.expander("My trading setup", expanded=expert):
        st.caption("Used by the decision and the risk calculator.")
        account = st.number_input("Account size ($)", min_value=100.0, value=10_000.0,
                                  step=500.0, key="acct")
        risk_pct = st.slider("Risk per trade (%)", 0.25, 3.0, 1.0, 0.25, key="risk_pct")
        instrument = st.selectbox("Instrument", list(risk.INSTRUMENTS), key="instrument")
        spec = risk.INSTRUMENTS[instrument]
        if spec["multiplier"] is None:
            multiplier = st.number_input("Value of a 1.00 move per unit (from your broker)",
                                         min_value=0.01, value=1.0, step=1.0, key="cfd_mult")
        else:
            multiplier = spec["multiplier"]
    st.divider()
    st.caption("Data — prices: %s · storage: %s · weather: %s" % (price_src, storage_src, wx_src))
    if st.button("Refresh data", width="stretch"):
        st.cache_data.clear()
        st.rerun()
    st.warning("Learning tool, not financial advice. Practise with paper trades first.")

# instrument price and ATR (UNG has its own; futures and CFDs follow NG=F)
if spec["price_symbol"] == "UNG":
    ung = load_ung()
    if ung is not None:
        inst_price = float(ung["Close"].iloc[-1])
        inst_atr = float(indicators.atr(ung).iloc[-1])
    else:
        inst_price, inst_atr = 15.0, 0.6
else:
    inst_price, inst_atr = float(today["Close"]), float(today["atr14"])

ws = weather.summary(wx) if wx is not None else None
dec = decision.evaluate(today, today["score"], date.today(), next_release, account, risk_pct,
                        multiplier, spec["unit"], entry=inst_price, atr=inst_atr)

# ------------------------------------------------------------------ simple view (default)

if not expert:
    light, sentence = plain.answer(dec)
    bullets, rule = plain.reasons(dec, today, date.today(), next_release)
    tone_color = {"green": GOOD, "red": BAD}[light]
    st.markdown(
        '<div class="simple-head"><span class="brand">NG <span>Desk</span></span>'
        '<span class="meta">Natural gas · price %.2f $ · %s</span></div>'
        % (today["Close"], last_date.strftime("%A %d %B")), unsafe_allow_html=True)
    st.markdown(
        '<div class="answer" style="--tone:%s"><div class="light"></div><div>'
        '<div class="say">%s</div><ul>%s</ul><div class="rule">%s</div>'
        '<div class="next">👉 Check again: <b>%s</b></div></div></div>'
        % (tone_color, html.escape(sentence),
           "".join("<li>%s</li>" % html.escape(b) for b in bullets), html.escape(rule),
           html.escape(plain.next_check(dec, date.today(), next_release))),
        unsafe_allow_html=True)
    if dec["side"]:
        st.markdown('<div class="plan-simple">Practice plan: %s at <b>%.2f</b>, exit if wrong at '
                    '<b>%.2f</b>, take profit at <b>%.2f</b>, size <b>%d %s</b> (%s).</div>'
                    % ("buy" if dec["side"] == "LONG" else "sell", dec["entry"], dec["stop"],
                       dec["target"], dec["units"], spec["unit"] + "s", html.escape(instrument)),
                    unsafe_allow_html=True)

    tone_css = {"up": GOOD, "down": BAD, "flat": MUTED}
    st.markdown('<div class="cards">%s</div>' % "".join(
        '<div class="card" style="--tone:%s"><div class="t">%s <span class="q" title="%s">?</span>'
        '</div><div class="v">%s</div><div class="x">%s</div></div>'
        % (tone_css[c["tone"]], html.escape(c["title"]), html.escape(c["help"]),
           html.escape(c["value"]), html.escape(c["text"]))
        for c in plain.cards(today, storage.iloc[-1], date.today())), unsafe_allow_html=True)
    st.caption("Green = pushes the price up · Red = pushes the price down or a warning · "
               "Hover over ? for an explanation.")

    d3 = comp[comp.index >= last_date - pd.Timedelta(days=92)]
    move = 100 * (d3["Close"].iloc[-1] / d3["Close"].iloc[0] - 1)
    fig = go.Figure(go.Scatter(x=d3.index, y=d3["Close"], mode="lines",
                               line=dict(color=GOOD if move >= 0 else BAD, width=3),
                               fill="tozeroy", fillcolor="rgba(91,156,255,.06)",
                               hovertemplate="%{x|%d %b}: %{y:.2f} $<extra></extra>"))
    fig.update_yaxes(range=[d3["Low"].min() * 0.95, d3["High"].max() * 1.03], title="$ per unit")
    fig.update_layout(height=320, showlegend=False,
                      title="Price over the last 3 months: %+.0f%% %s"
                      % (move, "📈" if move >= 0 else "📉"))
    chart(fig)

    st.markdown('<div class="lesson"><div class="t">💡 What I learned today</div>%s</div>'
                % html.escape(plain.lesson(dec, today, date.today(), next_release)),
                unsafe_allow_html=True)
    st.caption("Want the details (all checks, charts, backtest, risk calculator, journal)? "
               "Turn on **Expert mode** in the sidebar.")
    st.stop()


# ------------------------------------------------------------------ header + decision strip

chg = 100 * (today["Close"] / comp["Close"].iloc[-2] - 1)
st.markdown(
    '<div class="desk-head"><div class="brand">NG <span>Desk</span></div>'
    '<div class="px">NG=F %.3f <span style="color:%s">%+.2f%%</span></div>'
    '<div class="meta">Henry Hub natural gas · last close %s · %s</div></div>'
    % (today["Close"], GOOD if chg >= 0 else BAD, chg, last_date.strftime("%a %d %b %Y"),
       html.escape(instrument)), unsafe_allow_html=True)

tone = GOOD if dec["verdict"] == "PAPER LONG" else BAD if dec["verdict"] == "PAPER SHORT" else WARN
icons = {"pass": "✓", "fail": "✕", "info": "i"}
checks_html = "".join(
    '<div class="check %s"><div class="ic">%s</div><div><div class="nm">%d. %s</div>'
    '<div class="dt">%s</div></div></div>'
    % (c["status"], icons[c["status"]], i, html.escape(c["name"]), html.escape(c["detail"]))
    for i, c in enumerate(dec["checks"], 1))
plan_html = ""
if dec["side"]:
    plan_html = ('<div class="plan"><span><b>Entry</b> %.3f</span><span><b>Stop</b> %.3f</span>'
                 '<span><b>Target</b> %.3f</span><span><b>Size</b> %d %s</span></div>'
                 % (dec["entry"], dec["stop"], dec["target"], dec["units"], spec["unit"] + "s"))

col_dec, col_gauge = st.columns([2.6, 1])
with col_dec:
    st.markdown(
        '<div class="decision" style="--tone:%s"><div class="label">Today\'s decision · '
        '%d of 5 checks passed</div><div class="verdict">%s</div><div class="headline">%s</div>'
        '<div class="checks">%s</div>%s</div>'
        % (tone, dec["passed"], dec["verdict"], html.escape(dec["headline"]), checks_html,
           plan_html), unsafe_allow_html=True)
with col_gauge:
    b = signal.bias(today["score"])
    g = go.Figure(go.Indicator(
        mode="gauge+number", value=float(today["score"]),
        number=dict(font=dict(family="IBM Plex Mono, monospace", size=44), valueformat="+.0f"),
        title=dict(text="Signal score · <b>%s</b>" % b, font=dict(size=14)),
        gauge=dict(
            axis=dict(range=[-100, 100], tickvals=[-100, -25, 0, 25, 100],
                      tickcolor=TOKENS["muted"]),
            bar=dict(color=TOKENS["text"], thickness=0.22),
            bgcolor=TOKENS["panel"], borderwidth=0,
            steps=[dict(range=[-100, -signal.THRESHOLD], color="rgba(239,90,90,.35)"),
                   dict(range=[-signal.THRESHOLD, signal.THRESHOLD], color="rgba(138,151,173,.18)"),
                   dict(range=[signal.THRESHOLD, 100], color="rgba(47,191,113,.35)")])))
    g.update_layout(height=250, margin=dict(l=40, r=40, t=50, b=10))
    chart(g)
    st.caption("Bearish ≤ −%d · Wait · Bullish ≥ +%d" % (signal.THRESHOLD, signal.THRESHOLD))

k = st.columns(5)
k[0].metric("NG=F close", "%.3f" % today["Close"], "%+.2f%% today" % chg)
k[1].metric("Daily move (ATR 14)", "%.3f" % today["atr14"],
            "%.1f%% of price" % (100 * today["atr14"] / today["Close"]), delta_color="off", delta_arrow="off")
last_st = storage.iloc[-1]
k[2].metric("Storage vs 5-yr avg", "%+.1f%%" % last_st["vs_avg5_pct"],
            "%.0f Bcf" % last_st["total_bcf"], delta_color="off", delta_arrow="off")
if ws:
    k[3].metric("Weather next 14 days", "%+.0f DD" % ws["next14_diff"],
                "vs normal · %s" % ("colder/hotter" if ws["next14_diff"] > 0 else "milder"),
                delta_color="off", delta_arrow="off")
else:
    k[3].metric("Weather next 14 days", "–", "unavailable", delta_color="off", delta_arrow="off")
k[4].metric("Next EIA report",
            next_release.strftime("%a %d %b") if next_release is not None else "Thursday",
            "10:30 NY time", delta_color="off", delta_arrow="off")

tab_today, tab_wx, tab_fund, tab_bt, tab_risk, tab_journal, tab_learn = st.tabs(
    ["Evidence & chart", "Weather", "Storage & seasons", "Backtest", "Risk calculator",
     "Paper journal", "Learn"])


# ------------------------------------------------------------------ helpers

def price_chart(df, days=365):
    d = df[df.index >= df.index[-1] - pd.Timedelta(days=days)]
    fig = go.Figure()
    fig.add_trace(go.Candlestick(x=d.index, open=d["Open"], high=d["High"], low=d["Low"],
                                 close=d["Close"], name="NG=F",
                                 increasing=dict(line=dict(color=GOOD), fillcolor=GOOD),
                                 decreasing=dict(line=dict(color=BAD), fillcolor=BAD)))
    fig.add_trace(go.Scatter(x=d.index, y=d["sma50"], name="50-day avg",
                             line=dict(color=C_SMA50, width=2)))
    fig.add_trace(go.Scatter(x=d.index, y=d["sma200"], name="200-day avg",
                             line=dict(color=C_SMA200, width=2)))
    fig.add_trace(go.Scatter(x=d.index, y=d["high20"], name="20-day high / low",
                             line=dict(color=C_AVG, width=1, dash="dot"), legendgroup="hl"))
    fig.add_trace(go.Scatter(x=d.index, y=d["low20"], name="20-day low", showlegend=False,
                             line=dict(color=C_AVG, width=1, dash="dot"), legendgroup="hl"))
    fig.update_layout(height=480, xaxis_rangeslider_visible=False, hovermode="x unified",
                      yaxis_title="$/MMBtu")
    return fig


def line_chart(series, title, y_title, hlines=(), height=240):
    fig = go.Figure(go.Scatter(x=series.index, y=series, line=dict(color=C_PRICE, width=2),
                               name=title, fill="tozeroy" if series.min() >= 0 else None,
                               fillcolor="rgba(91,156,255,.08)"))
    for y, label in hlines:
        fig.add_hline(y=y, line_dash="dot", line_color=C_AVG, annotation_text=label,
                      annotation_font_color=MUTED)
    fig.update_layout(height=height, title=title, yaxis_title=y_title, hovermode="x unified",
                      showlegend=False)
    return fig


# ------------------------------------------------------------------ Evidence & chart

with tab_today:
    reasons = signal.explain(today)
    rows = []
    for r in reasons:
        v = r["value"]
        cls, word = (("neutral", "–") if v is None else ("good", "Bullish") if v > 0.1
                     else ("bad", "Bearish") if v < -0.1 else ("neutral", "Neutral"))
        rows.append('<tr><td><div class="grp">%s</div>%s</td><td><span class="chip %s">%s</span>'
                    '</td><td class="num">%s</td><td class="num">%.1f</td><td>%s</td></tr>'
                    % (r["group"], html.escape(r["component"]), cls, word,
                       "–" if v is None else "%+.2f" % v, r["weight"], html.escape(r["why"])))
    st.markdown('<div class="section-title">Why the score is %+.0f</div>' % today["score"],
                unsafe_allow_html=True)
    st.markdown('<div style="overflow-x:auto"><table class="evidence"><thead><tr><th>Evidence</th>'
                '<th>Reading</th><th>Value</th><th>Weight</th><th>Explanation</th></tr></thead>'
                '<tbody>%s</tbody></table></div>' % "".join(rows), unsafe_allow_html=True)
    st.caption("Each piece of evidence scores from −1 (bearish) to +1 (bullish); the score is "
               "their weighted average × 100. The Backtest tab shows how this did in the past.")

    days = st.segmented_control("Chart range", [90, 180, 365, 730], default=365,
                                format_func=lambda d: {90: "3M", 180: "6M", 365: "1Y",
                                                       730: "2Y"}[d], key="range") or 365
    chart(price_chart(comp, days))
    recent = comp[comp.index >= last_date - pd.Timedelta(days=days)]
    c1, c2 = st.columns(2)
    with c1:
        chart(line_chart(recent["rsi14"], "RSI (14)", "RSI",
                         [(70, "overbought 70"), (30, "oversold 30")]))
    with c2:
        chart(line_chart(recent["score"], "Signal score history", "score",
                         [(signal.THRESHOLD, "bullish"), (-signal.THRESHOLD, "bearish")]))


# ------------------------------------------------------------------ Weather

with tab_wx:
    if wx is None:
        st.warning("Weather data is unavailable right now: %s" % wx_src)
    else:
        ws = weather.summary(wx)
        st.markdown("**Weather drives gas demand.** Cold days mean heating; hot days mean air "
                    "conditioning, and power plants burn gas to supply it. *Degree days* measure "
                    "that demand: each degree (°F) a day's mean temperature is below 65 °F counts "
                    "as one heating degree day (HDD), each degree above as one cooling degree day "
                    "(CDD).")
        c1, c2, c3 = st.columns(3)
        c1.metric("Next 14 days: forecast demand", "%.0f degree days" % ws["next14_tdd"],
                  "%+.0f vs normal (%.0f)" % (ws["next14_diff"], ws["next14_normal"]))
        c2.metric("Last 7 days: actual demand", "%.0f degree days" % ws["past7_tdd"],
                  "%+.0f vs normal (%.0f)" % (ws["past7_diff"], ws["past7_normal"]))
        verdict = ("colder/hotter → more demand" if ws["next14_diff"] > 10
                   else "milder → less demand" if ws["next14_diff"] < -10
                   else "close to normal")
        c3.metric("Forecast reading", "🟢 Bullish" if ws["next14_diff"] > 10 else
                  "🔴 Bearish" if ws["next14_diff"] < -10 else "⚪ Neutral",
                  verdict, delta_color="off", delta_arrow="off")

        today_ts = pd.Timestamp(date.today())
        w = wx[wx.index >= today_ts - pd.Timedelta(days=45)].dropna(subset=["tdd"])
        obs, fc = w[~w["forecast"]], w[w["forecast"]]
        fig = go.Figure()
        fig.add_trace(go.Bar(x=obs.index, y=obs["tdd"], name="Observed",
                             marker_color=C_PRICE))
        fig.add_trace(go.Bar(x=fc.index, y=fc["tdd"], name="Forecast",
                             marker_color="rgba(91,156,255,.40)"))
        fig.add_trace(go.Scatter(x=w.index, y=w["tdd_normal"], name="Normal (10-year)",
                                 line=dict(color=C_SMA200, width=2, dash="dash")))
        fig.add_vline(x=today_ts, line_dash="dot", line_color=C_AVG)
        fig.update_layout(height=380, title="Daily gas-weighted degree days (HDD + CDD)",
                          yaxis_title="degree days", hovermode="x unified", bargap=0.15,
                          margin=dict(l=10, r=10, t=40, b=60))
        chart(fig)

        fc_temps = wx[(wx.index > today_ts) & (wx.index <= today_ts + pd.Timedelta(days=14))]
        st.caption("Gas-weighted average of %d US cities (%s). Weights approximate each region's "
                   "gas use and are a learning simplification, not an official index. Forecast "
                   "accuracy drops after about 7 days, so the second week can change a lot. "
                   "Source: Open-Meteo." % (len(weather.CITIES), ", ".join(weather.CITIES)))
        if len(fc_temps):
            st.caption("Forecast gas-weighted mean temperature over the next %d days: %.1f °F."
                       % (len(fc_temps), fc_temps["temp_f"].mean()))


# ------------------------------------------------------------------ Fundamentals

with tab_fund:
    last = storage.iloc[-1]
    c1, c2, c3 = st.columns(3)
    c1.metric("US gas in storage", "%.0f Bcf" % last["total_bcf"],
              "week ending %s" % last["week_ending"].strftime("%d %b %Y"), delta_color="off", delta_arrow="off")
    c2.metric("vs 5-year average", "%+.1f%%" % last["vs_avg5_pct"],
              "%.0f Bcf avg" % last["avg5_bcf"], delta_color="off", delta_arrow="off")
    c3.metric("Last weekly change", "%+.0f Bcf" % last["change_bcf"],
              "5-yr norm %+.0f Bcf" % last["avg5_change_bcf"], delta_color="off", delta_arrow="off")

    s = storage[storage["week_ending"] >= storage["week_ending"].max() - pd.DateOffset(years=2)]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=s["week_ending"], y=s["max5_bcf"], line=dict(width=0),
                             showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=s["week_ending"], y=s["min5_bcf"], line=dict(width=0),
                             fill="tonexty", fillcolor=C_BAND, name="5-year range"))
    fig.add_trace(go.Scatter(x=s["week_ending"], y=s["avg5_bcf"], name="5-year average",
                             line=dict(color=C_AVG, width=2, dash="dash")))
    fig.add_trace(go.Scatter(x=s["week_ending"], y=s["total_bcf"], name="Storage",
                             line=dict(color=C_NOW, width=2.5)))
    fig.update_layout(height=420, title="US natural gas storage (Lower 48), last 2 years",
                      yaxis_title="Bcf", hovermode="x unified",
                      margin=dict(l=10, r=10, t=40, b=60))
    chart(fig)
    st.caption("Storage fills from April to October (injections) and empties from November "
               "to March (withdrawals). Below the grey band = unusually tight = supportive for "
               "prices; above it = unusually loose.")

    seas = fundamentals.monthly_seasonality(prices)
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    fig = go.Figure(go.Bar(
        x=names, y=seas["avg_pct"],
        marker_color=[GOOD if v > 0 else BAD for v in seas["avg_pct"].fillna(0)],
        customdata=seas[["up_share", "years"]].to_numpy(),
        hovertemplate="%{x}: %{y:.1f}% avg<br>up in %{customdata[0]:.0%} of %{customdata[1]} years"
                      "<extra></extra>"))
    fig.update_layout(height=320, title="Average return by calendar month (last 10 years)",
                      yaxis_title="%", margin=dict(l=10, r=10, t=40, b=10))
    chart(fig)
    st.caption("Averages hide big differences between years: check 'up in x% of years' on hover. "
               "Seasonality is a tendency, not a rule.")


# ------------------------------------------------------------------ Backtest

with tab_bt:
    st.markdown("**Would following the signal have made money?** Each day at the close: "
                "BULLISH → hold long the next day, BEARISH → short (or stay out), WAIT → stay out.")
    c1, c2, c3, c4 = st.columns(4)
    group = c1.selectbox("Evidence used", ["all", "technical", "fundamental", "weather"],
                         help="Weather in the backtest uses only the last 7 days' observed "
                              "weather: past 14-day forecasts are not archived.")
    allow_short = c2.toggle("Allow short trades", value=False)
    threshold = c3.slider("Threshold", 5, 75, signal.THRESHOLD, 5)
    start = c4.date_input("Start", date(2018, 1, 1), min_value=comp.index[0].date(),
                          max_value=last_date.date())
    daily, summary, trades = backtest.run(comp, group, threshold, allow_short, start=start)

    m = st.columns(5)
    m[0].metric("Strategy total", "%+.1f%%" % summary["strategy_total_pct"],
                "%+.1f%%/yr" % summary["strategy_cagr_pct"], delta_color="off", delta_arrow="off")
    m[1].metric("Buy & hold total", "%+.1f%%" % summary["buy_hold_total_pct"])
    m[2].metric("Worst drop (strategy)", "%.1f%%" % summary["strategy_max_dd_pct"],
                "buy & hold %.1f%%" % summary["buy_hold_max_dd_pct"], delta_color="off", delta_arrow="off")
    m[3].metric("Trades / win rate", "%d / %s" % (summary["trades"], "%.0f%%" % summary["win_rate_pct"]
                                                 if summary["win_rate_pct"] is not None else "–"))
    m[4].metric("Time in market", "%.0f%%" % summary["time_in_market_pct"])

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=daily.index, y=daily["equity"], name="Following the signal",
                             line=dict(color=C_PRICE, width=2)))
    fig.add_trace(go.Scatter(x=daily.index, y=daily["buy_hold"], name="Buy & hold",
                             line=dict(color=C_AVG, width=2, dash="dash")))
    fig.update_layout(height=380, title="Growth of $1 (%s)" % summary["period"],
                      yaxis_title="$", hovermode="x unified", margin=dict(l=10, r=10, t=40, b=60))
    chart(fig)

    if summary["strategy_total_pct"] < summary["buy_hold_total_pct"]:
        st.error("With these settings the signal did worse than simply holding. A signal that "
                 "sounds logical is not automatically profitable: this is why you test before "
                 "you trade. Use the score as one input to your own analysis, not as an autopilot.")
    else:
        st.success("With these settings the signal beat buy & hold. Before trusting it, check "
                   "other start dates and thresholds: if small changes flip the result, the edge "
                   "is probably luck (overfitting).")
    st.caption("Includes 0.05% cost per position change. NG=F is a continuous front-month "
               "series: monthly contract rolls create price jumps that are not real profits or "
               "losses, so treat results as approximate.")
    if len(trades):
        with st.expander("All %d trades" % len(trades)):
            st.dataframe(trades.sort_values("entry_date", ascending=False), hide_index=True,
                         width="stretch")


# ------------------------------------------------------------------ Risk

with tab_risk:
    st.markdown("**How big can my trade be?** Size every trade so that hitting the stop-loss "
                "costs at most a small, fixed share of your account. Account, risk %% and "
                "instrument come from *My trading setup* in the sidebar (%s, $%s, %.2f%%)."
                % (instrument, format(account, ",.0f"), risk_pct))
    default_side = dec["side"] or "LONG"
    c1, c2, c3, c4 = st.columns(4)
    side = c1.segmented_control("Direction", ["LONG", "SHORT"], default=default_side,
                                key="side") or default_side
    entry = c2.number_input("Entry price", min_value=0.001, value=round(inst_price, 3),
                            step=0.01, format="%.3f", key="entry_%s" % instrument)
    stop = c3.number_input("Stop-loss (2 × ATR away)", min_value=0.001,
                           value=risk.atr_stop(entry, inst_atr, side), step=0.01, format="%.3f",
                           key="stop_%s_%s" % (instrument, side))
    default_target = entry + 2 * abs(entry - stop) * (1 if side == "LONG" else -1)
    target = c4.number_input("Take-profit (2 × the risk)", min_value=0.001,
                             value=round(max(default_target, 0.001), 3), step=0.01, format="%.3f",
                             key="target_%s_%s" % (instrument, side))
    try:
        r = risk.position_size(account, risk_pct, entry, stop, multiplier, target)
        if r["side"] != side:
            st.warning("Your stop is on the wrong side for a %s trade: a %s stop goes %s the entry."
                       % (side, side, "below" if side == "LONG" else "above"))
        else:
            m = st.columns(4)
            m[0].metric("Size", "%d %s%s" % (r["units"], spec["unit"],
                                              "s" if r["units"] != 1 else ""))
            m[1].metric("Loss if stopped", "$%s" % format(r["actual_risk"], ",.2f"),
                        "max allowed $%s" % format(r["risk_money"], ",.2f"), delta_color="off", delta_arrow="off")
            m[2].metric("Gain at target", "$%s" % format(r.get("potential_gain", 0), ",.2f"),
                        "reward/risk %.1f" % r.get("reward_risk", 0), delta_color="off", delta_arrow="off")
            m[3].metric("Position value", "$%s" % format(r["position_value"], ",.0f"),
                        "stop %.1f%% away" % r["stop_distance_pct"], delta_color="off", delta_arrow="off")
            if r["units"] == 0:
                st.error("Even 1 %s would risk $%s, more than your limit. This instrument is too "
                         "big for this account and risk level: choose a smaller one (UNG, CFD) "
                         "or a wider budget." % (spec["unit"], format(r["loss_per_unit"], ",.2f")))
            if r["position_value"] > account:
                st.info("Position value is larger than the account: this needs leverage "
                        "(margin). Leverage makes losses grow just as fast as gains.")
    except ValueError as exc:
        st.warning(str(exc))
    st.caption("A 1.00 price move is worth $%s per %s. Today's ATR (typical daily move) for this "
               "instrument: %.3f; a stop closer than about 1 ATR is usually hit by normal noise."
               % (format(multiplier, ","), spec["unit"], inst_atr))


# ------------------------------------------------------------------ Journal

with tab_journal:
    st.markdown("**Practise with paper trades.** Write down each trade *before* entering it, "
                "with your reason. Close it later and note what you learned. Saved only on this "
                "computer (`data/journal.csv`).")
    jdf = journal.load()
    stt = journal.stats(jdf)
    if stt:
        m = st.columns(5)
        m[0].metric("Closed trades", stt["closed_trades"])
        m[1].metric("Total P&L", "$%s" % format(stt["total_pnl"], ",.2f"))
        m[2].metric("Win rate", "%.0f%%" % stt["win_rate_pct"])
        m[3].metric("Average R", "%+.2f" % stt["avg_r"])
        m[4].metric("Open trades", stt["open_trades"])
        st.caption("R = result divided by the planned risk. +2R means you won twice what you "
                   "risked; −1R means the stop was hit as planned. Worse than −1R means the stop "
                   "was not respected.")

    with st.form("open_trade", clear_on_submit=True):
        st.subheader("New paper trade")
        c1, c2, c3, c4 = st.columns(4)
        j_inst = c1.selectbox("Instrument", list(risk.INSTRUMENTS), key="j_inst")
        j_side = c2.radio("Direction", ["LONG", "SHORT"], horizontal=True, key="j_side")
        j_units = c3.number_input("Units", min_value=1, value=1, key="j_units")
        j_mult = c4.number_input("Value of 1.00 move per unit", min_value=0.01,
                                 value=float(risk.INSTRUMENTS[j_inst]["multiplier"] or 1),
                                 key="j_mult")
        c1, c2, c3 = st.columns(3)
        j_entry = c1.number_input("Entry", min_value=0.001, value=float(round(today["Close"], 3)),
                                  format="%.3f", key="j_entry")
        j_stop = c2.number_input("Stop-loss", min_value=0.001, format="%.3f",
                                 value=float(risk.atr_stop(today["Close"], today["atr14"])),
                                 key="j_stop")
        j_target = c3.number_input("Target", min_value=0.001, format="%.3f",
                                   value=float(round(today["Close"] + 2 * 2 * today["atr14"], 3)),
                                   key="j_target")
        j_reason = st.text_area("Why am I taking this trade?", key="j_reason",
                                placeholder="e.g. Storage 5% below average, price above 50-day "
                                            "average, waiting for Thursday's report is not needed")
        if st.form_submit_button("Save paper trade"):
            wrong = (j_side == "LONG" and j_stop >= j_entry) or (j_side == "SHORT" and j_stop <= j_entry)
            if wrong:
                st.error("Stop-loss must be below the entry for a long and above it for a short.")
            elif not j_reason.strip():
                st.error("Write your reason first: it is the most useful part of the journal.")
            else:
                jdf = journal.open_trade(jdf, opened=pd.Timestamp.now().normalize(),
                                         instrument=j_inst, side=j_side, units=j_units,
                                         multiplier=j_mult, entry=j_entry, stop=j_stop,
                                         target=j_target, reason=j_reason.strip(),
                                         signal_score=float(today["score"]))
                journal.save(jdf)
                st.success("Saved trade #%d." % jdf["id"].max())
                st.rerun()

    open_trades = jdf[jdf["closed"].isna()] if len(jdf) else jdf
    if len(open_trades):
        with st.form("close_trade"):
            st.subheader("Close a paper trade")
            c1, c2, c3 = st.columns(3)
            tid = c1.selectbox("Trade", open_trades["id"].astype(int).tolist(),
                               format_func=lambda i: "#%d %s %s @ %.3f" % (
                                   i, *open_trades.loc[open_trades["id"] == i,
                                                       ["side", "instrument", "entry"]].iloc[0]))
            x_price = c2.number_input("Exit price", min_value=0.001,
                                      value=float(round(today["Close"], 3)), format="%.3f")
            x_date = c3.date_input("Exit date", date.today())
            lesson = st.text_input("What did I learn?")
            if st.form_submit_button("Close trade"):
                jdf = journal.close_trade(jdf, tid, x_price, x_date, lesson)
                journal.save(jdf)
                st.rerun()

    if len(jdf):
        st.subheader("All paper trades")
        st.dataframe(jdf.sort_values("id", ascending=False), hide_index=True, width="stretch")
    else:
        st.info("No paper trades yet. Open your first one above.")


# ------------------------------------------------------------------ Learn

with tab_learn:
    st.markdown("""
### What moves natural gas prices
- **Weather.** Cold winters raise heating demand; hot summers raise power demand for air
  conditioning. Weather forecasts for the next 2 weeks often move prices more than anything else.
- **Storage (EIA report, Thursdays 10:30 New York time).** The US stores gas in summer and uses it
  in winter. Less gas than the 5-year average = tighter market = supportive. The price reacts to
  the difference between the reported number and analysts' forecast, so a big move can happen
  within seconds of the release. Beginners should avoid holding new trades into the report.
- **Season.** Winter contracts usually carry a premium; spring (shoulder season, little heating or
  cooling) is often weak.
- **Supply and exports.** Higher production pushes prices down; more LNG exports push them up.

### Weather and degree days
- **HDD** (heating degree day) = 65 °F minus the day's mean temperature, if positive. A 30 °F day
  = 35 HDD. **CDD** is the same above 65 °F (air-conditioning demand).
- Traders compare the **next 2 weeks' forecast** with normal. A shift colder in the forecast in
  winter often lifts prices before anyone burns the gas: markets trade the forecast, not the
  weather that already happened.
- That's why the backtest's "last 7 days" weather adds little: the market already knew it.

### Ways to trade it
| Instrument | Size | Notes |
|---|---|---|
| UNG (ETF) | 1 share, ~$10–20 | Simplest. No leverage. Loses some value at each monthly roll. |
| BOIL / KOLD | 2× leveraged ETFs | Lose value over time even if prices go sideways. Not for holding. |
| CFD | Broker-defined | Leveraged; easy to lose quickly. Not available in the US. |
| QG / NG futures | 2,500 / 10,000 MMBtu | A 0.10 move = $250 / $1,000 per contract. For experienced traders. |

### Reading this dashboard
- **50/200-day averages:** price above both and the 50 above the 200 = uptrend.
- **RSI:** above 70 = stretched up, below 30 = stretched down. In strong trends it can stay there.
- **MACD histogram:** positive = upward momentum growing.
- **ATR:** the normal daily range. Natural gas often moves 3–5% a day.
- **Score:** a summary of the evidence. The Backtest tab shows it is **not** a money machine on
  its own: use it to structure your thinking, then decide.

### Rules that protect beginners
1. Paper trade for at least 2–3 months; only go live if your journal shows a positive average R.
2. Risk at most 1% of the account per trade, and set the stop-loss before entering.
3. Never move a stop further away. Accept −1R losses: they are the cost of trading.
4. Avoid leveraged products and holding through the Thursday report until you have experience.
5. Write the reason for every trade. Review your journal every week.
""")
