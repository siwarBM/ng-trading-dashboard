"""Position sizing: how big a trade can be so a stop-loss costs at most X % of the account."""

import math

# value of a 1.00 move in price, per unit traded
INSTRUMENTS = {
    "UNG ETF (shares)": {"multiplier": 1, "unit": "share", "price_symbol": "UNG"},
    "NG futures (10,000 MMBtu)": {"multiplier": 10_000, "unit": "contract", "price_symbol": "NG=F"},
    "QG e-mini futures (2,500 MMBtu)": {"multiplier": 2_500, "unit": "contract", "price_symbol": "NG=F"},
    "CFD (set your broker's unit size)": {"multiplier": None, "unit": "unit", "price_symbol": "NG=F"},
}


def position_size(account, risk_pct, entry, stop, multiplier, target=None):
    """Units to trade so that hitting the stop loses at most risk_pct % of account.

    Returns a dict; units is rounded down (never risk more than planned).
    """
    if account <= 0 or risk_pct <= 0 or multiplier <= 0:
        raise ValueError("account, risk % and multiplier must be positive")
    if entry <= 0 or stop <= 0 or entry == stop:
        raise ValueError("entry and stop must be positive and different")
    side = "LONG" if stop < entry else "SHORT"
    risk_money = account * risk_pct / 100
    loss_per_unit = abs(entry - stop) * multiplier
    units = math.floor(risk_money / loss_per_unit + 1e-9)  # 499.999... from float math is 500
    out = {
        "side": side, "risk_money": round(risk_money, 2), "loss_per_unit": round(loss_per_unit, 2),
        "units": units, "actual_risk": round(units * loss_per_unit, 2),
        "position_value": round(units * entry * multiplier, 2),
        "stop_distance_pct": round(100 * abs(entry - stop) / entry, 2),
    }
    if target:
        if (side == "LONG" and target <= entry) or (side == "SHORT" and target >= entry):
            raise ValueError("target must be above entry for a long and below it for a short")
        out["reward_risk"] = round(abs(target - entry) / abs(entry - stop), 2)
        out["potential_gain"] = round(units * abs(target - entry) * multiplier, 2)
    return out


def atr_stop(entry, atr, side="LONG", k=2.0):
    """Stop k ATRs away: outside the normal daily noise."""
    return round(entry - k * atr if side == "LONG" else entry + k * atr, 3)
