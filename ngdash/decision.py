"""Turn today's evidence into a decision checklist: trade candidate or no trade.

Checks (all of 1-5 must pass before a *paper* trade):
  1 Clear bias          score is BULLISH or BEARISH, not WAIT
  2 Evidence agrees     price trend and weather forecast point the same way as the bias
  3 No report risk      the EIA storage report is not today or tomorrow
  4 Risk fits           with a stop 2 x ATR away, at least 1 unit fits a risk of X % of the account
  5 Room to target     no recent 20-day high/low blocks the 2R target
  6 Journal reason      reminder only: write why before entering
"""

import pandas as pd

from . import risk
from .signal import THRESHOLD, bias

PASS, FAIL, INFO = "pass", "fail", "info"


def _direction(x):
    if pd.isna(x) or x == 0:
        return 0
    return 1 if x > 0 else -1


def evaluate(row, score, today, next_release, account, risk_pct, multiplier,
             unit="unit", entry=None, atr=None):
    """row: today's line of signal.compute_components. Returns dict with checks and verdict.

    entry/atr default to NG=F close/ATR; pass the instrument's own values for UNG.
    """
    today = pd.Timestamp(today).normalize()
    b = bias(score)
    want = 1 if b == "BULLISH" else -1 if b == "BEARISH" else 0
    side = "LONG" if want > 0 else "SHORT"
    entry = float(row["Close"] if entry is None else entry)
    atr = float(row["atr14"] if atr is None else atr)
    checks = []

    def check(name, ok, detail, status=None, why_not=""):
        checks.append({"name": name, "status": status or (PASS if ok else FAIL), "detail": detail,
                       "why_not": why_not})

    # 1 clear bias
    check("Clear bias", want != 0,
          "Score %+.0f → %s." % (score, b) if want else
          "Score %+.0f is between −%d and +%d: the evidence is mixed." % (score, THRESHOLD, THRESHOLD),
          why_not="the evidence is mixed")

    # 2 trend and weather agree with the bias
    trend = _direction(row.get("comp_trend_short", 0) + row.get("comp_trend_long", 0))
    wx = _direction(row.get("comp_weather_forecast"))
    words = {1: "up", -1: "down", 0: "unclear"}
    wx_words = {1: "bullish (more demand)", -1: "bearish (less demand)", 0: "neutral or missing"}
    detail = "Trend is %s, weather forecast is %s." % (words[trend], wx_words[wx])
    if want == 0:
        check("Trend and weather agree", trend != 0 and trend == wx,
              detail + (" They agree, but the overall score is not decisive."
                        if trend != 0 and trend == wx else " They disagree."),
              why_not="trend and weather disagree")
    else:
        check("Trend and weather agree", trend == want and wx == want,
              detail + (" Both support the %s bias." % b.lower() if trend == want and wx == want
                        else " Not both pointing the %s way." % ("up" if want > 0 else "down")),
              why_not="trend and weather do not both confirm it")

    # 3 report risk
    if next_release is None:
        check("No storage report risk", True, "Next report date unknown: check the EIA calendar.",
              INFO)
    else:
        days = (pd.Timestamp(next_release).normalize() - today).days
        when = {0: "today", 1: "tomorrow"}.get(days, "in %d days" % days)
        check("No storage report risk", days < 0 or days > 1,
              "EIA storage report %s (%s, 10:30 New York time)."
              % (when, pd.Timestamp(next_release).strftime("%a %d %b")) +
              (" Prices can jump within seconds: wait until it is out." if 0 <= days <= 1 else ""),
              why_not="the EIA storage report is due %s" % when)

    # 4 risk fits
    stop = risk.atr_stop(entry, atr, side if want else "LONG")
    sizing = None
    try:
        sizing = risk.position_size(account, risk_pct, entry, stop, multiplier)
        ok = sizing["units"] >= 1
        check("Risk fits your account", ok,
              "Stop at %.3f (2 × ATR). %d %s%s → loss if stopped $%s (limit $%s)."
              % (stop, sizing["units"], unit, "" if sizing["units"] == 1 else "s",
                 format(sizing["actual_risk"], ",.0f"), format(sizing["risk_money"], ",.0f"))
              if ok else "Even 1 %s would lose $%s at the stop, above your $%s limit."
              % (unit, format(sizing["loss_per_unit"], ",.0f"), format(sizing["risk_money"], ",.0f")),
              why_not="the instrument is too big for your risk limit")
    except ValueError as exc:
        check("Risk fits your account", False, str(exc), why_not="the position size is invalid")

    # 5 room to the 2R target (needs a direction)
    risk_dist = abs(entry - stop)
    target = entry + 2 * risk_dist * (1 if want >= 0 else -1)
    if want == 0:
        check("Room to the target", False, "No direction, so no target.", INFO)
    else:
        level = row.get("high20") if want > 0 else row.get("low20")
        blocked = (not pd.isna(level)) and (
            (want > 0 and entry < level < target) or (want < 0 and target < level < entry))
        check("Room to the target", not blocked,
              "Target %.3f (2 × the risk). %s" % (
                  target, "The 20-day %s at %.3f is in the way." % (
                      "high" if want > 0 else "low", level) if blocked else
                  "No recent %s in the way." % ("high" if want > 0 else "low")),
              why_not="a recent %s blocks the target" % ("high" if want > 0 else "low"))

    # 6 reminder
    check("Reason written in the journal", True,
          "Before any trade, write why in the Paper journal tab.", INFO)

    failed = [c for c in checks if c["status"] == FAIL]
    if failed:
        verdict = "NO TRADE"
        reasons = [c["why_not"] for c in failed]
        headline = "No trade today: " + (
            reasons[0] if len(reasons) == 1 else ", ".join(reasons[:-1]) + " and " + reasons[-1]) + "."
    else:
        verdict = "PAPER %s" % side
        headline = ("All checks pass: a %s paper trade fits the plan. Practise it in the journal, "
                    "not with real money." % side.lower())
    return {"verdict": verdict, "side": side if want else None, "headline": headline,
            "checks": checks, "entry": round(entry, 3), "stop": stop, "target": round(target, 3),
            "units": sizing["units"] if sizing else 0,
            "passed": sum(c["status"] == PASS for c in checks[:5])}
