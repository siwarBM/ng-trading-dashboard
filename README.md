# NG Trading Dashboard

A learning dashboard for trading **natural gas** (Henry Hub, NYMEX `NG=F`). It gathers the evidence a trader looks at before a decision and explains each piece in plain language. It also tests whether that evidence would have made money in the past, sizes trades by risk, and keeps a paper-trading journal.

> **Learning tool, not financial advice.** Natural gas often moves 3–5 % in a day. Paper-trade first.

## Screenshots

*Captured on 10 Dec 2026, an EIA report day with mixed signals, so the answer is "don't trade".*

**Simple view (default).** One answer in plain words, four cards and a lesson of the day.

![Simple view: today's answer, four cards and a 3-month chart](docs/img/simple.png)

**Expert mode.** The 6-check decision panel, score gauge, key numbers and the evidence behind the score.

![Expert mode: decision checklist, gauge and evidence table](docs/img/expert.png)

<table>
<tr>
<td width="62%"><b>Weather.</b> Gas-weighted heating and cooling demand: observed, 16-day forecast and the 10-year normal.<br><img src="docs/img/weather.png" alt="Weather tab: degree days against normal"></td>
<td width="38%"><b>On a phone.</b> The simple view stacks into one column.<br><img src="docs/img/mobile.png" alt="Simple view on a phone"></td>
</tr>
</table>

**Backtest.** Following the signal would have lost money since 2018. The dashboard shows this plainly instead of hiding it.

![Backtest tab: strategy against buy and hold](docs/img/backtest.png)

Regenerate the screenshots with `scripts/screenshots.py` while the app is running (needs `pip install playwright && python -m playwright install chromium`).

## Run it

```bash
python3 -m venv ~/ng-dashboard-env
~/ng-dashboard-env/bin/pip install -r requirements.txt
~/ng-dashboard-env/bin/streamlit run app.py
```

The dashboard opens at http://localhost:8501. Data is downloaded on start (and with **Refresh data**) and cached in `data/`, so the app still opens offline with the last copy.

## What it shows

### Simple view (default)

The dashboard opens with one answer in plain words, like a traffic light. For example:

> 🔴 **Today: don't trade.** Prices are going up, but the next 2 weeks look warmer than normal, so people heat less. These two disagree. The weekly gas report comes out today. **When signals disagree, the best move is to wait.** 👉 Check again tomorrow, after today's report.

Below it are four cards (market mood, how much it moves, gas in stock, weather), each with a **?** to hover for an explanation, a 3-month price chart, and a lesson of the day chosen from the situation. Turn on **Expert mode** in the sidebar to see everything below.

### Expert mode

At the top, every visit starts with **today's decision**. A panel runs 6 checks and shows ✓ or ✕ for each, then a verdict: **NO TRADE**, **PAPER LONG** or **PAPER SHORT**. When a trade passes, the panel also shows entry, stop, target and size.

| # | Check | Passes when |
|---|---|---|
| 1 | Clear bias | the score is BULLISH or BEARISH, not WAIT |
| 2 | Trend and weather agree | the price trend and the 14-day weather forecast both point the bias's way |
| 3 | No storage report risk | the EIA report is not today or tomorrow |
| 4 | Risk fits your account | at least 1 unit fits the risk limit with a stop 2 × ATR away |
| 5 | Room to the target | no recent 20-day high or low blocks the 2R target |
| 6 | Reason in the journal | reminder only |

Next to it are a score gauge (−100 to +100) and a row of key numbers: price, daily move, storage, weather and the next report. Account size, risk % and instrument are set once in the sidebar (**My trading setup**).


| Tab | What it does |
|---|---|
| **Evidence & chart** | Each piece of evidence behind the score, explained, with a bullish or bearish label. Charts: price with 50/200-day averages, RSI, and score history. |
| **Weather** | Gas-weighted heating and cooling degree days for 11 US cities: the last 45 days observed and the 16-day forecast, compared with the 10-year normal. |
| **Storage & seasons** | US gas storage against the 5-year average and range. Average return by calendar month. |
| **Backtest** | What following the signal would have done since a chosen date, compared with buy & hold. Choose the evidence used (technical, fundamental or all), the threshold, and long-only or long/short. |
| **Risk calculator** | Position size so that hitting the stop-loss costs at most X % of the account. Covers UNG, NG and QG futures, and CFDs. Suggests the stop (2 × ATR) and the target (2 × the risk). |
| **Paper journal** | Open and close practice trades with a written reason and lesson. Shows win rate, P&L and average R. Stored only in `data/journal.csv`. |
| **Learn** | What moves gas prices, how each instrument works, how to read the indicators, and beginner risk rules. |

## How the score works

Each piece of evidence gives a value from −1 (bearish) to +1 (bullish). The score is their weighted average × 100.

| Evidence | Group | Weight | Bullish when |
|---|---|---|---|
| Price vs 50-day average | technical | 1.0 | price above |
| 50-day vs 200-day average | technical | 1.0 | 50-day above |
| MACD histogram | technical | 0.5 | positive |
| RSI 14 | technical | 0.5 | below 30 (oversold); bearish above 70 |
| Storage vs 5-year average | fundamental | 1.5 | below average (−10 % → +1) |
| Last weekly change vs 5-year norm | fundamental | 1.0 | smaller injection or bigger withdrawal than usual (20 Bcf → ±1) |
| Seasonality of the month | fundamental | 0.5 | month rose on average in the past 10 years (+5 % → +1) |
| Next 14 days weather vs normal | weather | 1.5 | forecast colder (winter) or hotter (summer) than normal (+50 degree days → +1) |
| Last 7 days weather vs normal | weather | 0.5 | the past week was colder or hotter than normal (+30 degree days → +1) |

The bias is BULLISH at a score of +25 or more, BEARISH at −25 or less, and WAIT otherwise.

The 5-year storage average is computed the way the EIA computes it (same calendar date in each of the previous 5 years). It is within about 0.1 % of the EIA's published value. Each storage number is used only from its release date, the Thursday after the week ends, so the backtest never sees data before it was public.

## Backtest result

From 2018-01-02 to 2026-12-10, long-only, 0.05 % cost per change. Buy & hold NG=F returned **+29.0 %** (worst drop −83.7 %).

| Evidence used | Total | Worst drop | Trades | Win rate |
|---|---|---|---|---|
| All | −61.0 % | −76.0 % | 63 | 32 % |
| Technical only | −46.8 % | −77.7 % | 36 | 19 % |
| Fundamental only | −39.8 % | −67.5 % | 38 | 37 % |
| Weather only | −77.5 % | −78.9 % | 101 | 43 % |

Every version lost money while buy & hold gained. **This simple rule set is not a trading system.** It summarises the evidence, and the decision is still yours. The rules were deliberately not tuned to improve this result: rules fitted to past data usually fail on new data (overfitting).

In the backtest, weather can only use the *past* 7 days, because old 14-day forecasts are not archived. The market already knows past weather, so its poor result is expected. The forecast, which is what traders actually watch, enters the score for today only.

Caveat: `NG=F` joins successive monthly contracts. The price jumps at each roll are not real gains or losses, so backtest numbers are approximate.

## Data sources

- Prices: Yahoo Finance through [`yfinance`](https://github.com/ranaroussi/yfinance) (`NG=F`, `UNG`).
- Weather: [Open-Meteo](https://open-meteo.com/) forecast and historical archive (free, no key). Degree days use base 65 °F and approximate gas-use weights for Chicago, New York, Detroit, Boston, Philadelphia, Dallas, Houston, Minneapolis, Pittsburgh, Columbus and Atlanta.
- Storage: [EIA Weekly Natural Gas Storage Report](https://ir.eia.gov/ngs/ngs.html): full history (`ngshistory.xls`) and next release date (`wngsr.csv`).

## Structure

```
app.py                Streamlit dashboard (dark theme in .streamlit/config.toml)
ngdash/data.py        downloads + offline cache
ngdash/indicators.py  SMA, RSI, MACD, ATR, 20-day high/low
ngdash/fundamentals.py storage vs 5-year average, seasonality
ngdash/weather.py     degree days, 10-year normals, forecast vs normal
ngdash/decision.py    the 6-check decision panel
ngdash/plain.py       plain-language simple view (answer, cards, lesson)
ngdash/signal.py      score, bias and plain-language reasons
ngdash/backtest.py    no-look-ahead backtest
ngdash/risk.py        position sizing
ngdash/journal.py     paper-trading journal
tests/                pytest (~/ng-dashboard-env/bin/python -m pytest tests)
```

## Ideas for later

- Analysts' consensus for the weekly storage report, to measure the real surprise.
- Testing the score as a filter (for example, only take long trades when it is not bearish) instead of as a signal.
