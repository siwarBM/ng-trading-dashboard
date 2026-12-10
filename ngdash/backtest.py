"""Test the signal on history: what would following it have done?

Rules: at each day's close, read the bias. BULLISH -> hold long next day,
BEARISH -> hold short (or stay flat if shorts are off), WAIT -> flat.
The position decided at close t earns the return from t to t+1, so the
backtest never uses information from the future. A cost (in % of price) is
charged every time the position changes.

Caveat: NG=F is a continuous front-month series. When the contract rolls each
month the price can jump, and that jump is not a real gain or loss. Results
are a guide, not a promise.
"""

import numpy as np
import pandas as pd

from .signal import THRESHOLD, score


def run(df, group="all", threshold=THRESHOLD, allow_short=True, cost_pct=0.05, start=None):
    """df from signal.compute_components. Returns (daily frame, summary dict, trades frame)."""
    d = pd.DataFrame(index=df.index)
    d["close"] = df["Close"]
    d["score"] = score(df, group)
    d["ret"] = d["close"].pct_change().fillna(0)
    pos = np.where(d["score"] >= threshold, 1, np.where(d["score"] <= -threshold,
                                                        -1 if allow_short else 0, 0))
    d["pos"] = pd.Series(pos, index=d.index).where(d["score"].notna(), 0)
    if start is not None:
        d = d[d.index >= pd.Timestamp(start)]
    held = d["pos"].shift(1).fillna(0)  # decided yesterday, held today
    changes = d["pos"].diff().abs().fillna(d["pos"].abs())
    d["strategy_ret"] = held * d["ret"] - changes * cost_pct / 100
    d["equity"] = (1 + d["strategy_ret"]).cumprod()
    d["buy_hold"] = (1 + d["ret"]).cumprod()
    trades = _trades(d)
    return d, _summary(d, trades), trades


def _trades(d):
    rows, cur, start, entry = [], 0, None, None
    for date, p, c in zip(d.index, d["pos"], d["close"]):
        if p != cur:
            if cur != 0:
                rows.append({"side": "LONG" if cur > 0 else "SHORT", "entry_date": start,
                             "exit_date": date, "entry": entry, "exit": c,
                             "return_pct": round(100 * cur * (c / entry - 1), 2)})
            cur, start, entry = p, date, c
    return pd.DataFrame(rows)


def _max_drawdown(equity):
    return float((equity / equity.cummax() - 1).min())


def _summary(d, trades):
    years = max((d.index[-1] - d.index[0]).days / 365.25, 1e-9)
    eq, bh = d["equity"].iloc[-1], d["buy_hold"].iloc[-1]
    return {
        "period": "%s to %s" % (d.index[0].date(), d.index[-1].date()),
        "strategy_total_pct": round(100 * float(eq - 1), 1),
        "strategy_cagr_pct": round(100 * float(eq ** (1 / years) - 1), 1),
        "strategy_max_dd_pct": round(100 * _max_drawdown(d["equity"]), 1),
        "buy_hold_total_pct": round(100 * float(bh - 1), 1),
        "buy_hold_max_dd_pct": round(100 * _max_drawdown(d["buy_hold"]), 1),
        "trades": int(len(trades)),
        "win_rate_pct": round(100 * float((trades["return_pct"] > 0).mean()), 1) if len(trades) else None,
        "time_in_market_pct": round(100 * float((d["pos"] != 0).mean()), 1),
    }
