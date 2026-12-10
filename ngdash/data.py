"""Download and cache market data.

Prices   Yahoo Finance (yfinance). NG=F is the continuous front-month NYMEX
         Henry Hub future; UNG is the natural gas ETF.
Storage  EIA Weekly Natural Gas Storage Report (US, Lower 48), the full
         weekly history since 2010 plus the next release date.

Every download is saved under data/ so the app still works offline with the
last copy it fetched.
"""

import io
import os
import re
from datetime import datetime

import pandas as pd
import requests

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
EIA_HISTORY_URL = "https://ir.eia.gov/ngs/ngshistory.xls"
EIA_CURRENT_URL = "https://ir.eia.gov/ngs/wngsr.csv"
TIMEOUT = 30


def _cache(name):
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.path.join(DATA_DIR, name)


def get_prices(symbol="NG=F", period="10y"):
    """Daily OHLCV with a tz-naive DatetimeIndex. Returns (frame, source)."""
    path = _cache("prices_%s.csv" % symbol.replace("=", "_"))
    try:
        import yfinance as yf
        df = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=False)
        if df.empty:
            raise ValueError("empty download")
        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
        df.index.name = "date"
        df = df[~df.index.duplicated(keep="last")].dropna(subset=["Close"])
        df.to_csv(path)
        return df, "live"
    except Exception as exc:  # network down, rate limit, ...
        if os.path.exists(path):
            df = pd.read_csv(path, index_col="date", parse_dates=True)
            return df, "cache (download failed: %s)" % exc
        raise RuntimeError("Could not download %s and no cached copy exists: %s" % (symbol, exc))


def parse_storage_history(raw):
    """EIA ngshistory.xls bytes -> weekly frame: week_ending, total_bcf, change_bcf."""
    sheet = pd.read_excel(io.BytesIO(raw), sheet_name=0, header=None)
    rows = sheet[pd.to_datetime(sheet[0], errors="coerce").notna()]
    df = pd.DataFrame({
        "week_ending": pd.to_datetime(rows[0]).dt.normalize(),
        "total_bcf": pd.to_numeric(rows[9], errors="coerce"),
    }).dropna().sort_values("week_ending").reset_index(drop=True)
    df["change_bcf"] = df["total_bcf"].diff()
    return df


def parse_next_release(text):
    """'Next Release: December 10, 2026' in wngsr.csv -> Timestamp or None."""
    m = re.search(r"Next Release:\s*([A-Za-z]+ \d{1,2}, \d{4})", text)
    return pd.Timestamp(datetime.strptime(m.group(1), "%B %d, %Y")) if m else None


def get_storage():
    """Returns (weekly storage frame, next release date or None, source)."""
    hist_path, cur_path = _cache("eia_storage_history.xls"), _cache("eia_storage_current.csv")
    source = "live"
    try:
        r = requests.get(EIA_HISTORY_URL, timeout=TIMEOUT)
        r.raise_for_status()
        with open(hist_path, "wb") as f:
            f.write(r.content)
    except Exception as exc:
        if not os.path.exists(hist_path):
            raise RuntimeError("Could not download EIA storage data and no cached copy: %s" % exc)
        source = "cache (download failed: %s)" % exc
    with open(hist_path, "rb") as f:
        storage = parse_storage_history(f.read())

    next_release = None
    try:
        r = requests.get(EIA_CURRENT_URL, timeout=TIMEOUT)
        r.raise_for_status()
        text = r.content.decode("utf-8-sig", errors="replace")
        with open(cur_path, "w") as f:
            f.write(text)
    except Exception:
        text = open(cur_path).read() if os.path.exists(cur_path) else ""
    next_release = parse_next_release(text)
    return storage, next_release, source
