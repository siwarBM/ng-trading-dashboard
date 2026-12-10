import numpy as np
import pandas as pd
import pytest

from ngdash import backtest, data, fundamentals, indicators, journal, risk, signal


def prices(n=400, seed=0):
    rng = np.random.default_rng(seed)
    close = 3 * np.exp(np.cumsum(rng.normal(0, 0.03, n)))
    idx = pd.bdate_range("2020-01-01", periods=n)
    return pd.DataFrame({"Open": close, "High": close * 1.02, "Low": close * 0.98,
                         "Close": close, "Volume": 1000}, index=idx)


def storage(weeks=400):
    w = pd.date_range("2015-01-02", periods=weeks, freq="7D")
    days = (w - w[0]).days.to_numpy()
    total = 2500 + 1000 * np.sin(2 * np.pi * days / 365.25)  # same curve every year
    s = pd.DataFrame({"week_ending": w, "total_bcf": total})
    s["change_bcf"] = s["total_bcf"].diff()
    return s


def test_position_size_risks_at_most_the_budget():
    r = risk.position_size(10_000, 1, entry=3.50, stop=3.30, multiplier=2_500, target=3.90)
    assert r["side"] == "LONG" and r["units"] == 0  # 1 QG contract risks $500 > $100
    r = risk.position_size(10_000, 1, entry=15.0, stop=14.0, multiplier=1, target=17.0)
    assert r["units"] == 100 and r["actual_risk"] <= 100 and r["reward_risk"] == 2


def test_position_size_rejects_bad_target():
    with pytest.raises(ValueError):
        risk.position_size(10_000, 1, entry=3.0, stop=3.2, multiplier=1, target=3.5)


def test_rsi_in_range():
    r = indicators.rsi(prices()["Close"]).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_five_year_average_of_a_repeating_year_is_flat():
    s = fundamentals.add_five_year_stats(storage())
    late = s.dropna(subset=["avg5_bcf"])
    assert len(late) > 50
    assert late["vs_avg5_pct"].abs().max() < 1.0


def test_storage_is_used_only_after_release():
    p, s = prices(), fundamentals.add_five_year_stats(storage())
    st = fundamentals.storage_on_price_dates(p, s)
    known = st.dropna(subset=["release_date"])
    assert (known["release_date"] <= known.index).all()


def test_backtest_has_no_look_ahead():
    p, s = prices(), fundamentals.add_five_year_stats(storage())
    comp = signal.compute_components(p, s)
    d1, _, _ = backtest.run(comp)
    p2 = p.copy()
    p2.iloc[-50:, :4] *= 3  # change the future
    d2, _, _ = backtest.run(signal.compute_components(p2, s))
    cut = d1.index[-51]
    assert (d1.loc[:cut, "pos"] == d2.loc[:cut, "pos"]).all()
    assert np.allclose(d1.loc[:cut, "equity"], d2.loc[:cut, "equity"])


def test_next_release_parse():
    t = '"Next Release: December 10, 2026"'
    assert data.parse_next_release(t) == pd.Timestamp("2026-12-10")


def test_journal_round_trip(tmp_path):
    path = tmp_path / "j.csv"
    j = journal.open_trade(journal.load(path), opened=pd.Timestamp("2026-12-01"),
                           instrument="UNG", side="LONG", units=10, multiplier=1,
                           entry=15.0, stop=14.0, target=17.0, reason="test", signal_score=30)
    j = journal.close_trade(j, 1, 16.0, "2026-12-05", "ok")
    journal.save(j, path)
    j = journal.load(path)
    assert j.loc[0, "pnl"] == 10 and j.loc[0, "r_multiple"] == 1
    assert journal.stats(j)["win_rate_pct"] == 100


def test_degree_days():
    from ngdash import weather
    temps = pd.DataFrame({c: [30.0, 65.0, 80.0] for c in weather.CITIES},
                         index=pd.date_range("2024-01-01", periods=3))
    dd = weather.degree_days(temps)
    assert list(dd["hdd"].round(6)) == [35, 0, 0]
    assert list(dd["cdd"].round(6)) == [0, 0, 15]


def test_weather_normal_uses_only_past_years():
    from ngdash import weather
    idx = pd.date_range("2010-01-01", "2024-12-31")
    base = pd.DataFrame({"hdd": 10.0, "cdd": 0.0, "tdd": 10.0}, index=idx)
    changed = base.copy()
    changed.loc["2024-06-01":, ["hdd", "tdd"]] = 99.0  # freak weather later in the year
    a, b = weather.add_normals(base), weather.add_normals(changed)
    assert np.allclose(a.loc["2024", "tdd_normal"], b.loc["2024", "tdd_normal"])
    assert np.allclose(a.loc["2024", "tdd_normal"].dropna(), 10.0)


def _row(**kw):
    base = {"Close": 3.0, "atr14": 0.1, "comp_trend_short": 1.0, "comp_trend_long": 1.0,
            "comp_weather_forecast": 1.0, "high20": 3.0, "low20": 2.7}  # at a 20-day high
    base.update(kw)
    return pd.Series(base)


def test_decision_all_pass_gives_paper_long():
    from ngdash import decision
    d = decision.evaluate(_row(), 60, "2026-12-07", "2026-12-17", 10_000, 1, 1, "share")
    assert d["verdict"] == "PAPER LONG" and d["passed"] == 5
    assert d["stop"] == 2.8 and d["target"] == 3.4 and d["units"] == 500


def test_decision_blocks_mixed_evidence_and_report_day():
    from ngdash import decision
    d = decision.evaluate(_row(comp_weather_forecast=-1.0), -15, "2026-12-10", "2026-12-10",
                          10_000, 1, 1, "share")
    assert d["verdict"] == "NO TRADE"
    assert "evidence is mixed" in d["headline"] and "report is due today" in d["headline"]


def test_decision_blocks_target_behind_recent_high():
    from ngdash import decision
    d = decision.evaluate(_row(high20=3.2), 60, "2026-12-07", "2026-12-17", 10_000, 1, 1)
    assert d["verdict"] == "NO TRADE" and "high blocks the target" in d["headline"]


def test_plain_view_today_like_situation():
    from ngdash import decision, plain
    row = _row(comp_weather_forecast=-1.0, score=-15.0)
    d = decision.evaluate(row, -15, "2026-12-10", "2026-12-10", 10_000, 1, 1, "share")
    assert plain.answer(d) == ("red", "Today: don't trade.")
    bullets, rule = plain.reasons(d, row, "2026-12-10", "2026-12-10")
    assert "disagree" in bullets[0] and "report comes out today" in bullets[1]
    assert rule == "When signals disagree, the best move is to wait."
    assert plain.next_check(d, "2026-12-10", "2026-12-10") == "tomorrow, after today's report"
    cards = plain.cards(row, {"vs_avg5_pct": 2.6}, "2026-12-10")
    assert [c["value"] for c in cards][0] == "😐 Mixed"
    assert cards[2]["value"] == "A bit more than usual" and cards[2]["tone"] == "down"
    assert "Big reports" in plain.lesson(d, row, "2026-12-10", "2026-12-10")
