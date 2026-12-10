"""Storage versus the 5-year average, and seasonality.

The EIA releases each weekly storage number on the Thursday after the week
ends (week ending Friday -> released 6 days later). `release_date` models
that, so a backtest never uses a number before it was public.
"""

import numpy as np
import pandas as pd

RELEASE_LAG_DAYS = 6


def add_five_year_stats(storage):
    """Add the same-date stats of the previous 5 years (as the EIA computes them).

    For each week, the stocks on the same calendar date 1..5 years earlier are
    interpolated between the surrounding weekly reports; avg5/min5/max5 come
    from those 5 values. avg5_change is the 5-year average change over the
    same 7 days.
    """
    s = storage.copy()
    days = s["week_ending"].values.astype("datetime64[D]").astype(np.int64)
    total = s["total_bcf"].to_numpy(dtype=float)

    def at(dates):
        x = dates.values.astype("datetime64[D]").astype(np.int64)
        v = np.interp(x, days, total)
        return np.where((x >= days[0]) & (x <= days[-1]), v, np.nan)

    past = np.array([at(s["week_ending"] - pd.DateOffset(years=k)) for k in range(1, 6)])
    past_prev = np.array([at(s["week_ending"] - pd.DateOffset(years=k) - pd.Timedelta(days=7))
                          for k in range(1, 6)])
    s["avg5_bcf"] = past.mean(axis=0)
    s["min5_bcf"] = past.min(axis=0)
    s["max5_bcf"] = past.max(axis=0)
    s["avg5_change_bcf"] = (past - past_prev).mean(axis=0)
    s["vs_avg5_pct"] = 100 * (s["total_bcf"] / s["avg5_bcf"] - 1)
    s["change_surprise_bcf"] = s["change_bcf"] - s["avg5_change_bcf"]  # >0 = more gas than usual
    s["release_date"] = s["week_ending"] + pd.Timedelta(days=RELEASE_LAG_DAYS)
    return s


def storage_on_price_dates(prices, storage):
    """Latest *released* storage row for each price date (no look-ahead)."""
    cols = ["release_date", "week_ending", "total_bcf", "vs_avg5_pct", "change_bcf",
            "avg5_change_bcf", "change_surprise_bcf"]
    left = pd.DataFrame({"date": pd.to_datetime(prices.index).astype("datetime64[ns]")})
    right = storage[cols].copy()
    right["release_date"] = right["release_date"].astype("datetime64[ns]")
    merged = pd.merge_asof(left.sort_values("date"), right.sort_values("release_date"),
                           left_on="date", right_on="release_date", direction="backward")
    merged.index = prices.index  # prices are date-sorted, so rows line up
    return merged.drop(columns="date")


def monthly_seasonality(prices, years=10):
    """Average and share-of-up-years of each calendar month's return, last `years` years."""
    close = prices["Close"]
    close = close[close.index >= close.index.max() - pd.DateOffset(years=years)]
    monthly = close.resample("ME").last().pct_change().dropna() * 100
    frame = pd.DataFrame({"ret": monthly, "month": monthly.index.month})
    out = frame.groupby("month")["ret"].agg(avg_pct="mean", up_share=lambda r: (r > 0).mean(),
                                            years="count")
    return out.reindex(range(1, 13))


def month_bias_series(prices, years=10):
    """For each date, that month's average return in the previous `years` years (no look-ahead)."""
    monthly = prices["Close"].resample("ME").last().pct_change() * 100
    frame = pd.DataFrame({"ret": monthly, "month": monthly.index.month, "year": monthly.index.year})
    per_month = {}
    for y, m in {(d.year, d.month) for d in prices.index}:
        past = frame[(frame["month"] == m) & (frame["year"] < y)
                     & (frame["year"] >= y - years)]["ret"].dropna()
        per_month[(y, m)] = past.mean() if len(past) >= 3 else float("nan")
    return pd.Series([per_month[(d.year, d.month)] for d in prices.index], index=prices.index)
