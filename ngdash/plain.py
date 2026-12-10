"""Plain-language version of the dashboard: no jargon, one answer, short reasons.

Everything here is derived from the same numbers as the expert view
(signal components, decision checklist, storage, weather), only worded for a
beginner. Returns plain dicts/strings so it is easy to test.
"""

import pandas as pd

UP, DOWN, FLAT = "up", "down", "flat"


def _dir(x, eps=0.1):
    if x is None or pd.isna(x):
        return FLAT
    return UP if x > eps else DOWN if x < -eps else FLAT


def _summer(month):
    return 5 <= month <= 9


def trend(row):
    d = _dir((row.get("comp_trend_short", 0) or 0) + (row.get("comp_trend_long", 0) or 0), 0.5)
    text = {UP: "Prices are going up 📈", DOWN: "Prices are going down 📉",
            FLAT: "Prices have no clear direction ↔️"}[d]
    return d, text


def weather_text(row, month):
    d = _dir(row.get("comp_weather_forecast"))
    if d == UP:
        short = "Hotter than normal 🔥" if _summer(month) else "Colder than normal ❄️"
        long = ("the next 2 weeks look hotter than normal 🔥: more air-conditioning, which "
                "pushes prices up" if _summer(month) else
                "the next 2 weeks look colder than normal ❄️: people heat more, which pushes "
                "prices up")
    elif d == DOWN:
        short = "Cooler than normal 🌤️" if _summer(month) else "Warmer than normal ☀️"
        long = ("the next 2 weeks look cooler than normal: less air-conditioning, which pushes "
                "prices down" if _summer(month) else
                "the next 2 weeks look warmer than normal ☀️: people heat less, which pushes "
                "prices down")
    else:
        short, long = "Normal 🌡️", "the weather looks normal for the season, so little effect"
    return d, short, long


def answer(dec):
    """(light, sentence) for the big answer at the top."""
    if dec["verdict"] == "PAPER LONG":
        return "green", "Today: a practice BUY fits the plan."
    if dec["verdict"] == "PAPER SHORT":
        return "green", "Today: a practice SELL fits the plan."
    return "red", "Today: don't trade."


def _check(dec, name):
    return next((c for c in dec["checks"] if c["name"] == name), None)


def reasons(dec, row, today, next_release):
    """Up to 3 short bullet sentences plus the bold rule of thumb."""
    today = pd.Timestamp(today)
    t_dir, t_text = trend(row)
    w_dir, _, w_long = weather_text(row, today.month)
    out = []
    if FLAT not in (t_dir, w_dir) and t_dir != w_dir:
        out.append("%s, but %s. These two disagree." % (t_text, w_long))
    else:
        out.append("%s, and %s." % (t_text, w_long))
    rep = _check(dec, "No storage report risk")
    if next_release is not None:
        days = (pd.Timestamp(next_release).normalize() - today.normalize()).days
        if days in (0, 1):
            out.append("The weekly gas report comes out %s. Prices can jump suddenly."
                       % ("today" if days == 0 else "tomorrow"))
    risk_c, room_c = _check(dec, "Risk fits your account"), _check(dec, "Room to the target")
    if risk_c and risk_c["status"] == "fail":
        out.append("Even the smallest trade would risk more money than your limit.")
    elif room_c and room_c["status"] == "fail" and len(out) < 3:
        out.append("A recent price level is in the way of the profit target.")
    if dec["verdict"] != "NO TRADE":
        rule = "Everything lines up. Practise this in the journal, not with real money."
    elif FLAT not in (t_dir, w_dir) and t_dir != w_dir:
        rule = "When signals disagree, the best move is to wait."
    elif rep and rep["status"] == "fail":
        rule = "Let the report come out first, then look again."
    else:
        rule = "No clear chance today. Waiting costs nothing."
    return out[:3], rule


def next_check(dec, today, next_release):
    today = pd.Timestamp(today).normalize()
    if next_release is not None:
        days = (pd.Timestamp(next_release).normalize() - today).days
        if days == 0:
            return "tomorrow, after today's report"
        if days == 1:
            return "%s, after the report (10:30 New York time)" % (
                pd.Timestamp(next_release).strftime("%A"))
    return "tomorrow, after the market closes"


def cards(row, storage_last, today):
    """Four simple cards: title, value, explanation, tone (up/down/flat), help text."""
    today = pd.Timestamp(today)
    score = row.get("score")
    mood = ("😀 Positive", UP, "More signs point to prices going up.") if score >= 25 else \
        ("😟 Negative", DOWN, "More signs point to prices going down.") if score <= -25 else \
        ("😐 Mixed", FLAT, "Signs point both ways. No clear direction.")
    pct = 100 * row["atr14"] / row["Close"]
    calm = "calm" if pct < 3 else "jumpy" if pct < 5 else "very jumpy ⚠️"
    v = storage_last["vs_avg5_pct"]
    size = "about normal" if abs(v) < 1.5 else ("a bit " if abs(v) < 5 else "much ") + (
        "more than usual" if v > 0 else "less than usual")
    st_tone = FLAT if abs(v) < 1.5 else DOWN if v > 0 else UP
    st_effect = {FLAT: "Little effect on the price", DOWN: "This pushes the price down",
                 UP: "This pushes the price up"}[st_tone]
    w_dir, w_short, _ = weather_text(row, today.month)
    w_effect = {UP: "More gas burned → pushes the price up",
                DOWN: "Less gas burned → pushes the price down",
                FLAT: "Little effect on the price"}[w_dir]
    return [
        {"title": "Market mood", "value": mood[0], "text": mood[2], "tone": mood[1],
         "help": "A summary of all the signs (trend, gas in stock, weather, season). "
                 "Mixed means they disagree."},
        {"title": "How much it moves", "value": "about %.0f%% a day" % pct,
         "text": "That is %s. On $1,000 that's about $%.0f up or down on a normal day."
                 % (calm, 10 * pct), "tone": DOWN if pct >= 5 else FLAT,
         "help": "The average daily price swing over the last 14 days. "
                 "Bigger swings mean bigger possible losses, so trade smaller."},
        {"title": "Gas in stock (USA)", "value": size.capitalize(), "text": st_effect + ".",
         "tone": st_tone,
         "help": "Gas stored underground compared with the average of the last 5 years. "
                 "Less gas than usual tends to push prices up."},
        {"title": "Weather (next 2 weeks)", "value": w_short, "text": w_effect + ".",
         "tone": w_dir,
         "help": "Forecast temperatures in big US cities compared with normal. Cold winters "
                 "and hot summers make people use more gas."},
    ]


def lesson(dec, row, today, next_release):
    """One short lesson chosen from today's situation."""
    today = pd.Timestamp(today).normalize()
    if next_release is not None and (pd.Timestamp(next_release).normalize() - today).days == 0:
        return ("Big reports can move prices in seconds. Beginners wait until the news is out "
                "before they trade.")
    t_dir, _ = trend(row)
    w_dir = _dir(row.get("comp_weather_forecast"))
    if FLAT not in (t_dir, w_dir) and t_dir != w_dir:
        return "When the trend and the weather disagree, professionals often wait."
    if dec["verdict"] != "NO TRADE":
        return "Decide where you will exit (your stop-loss) before you enter, never after."
    if 100 * row["atr14"] / row["Close"] >= 5:
        return "When prices move a lot, trade smaller so one bad day can't hurt you."
    return "Not trading is also a decision. Waiting for a clear chance costs nothing."
