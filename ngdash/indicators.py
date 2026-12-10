"""Technical indicators on a daily OHLC frame. Each uses only past and current bars."""

import pandas as pd


def sma(s, n):
    return s.rolling(n, min_periods=n).mean()


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def rsi(close, n=14):
    """Wilder's RSI, 0-100. Above 70 = overbought, below 30 = oversold."""
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0).where(gain.notna())


def macd(close, fast=12, slow=26, signal=9):
    """(macd line, signal line, histogram)."""
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def atr(df, n=14):
    """Average True Range: the typical daily move, in price units."""
    prev = df["Close"].shift(1)
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - prev).abs(),
                    (df["Low"] - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def add_indicators(df):
    """Copy of df with SMA50/200, RSI14, MACD, ATR14 and 20-day high/low."""
    out = df.copy()
    c = out["Close"]
    out["sma50"], out["sma200"] = sma(c, 50), sma(c, 200)
    out["rsi14"] = rsi(c)
    out["macd"], out["macd_signal"], out["macd_hist"] = macd(c)
    out["atr14"] = atr(out)
    out["high20"] = out["High"].rolling(20, min_periods=20).max()
    out["low20"] = out["Low"].rolling(20, min_periods=20).min()
    return out
