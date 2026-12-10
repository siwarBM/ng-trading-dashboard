"""Paper-trading journal kept in data/journal.csv (local only, gitignored)."""

import os

import pandas as pd

from .data import DATA_DIR

PATH = os.path.join(DATA_DIR, "journal.csv")
COLUMNS = ["id", "opened", "instrument", "side", "units", "multiplier", "entry", "stop",
           "target", "reason", "signal_score", "closed", "exit", "pnl", "r_multiple", "lesson"]


def load(path=PATH):
    if not os.path.exists(path):
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_csv(path, parse_dates=["opened", "closed"])


def save(df, path=PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df[COLUMNS].to_csv(path, index=False)


def open_trade(df, **fields):
    row = {c: None for c in COLUMNS}
    row.update(fields)
    row["id"] = int(df["id"].max()) + 1 if len(df) else 1
    new = pd.DataFrame([row], columns=COLUMNS)
    return new if df.empty else pd.concat([df, new], ignore_index=True)


def close_trade(df, trade_id, exit_price, closed, lesson=""):
    df = df.copy()
    i = df.index[df["id"] == trade_id][0]
    r = df.loc[i]
    direction = 1 if r["side"] == "LONG" else -1
    pnl = direction * (exit_price - r["entry"]) * r["units"] * r["multiplier"]
    risk = abs(r["entry"] - r["stop"]) * r["units"] * r["multiplier"]
    df.loc[i, ["closed", "exit", "pnl", "lesson"]] = [pd.Timestamp(closed), exit_price,
                                                      round(pnl, 2), lesson]
    df.loc[i, "r_multiple"] = round(pnl / risk, 2) if risk else None
    return df


def stats(df):
    done = df[df["closed"].notna()]
    if done.empty:
        return None
    pnl = done["pnl"].astype(float)
    return {"closed_trades": len(done), "open_trades": int(df["closed"].isna().sum()),
            "total_pnl": round(pnl.sum(), 2), "win_rate_pct": round(100 * (pnl > 0).mean(), 1),
            "avg_r": round(done["r_multiple"].astype(float).mean(), 2),
            "best": round(pnl.max(), 2), "worst": round(pnl.min(), 2)}
