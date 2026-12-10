"""Combine technical and fundamental evidence into one score, with reasons.

Each component gives a value from -1 (bearish) to +1 (bullish). The score is
their weighted average scaled to -100..+100:

    score >= +25  -> BULLISH  (evidence leans towards prices going up)
    score <= -25  -> BEARISH  (evidence leans towards prices going down)
    otherwise     -> WAIT     (mixed evidence: no edge, stay out)

The same function computes the score for every past day (used by the backtest)
and for today (shown on the dashboard), so what you backtest is exactly what
you see.
"""

import numpy as np
import pandas as pd

from .fundamentals import month_bias_series, storage_on_price_dates
from .indicators import add_indicators
from .weather import components_on_price_dates

THRESHOLD = 25

# name: (weight, group, short label)
COMPONENTS = {
    "trend_short": (1.0, "technical", "Price vs 50-day average"),
    "trend_long": (1.0, "technical", "50-day vs 200-day average"),
    "momentum": (0.5, "technical", "MACD momentum"),
    "rsi": (0.5, "technical", "RSI overbought / oversold"),
    "storage_level": (1.5, "fundamental", "Storage vs 5-year average"),
    "storage_surprise": (1.0, "fundamental", "Last weekly change vs normal"),
    "seasonality": (0.5, "fundamental", "Seasonality of this month"),
    "weather_forecast": (1.5, "weather", "Next 14 days weather vs normal"),
    "weather_recent": (0.5, "weather", "Last 7 days weather vs normal"),
}
GROUPS = {"all": None, "technical": "technical", "fundamental": "fundamental",
          "weather": "weather"}


def compute_components(prices, storage, weather=None):
    """Frame indexed like prices: indicator columns, storage columns, comp_* in [-1, 1].

    weather: daily degree-day frame from weather.get_weather(), or None to skip.
    """
    df = add_indicators(prices)
    st = storage_on_price_dates(df, storage)
    df = df.join(st)
    df["month_bias_pct"] = month_bias_series(prices)
    if weather is not None:
        df["wx_recent_diff"], df["wx_forecast_diff"] = components_on_price_dates(df, weather)
    else:
        df["wx_recent_diff"] = df["wx_forecast_diff"] = np.nan

    sign = lambda s: np.sign(s).where(s.notna())  # noqa: E731
    df["comp_trend_short"] = sign(df["Close"] - df["sma50"])
    df["comp_trend_long"] = sign(df["sma50"] - df["sma200"])
    df["comp_momentum"] = sign(df["macd_hist"])
    df["comp_rsi"] = np.select([df["rsi14"] < 30, df["rsi14"] > 70], [1.0, -1.0], 0.0)
    df.loc[df["rsi14"].isna(), "comp_rsi"] = np.nan
    # low storage = less gas than usual = supportive for price
    df["comp_storage_level"] = (-df["vs_avg5_pct"] / 10).clip(-1, 1)
    # injection smaller (or withdrawal bigger) than the 5-year norm = bullish
    df["comp_storage_surprise"] = (-df["change_surprise_bcf"] / 20).clip(-1, 1)
    df["comp_seasonality"] = (df["month_bias_pct"] / 5).clip(-1, 1)
    # colder (winter) or hotter (summer) than normal = more gas burned = bullish
    df["comp_weather_forecast"] = (df["wx_forecast_diff"] / 50).clip(-1, 1)
    df["comp_weather_recent"] = (df["wx_recent_diff"] / 30).clip(-1, 1)
    return df


def score(df, group="all"):
    """Weighted score -100..+100 using the components of `group` that are available."""
    num = pd.Series(0.0, index=df.index)
    den = pd.Series(0.0, index=df.index)
    for name, (w, g, _) in COMPONENTS.items():
        if GROUPS[group] not in (None, g):
            continue
        c = df["comp_" + name]
        num += (w * c).fillna(0)
        den += w * c.notna()
    return (100 * num / den.replace(0, np.nan)).round(1)


def bias(value, threshold=THRESHOLD):
    if pd.isna(value):
        return "WAIT"
    return "BULLISH" if value >= threshold else "BEARISH" if value <= -threshold else "WAIT"


def explain(row):
    """Plain-language reasons for one day's components: list of dicts."""
    out = []

    def add(name, text):
        w, g, label = COMPONENTS[name]
        v = row["comp_" + name]
        out.append({"component": label, "group": g, "weight": w,
                    "value": None if pd.isna(v) else round(float(v), 2), "why": text})

    c, s50, s200 = row["Close"], row["sma50"], row["sma200"]
    add("trend_short", "Not enough history yet." if pd.isna(s50) else
        "Price %.3f is %s its 50-day average %.3f: the short-term trend is %s."
        % (c, "above" if c > s50 else "below", s50, "up" if c > s50 else "down"))
    add("trend_long", "Not enough history yet." if pd.isna(s200) else
        "50-day average is %s the 200-day average (%.3f vs %.3f): the long-term trend is %s."
        % ("above" if s50 > s200 else "below", s50, s200, "up" if s50 > s200 else "down"))
    h = row["macd_hist"]
    add("momentum", "Not enough history yet." if pd.isna(h) else
        "MACD histogram is %s (%.3f): momentum is %s."
        % ("positive" if h > 0 else "negative", h, "building up" if h > 0 else "fading"))
    r = row["rsi14"]
    add("rsi", "Not enough history yet." if pd.isna(r) else
        "RSI is %.0f: %s." % (r, "overbought, the rise may be stretched (caution for buyers)" if r > 70
                              else "oversold, the fall may be stretched (caution for sellers)" if r < 30
                              else "neither overbought nor oversold, no signal"))
    v = row.get("vs_avg5_pct")
    add("storage_level", "No storage data yet." if pd.isna(v) else
        "US storage is %.0f Bcf (week ending %s), %.1f%% %s the 5-year average: %s."
        % (row["total_bcf"], row["week_ending"].strftime("%d %b %Y"), abs(v),
           "below" if v < 0 else "above",
           "less gas than usual supports prices" if v < 0 else "more gas than usual weighs on prices"))
    ch, norm = row.get("change_bcf"), row.get("avg5_change_bcf")
    add("storage_surprise", "No storage data yet." if pd.isna(ch) or pd.isna(norm) else
        "Last week storage changed by %+.0f Bcf; the 5-year norm for that week is %+.0f Bcf: %s. "
        "(The market reacts to the gap with analysts' forecasts, which this free data does not have.)"
        % (ch, norm, "tighter than usual (bullish)" if ch < norm else "looser than usual (bearish)"))
    m = row.get("month_bias_pct")
    add("seasonality", "Not enough history for this month." if pd.isna(m) else
        "Over the past 10 years this calendar month returned %+.1f%% on average." % m)

    def wx_text(diff, days, kind):
        if pd.isna(diff):
            return ("Forecast only exists for today (past forecasts are not archived)."
                    if kind == "forecast" else "No weather data for this date.")
        word = "more" if diff > 0 else "less"
        return ("%s %d days: %.0f degree days %s than normal, i.e. %s heating/cooling demand "
                "than usual (%s)." % ("Forecast for the next" if kind == "forecast" else "The last",
                                      days, abs(diff), word, word,
                                      "bullish" if diff > 0 else "bearish"))
    add("weather_forecast", wx_text(row.get("wx_forecast_diff"), 14, "forecast"))
    add("weather_recent", wx_text(row.get("wx_recent_diff"), 7, "recent"))
    return out
