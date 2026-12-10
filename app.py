"""NG trading dashboard (Streamlit).

Run:  ~/ng-dashboard-env/bin/streamlit run app.py
"""

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ngdash import backtest, data, fundamentals, journal, risk, signal, weather

st.set_page_config(page_title="NG Dashboard", page_icon="🔥", layout="wide")

C_PRICE, C_SMA50, C_SMA200 = "#3b5b92", "#2a9d8f", "#e76f51"
C_AVG, C_BAND, C_NOW = "#8d99ae", "rgba(141,153,174,0.25)", "#3b5b92"
BIAS_STYLE = {"BULLISH": ("🟢", "green"), "BEARISH": ("🔴", "red"), "WAIT": ("⚪", "gray")}


# ------------------------------------------------------------------ data

@st.cache_data(ttl=3600, show_spinner="Downloading prices and EIA storage...")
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

# ------------------------------------------------------------------ sidebar

with st.sidebar:
    st.header("NG Dashboard")
    st.caption("Natural gas (Henry Hub, NYMEX front month NG=F)")
    st.write("Last price date: **%s**" % last_date.date())
    st.write("Prices: %s  \nStorage: %s  \nWeather: %s" % (price_src, storage_src, wx_src))
    if st.button("Refresh data"):
        st.cache_data.clear()
        st.rerun()
    st.divider()
    st.warning("Learning tool, not financial advice. Natural gas is very volatile; "
               "practise with paper trades before using real money.")

tab_today, tab_wx, tab_fund, tab_bt, tab_risk, tab_journal, tab_learn = st.tabs(
    ["Today", "Weather", "Storage & seasons", "Backtest", "Risk calculator", "Paper journal",
     "Learn"])


# ------------------------------------------------------------------ helpers

def price_chart(df, days=365):
    d = df[df.index >= df.index[-1] - pd.Timedelta(days=days)]
    fig = go.Figure()
    fig.add_trace(go.Candlestick(x=d.index, open=d["Open"], high=d["High"], low=d["Low"],
                                 close=d["Close"], name="NG=F",
                                 increasing_line_color="#2a9d8f", decreasing_line_color="#e76f51"))
    fig.add_trace(go.Scatter(x=d.index, y=d["sma50"], name="50-day avg",
                             line=dict(color=C_SMA50, width=2)))
    fig.add_trace(go.Scatter(x=d.index, y=d["sma200"], name="200-day avg",
                             line=dict(color=C_SMA200, width=2)))
    fig.add_trace(go.Scatter(x=d.index, y=d["high20"], name="20-day high",
                             line=dict(color=C_AVG, width=1, dash="dot")))
    fig.add_trace(go.Scatter(x=d.index, y=d["low20"], name="20-day low",
                             line=dict(color=C_AVG, width=1, dash="dot")))
    fig.update_layout(height=460, xaxis_rangeslider_visible=False, hovermode="x unified",
                      yaxis_title="$/MMBtu", margin=dict(l=10, r=10, t=30, b=10),
                      legend=dict(orientation="h", y=1.08))
    return fig


def line_chart(series, title, y_title, hlines=(), height=240):
    fig = go.Figure(go.Scatter(x=series.index, y=series, line=dict(color=C_PRICE, width=2),
                               name=title))
    for y, label in hlines:
        fig.add_hline(y=y, line_dash="dot", line_color=C_AVG, annotation_text=label)
    fig.update_layout(height=height, title=title, yaxis_title=y_title, hovermode="x unified",
                      margin=dict(l=10, r=10, t=40, b=10), showlegend=False)
    return fig


# ------------------------------------------------------------------ Today

with tab_today:
    b = signal.bias(today["score"])
    icon, color = BIAS_STYLE[b]
    prev_close = comp["Close"].iloc[-2]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("NG=F close", "%.3f $/MMBtu" % today["Close"],
              "%+.2f%% today" % (100 * (today["Close"] / prev_close - 1)))
    c2.metric("Signal score (-100..+100)", "%+.0f" % today["score"])
    c3.metric("Typical daily move (ATR 14)", "%.3f" % today["atr14"],
              "%.1f%% of price" % (100 * today["atr14"] / today["Close"]), delta_color="off")
    c4.metric("Next EIA storage report",
              next_release.strftime("%a %d %b") if next_release is not None else "Thursday",
              "10:30 New York time", delta_color="off")

    st.markdown("### %s Bias: :%s[%s]" % (icon, color, b))
    st.caption("BULLISH if score ≥ +%d, BEARISH if ≤ −%d, otherwise WAIT (mixed evidence). "
               "The backtest tab shows how this rule did in the past: read it before trusting it."
               % (signal.THRESHOLD, signal.THRESHOLD))

    reasons = pd.DataFrame(signal.explain(today))
    reasons["reading"] = reasons["value"].apply(
        lambda v: "–" if v is None else "🟢 bullish" if v > 0.1 else "🔴 bearish" if v < -0.1
        else "⚪ neutral")
    st.dataframe(reasons[["group", "component", "reading", "value", "weight", "why"]],
                 hide_index=True, width="stretch",
                 column_config={"why": st.column_config.TextColumn("why", width="large")})

    days = st.radio("Chart range", [90, 180, 365, 730], index=2, horizontal=True,
                    format_func=lambda d: {90: "3 months", 180: "6 months", 365: "1 year",
                                           730: "2 years"}[d])
    st.plotly_chart(price_chart(comp, days), width="stretch")
    recent = comp[comp.index >= last_date - pd.Timedelta(days=days)]
    st.plotly_chart(line_chart(recent["rsi14"], "RSI (14)", "RSI",
                               [(70, "overbought 70"), (30, "oversold 30")]), width="stretch")
    st.plotly_chart(line_chart(recent["score"], "Signal score history", "score",
                               [(signal.THRESHOLD, "bullish"), (-signal.THRESHOLD, "bearish")]),
                    width="stretch")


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
        verdict = ("colder/hotter than normal: more gas demand (bullish)" if ws["next14_diff"] > 10
                   else "milder than normal: less gas demand (bearish)" if ws["next14_diff"] < -10
                   else "close to normal: little weather effect")
        c3.metric("Forecast reading", "🟢 Bullish" if ws["next14_diff"] > 10 else
                  "🔴 Bearish" if ws["next14_diff"] < -10 else "⚪ Neutral",
                  verdict, delta_color="off")

        today_ts = pd.Timestamp(date.today())
        w = wx[wx.index >= today_ts - pd.Timedelta(days=45)].dropna(subset=["tdd"])
        obs, fc = w[~w["forecast"]], w[w["forecast"]]
        fig = go.Figure()
        fig.add_trace(go.Bar(x=obs.index, y=obs["tdd"], name="Observed",
                             marker_color=C_PRICE))
        fig.add_trace(go.Bar(x=fc.index, y=fc["tdd"], name="Forecast",
                             marker_color="rgba(59,91,146,0.45)"))
        fig.add_trace(go.Scatter(x=w.index, y=w["tdd_normal"], name="Normal (10-year)",
                                 line=dict(color=C_SMA200, width=2, dash="dash")))
        fig.add_vline(x=today_ts, line_dash="dot", line_color=C_AVG)
        fig.update_layout(height=380, title="Daily gas-weighted degree days (HDD + CDD)",
                          yaxis_title="degree days", hovermode="x unified", bargap=0.15,
                          margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=1.1))
        st.plotly_chart(fig, width="stretch")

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
              "week ending %s" % last["week_ending"].strftime("%d %b %Y"), delta_color="off")
    c2.metric("vs 5-year average", "%+.1f%%" % last["vs_avg5_pct"],
              "%.0f Bcf avg" % last["avg5_bcf"], delta_color="off")
    c3.metric("Last weekly change", "%+.0f Bcf" % last["change_bcf"],
              "5-yr norm %+.0f Bcf" % last["avg5_change_bcf"], delta_color="off")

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
                      margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=1.1))
    st.plotly_chart(fig, width="stretch")
    st.caption("Storage fills from April to October (injections) and empties from November "
               "to March (withdrawals). Below the grey band = unusually tight = supportive for "
               "prices; above it = unusually loose.")

    seas = fundamentals.monthly_seasonality(prices)
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    fig = go.Figure(go.Bar(
        x=names, y=seas["avg_pct"],
        marker_color=["#2a9d8f" if v > 0 else "#e76f51" for v in seas["avg_pct"].fillna(0)],
        customdata=seas[["up_share", "years"]].to_numpy(),
        hovertemplate="%{x}: %{y:.1f}% avg<br>up in %{customdata[0]:.0%} of %{customdata[1]} years"
                      "<extra></extra>"))
    fig.update_layout(height=320, title="Average return by calendar month (last 10 years)",
                      yaxis_title="%", margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(fig, width="stretch")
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
                "%+.1f%%/yr" % summary["strategy_cagr_pct"], delta_color="off")
    m[1].metric("Buy & hold total", "%+.1f%%" % summary["buy_hold_total_pct"])
    m[2].metric("Worst drop (strategy)", "%.1f%%" % summary["strategy_max_dd_pct"],
                "buy & hold %.1f%%" % summary["buy_hold_max_dd_pct"], delta_color="off")
    m[3].metric("Trades / win rate", "%d / %s" % (summary["trades"], "%.0f%%" % summary["win_rate_pct"]
                                                 if summary["win_rate_pct"] is not None else "–"))
    m[4].metric("Time in market", "%.0f%%" % summary["time_in_market_pct"])

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=daily.index, y=daily["equity"], name="Following the signal",
                             line=dict(color=C_PRICE, width=2)))
    fig.add_trace(go.Scatter(x=daily.index, y=daily["buy_hold"], name="Buy & hold",
                             line=dict(color=C_AVG, width=2, dash="dash")))
    fig.update_layout(height=380, title="Growth of $1 (%s)" % summary["period"],
                      yaxis_title="$", hovermode="x unified", margin=dict(l=10, r=10, t=40, b=10),
                      legend=dict(orientation="h", y=1.1))
    st.plotly_chart(fig, width="stretch")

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
                "costs at most a small, fixed share of your account.")
    c1, c2 = st.columns(2)
    instrument = c1.selectbox("Instrument", list(risk.INSTRUMENTS))
    spec = risk.INSTRUMENTS[instrument]
    if spec["price_symbol"] == "UNG":
        ung = load_ung()
        ref_price = float(ung["Close"].iloc[-1]) if ung is not None else 15.0
        ref_atr = (float((ung["High"] - ung["Low"]).tail(14).mean()) if ung is not None
                   else ref_price * 0.04)
    else:
        ref_price, ref_atr = float(today["Close"]), float(today["atr14"])
    if spec["multiplier"] is None:
        multiplier = c2.number_input("Value of a 1.00 price move per unit (from your broker)",
                                     min_value=0.01, value=1.0, step=1.0, key="cfd_mult")
    else:
        multiplier = spec["multiplier"]
        c2.write("A 1.00 move is worth **$%s** per %s." % (format(multiplier, ","), spec["unit"]))

    c1, c2, c3 = st.columns(3)
    account = c1.number_input("Account size ($)", min_value=100.0, value=10_000.0, step=500.0,
                              key="acct")
    risk_pct = c2.slider("Risk per trade (%)", 0.25, 3.0, 1.0, 0.25, key="risk_pct")
    side = c3.radio("Direction", ["LONG", "SHORT"], horizontal=True, key="side")

    c1, c2, c3 = st.columns(3)
    entry = c1.number_input("Entry price", min_value=0.001, value=round(ref_price, 3),
                            step=0.01, format="%.3f", key="entry_%s" % instrument)
    stop = c2.number_input("Stop-loss price (suggested: 2 × ATR away)", min_value=0.001,
                           value=risk.atr_stop(entry, ref_atr, side), step=0.01, format="%.3f",
                           key="stop_%s_%s" % (instrument, side))
    default_target = entry + 2 * abs(entry - stop) * (1 if side == "LONG" else -1)
    target = c3.number_input("Take-profit price (suggested: 2 × the risk)", min_value=0.001,
                             value=round(max(default_target, 0.001), 3), step=0.01, format="%.3f",
                             key="target_%s_%s" % (instrument, side))
    try:
        r = risk.position_size(account, risk_pct, entry, stop, multiplier, target)
        if r["side"] != side:
            st.warning("Your stop is on the wrong side for a %s trade: a %s stop goes %s the entry."
                       % (side, side, "below" if side == "LONG" else "above"))
        else:
            m = st.columns(4)
            m[0].metric("Size", "%d %s%s" % (r["units"], spec["unit"], "s" if r["units"] != 1 else ""))
            m[1].metric("Loss if stopped", "$%s" % format(r["actual_risk"], ",.2f"),
                        "max allowed $%s" % format(r["risk_money"], ",.2f"), delta_color="off")
            m[2].metric("Gain at target", "$%s" % format(r.get("potential_gain", 0), ",.2f"),
                        "reward/risk %.1f" % r.get("reward_risk", 0), delta_color="off")
            m[3].metric("Position value", "$%s" % format(r["position_value"], ",.0f"),
                        "stop %.1f%% away" % r["stop_distance_pct"], delta_color="off")
            if r["units"] == 0:
                st.error("Even 1 %s would risk $%s, more than your limit. This instrument is too "
                         "big for this account and risk level: choose a smaller one (UNG, CFD) "
                         "or a wider budget." % (spec["unit"], format(r["loss_per_unit"], ",.2f")))
            if r["position_value"] > account:
                st.info("Position value is larger than the account: this needs leverage "
                        "(margin). Leverage makes losses grow just as fast as gains.")
    except ValueError as exc:
        st.warning(str(exc))
    st.caption("Today's ATR (typical daily move) for this instrument: %.3f. A stop closer than "
               "about 1 ATR is usually hit by normal noise." % ref_atr)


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
