"""US weather as gas demand: degree days, forecast vs normal (Open-Meteo, free, no key).

Degree days (°F, base 65):
  HDD = max(0, 65 - daily mean)   heating demand (winter)
  CDD = max(0, daily mean - 65)   cooling demand -> power plants burn gas (summer)
  TDD = HDD + CDD                 total weather-driven demand

Cities are weighted roughly by their region's residential/commercial gas use.
The weights are an approximation for learning, not an official index.

Normal for a day = average TDD of the same calendar days (+/-7 days) over the
previous 10 years. It only uses earlier years, so the backtest has no look-ahead.
"""

import os
from datetime import date, timedelta

import numpy as np
import pandas as pd
import requests

from .data import TIMEOUT, _cache

CITIES = {  # name: (lat, lon, weight)
    "Chicago": (41.88, -87.63, 0.18),
    "New York": (40.71, -74.01, 0.18),
    "Detroit": (42.33, -83.05, 0.10),
    "Boston": (42.36, -71.06, 0.08),
    "Philadelphia": (39.95, -75.17, 0.08),
    "Dallas": (32.78, -96.80, 0.07),
    "Houston": (29.76, -95.37, 0.07),
    "Minneapolis": (44.98, -93.27, 0.06),
    "Pittsburgh": (40.44, -80.00, 0.06),
    "Columbus": (39.96, -83.00, 0.06),
    "Atlanta": (33.75, -84.39, 0.06),
}
BASE_F = 65
HISTORY_START = "2014-01-01"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
PARAMS = {"daily": "temperature_2m_mean", "temperature_unit": "fahrenheit",
          "timezone": "America/New_York"}


def _fetch(url, **extra):
    """Daily mean °F per city: DataFrame (index date, one column per city)."""
    params = dict(PARAMS, latitude=",".join(str(c[0]) for c in CITIES.values()),
                  longitude=",".join(str(c[1]) for c in CITIES.values()), **extra)
    r = requests.get(url, params=params, timeout=120)
    r.raise_for_status()
    js = r.json()
    js = js if isinstance(js, list) else [js]
    cols = {}
    for name, loc in zip(CITIES, js):
        cols[name] = pd.Series(loc["daily"]["temperature_2m_mean"],
                               index=pd.to_datetime(loc["daily"]["time"]), dtype=float)
    return pd.DataFrame(cols)


def degree_days(temps):
    """Gas-weighted HDD, CDD and TDD from per-city mean temperatures."""
    w = pd.Series({k: v[2] for k, v in CITIES.items()})
    w = w / w.sum()
    hdd = (BASE_F - temps).clip(lower=0)
    cdd = (temps - BASE_F).clip(lower=0)
    out = pd.DataFrame({"hdd": hdd.mul(w).sum(axis=1, min_count=1),
                        "cdd": cdd.mul(w).sum(axis=1, min_count=1)})
    out["tdd"] = out["hdd"] + out["cdd"]
    out["temp_f"] = temps.mul(w).sum(axis=1, min_count=1)
    return out


def add_normals(dd, years=10, window=7):
    """Add tdd_normal / hdd_normal / cdd_normal: same calendar days, previous `years` years."""
    dd = dd.copy()
    for col in ("tdd", "hdd", "cdd"):
        s = dd[col]
        # smooth each day over +/- window days so one odd year does not dominate
        smooth = s.rolling(2 * window + 1, center=True, min_periods=window).mean()
        frame = pd.DataFrame({"v": smooth, "year": dd.index.year,
                              "doy": np.minimum(dd.index.dayofyear, 365)})
        table = frame.pivot_table(index="year", columns="doy", values="v")
        # normal for year Y = mean of years Y-years .. Y-1 (needs at least 5 of them)
        normal = table.shift(1).rolling(years, min_periods=5).mean()
        stacked = normal.stack()
        keys = pd.MultiIndex.from_arrays([frame["year"], frame["doy"]])
        dd[col + "_normal"] = stacked.reindex(keys).to_numpy()
    return dd


def get_weather():
    """Returns (daily frame with observed + forecast degree days and normals, source).

    Columns: hdd, cdd, tdd, temp_f, *_normal, forecast (True for future days).
    History is cached in data/ and re-downloaded at most once a day.
    """
    hist_path = _cache("weather_history.csv")
    today = pd.Timestamp(date.today())
    source = "live"
    fresh = (os.path.exists(hist_path)
             and pd.Timestamp(os.path.getmtime(hist_path), unit="s").normalize() == today)
    if fresh:
        hist = pd.read_csv(hist_path, index_col=0, parse_dates=True)
    else:
        try:
            hist = _fetch(ARCHIVE_URL, start_date=HISTORY_START,
                          end_date=str(date.today() - timedelta(days=6)))
            hist.to_csv(hist_path)
        except Exception as exc:
            if not os.path.exists(hist_path):
                raise RuntimeError("Could not download weather history: %s" % exc)
            hist = pd.read_csv(hist_path, index_col=0, parse_dates=True)
            source = "cache (download failed: %s)" % exc

    try:
        recent = _fetch(FORECAST_URL, past_days=14, forecast_days=16)
    except Exception as exc:
        recent = pd.DataFrame(columns=hist.columns)
        source = "history only (forecast failed: %s)" % exc

    temps = pd.concat([hist, recent])
    temps = temps[~temps.index.duplicated(keep="last")].sort_index()
    dd = add_normals(degree_days(temps))
    dd["forecast"] = dd.index > today
    return dd, source


def summary(dd, today=None):
    """Numbers for the dashboard: last 7 days observed and next 14 days forecast vs normal."""
    today = pd.Timestamp(today or date.today()).normalize()
    past = dd[(dd.index > today - pd.Timedelta(days=7)) & (dd.index <= today)]
    fut = dd[(dd.index > today) & (dd.index <= today + pd.Timedelta(days=14))]
    out = {"days_past": len(past), "days_forecast": len(fut)}
    for key, part in (("past7", past), ("next14", fut)):
        out[key + "_tdd"] = round(float(part["tdd"].sum()), 1)
        out[key + "_normal"] = round(float(part["tdd_normal"].sum()), 1)
        out[key + "_diff"] = round(out[key + "_tdd"] - out[key + "_normal"], 1)
    return out


def components_on_price_dates(prices, dd):
    """Per price date, using only data known that day.

    recent_diff  : last 7 days observed TDD minus normal (backtestable)
    forecast_diff: next 14 days forecast TDD minus normal, only for today
                   (past forecasts are not archived, so history has NaN here)
    """
    obs = dd[~dd["forecast"]]
    # shift 1 day: a day's mean temperature is only known once the day is over
    diff = (obs["tdd"] - obs["tdd_normal"]).rolling(7, min_periods=7).sum().shift(1)
    recent = diff.reindex(pd.to_datetime(prices.index), method="ffill")
    recent.index = prices.index
    forecast = pd.Series(np.nan, index=prices.index)
    s = summary(dd, prices.index[-1])
    if s["days_forecast"] >= 10:
        forecast.iloc[-1] = s["next14_diff"]
    return recent, forecast
