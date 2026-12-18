# IV Rank Percentile — Alpha Signal Notes (alpha_75)

## Hypothesis

**The current ATM IV percentile rank vs its trailing 1-year IV distribution contains predictive information for forward equity returns.**

### Rationale

1. **IV mean-reverts** — Implied volatility tends to revert to its historical median. When IV is at a high percentile (expensive options), it is likely to decline; when at a low percentile (cheap options), it is likely to rise.

2. **IV percentile as a cross-sectional signal** — Ranking tickers by IV percentile:
   - **Highest percentile (IV > 80th)**: Options historically expensive → mean-reversion short-vol / long-convexity opportunity
   - **Lowest percentile (IV < 20th)**: Options historically cheap → mean-reversion long-vol opportunity

3. **Percentile > Rank** — IV percentile (fraction of past IVs below current) is more robust than IV rank (linear scaling between min/max). Outliers in historical IV compress the rank range; percentile preserves distributional information.

4. **IV proxy history via yfinance** — Since yfinance does not provide historical option chains, we use trailing daily closes to build a realized-vol proxy history (rolling 20-day annualized vol). This is an imperfect but available proxy; the current ATM IV is a true option-chain IV. The percentile computed against this hybrid history still captures relative IV richness/cheapness.

## Signal Definition

| Signal | Formula | Interpretation |
|--------|---------|----------------|
| `current_iv` | ATM IV from nearest liquid expiration (2-180 DTE) | True option-implied vol |
| `iv_percentile` | `100 × fraction(past_IV_proxy < current_iv)` | >80 = rich vol (sell), <20 = cheap vol (buy) |
| `n_history_days` | Number of daily IV proxy observations | Quality check |

## Expected Behavior

| Regime | IV Percentile | Expected Forward Return |
|--------|---------------|------------------------|
| Risk-off / Panic | High (>80) | Mean reversion DOWN (IV falls) → short vol profitable |
| Risk-on / Complacent | Low (<20) | Mean reversion UP (IV rises) → long vol profitable |
| Normal | 20-80 | Neutral / no strong view |

## Data Requirements

- **Frequency**: Daily (EOD option chain for current IV, daily closes for IV proxy history)
- **Universe**: Liquid large-cap (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ + ETFs)
- **IV source**: Nearest liquid expiration (2-180 DTE), ATM strike (±2% moneyness)
- **IV proxy history**: 1-year trailing daily closes → rolling 20-day annualized vol (√252)
- **Liquidity filter**: Volume > 10 or OI > 100 per contract
- **IV bounds**: Filter IV < 0.01 or > 3.0; lastPrice > 0

## Implementation Notes

### Current IV Calculation
- Uses nearest expiration within 2-180 DTE, preferring DTE > 2
- ATM = median IV of strikes within 98-102% moneyness with IV > 5%
- Falls back to closest strike with IV > 5%

### IV Proxy History
- `yfinance.Ticker(ticker).history(period="365d", interval="1d")`
- Rolling 20-day std of log returns × √252 → annualized vol proxy (decimal)
- This is realized vol, not implied vol — but correlates strongly and is available

### Percentile Computation
```python
percentile = 100 × mean(iv_proxy_history < current_atm_iv)
```

### Known Limitations
1. **Hybrid history** — Current IV is implied; history is realized-vol proxy. The percentile is not a pure IV percentile but a "current IV vs past realized vol" percentile.
2. **No historical option chains** — yfinance cannot provide true historical IV. True IV percentiles require daily option-chain snapshots (stored externally).
3. **Single expiration** — Nearest expiry ignores term structure; may be contaminated by earnings/events.
4. **30-day history floor** — Requires ≥20 IV proxy points for a meaningful percentile.
5. **Weekend floors** — yfinance IV often floors at 0.0625 (6.25%) on weekends/overnight; this depresses the signal.

## Files

- `main.py` — Signal computation, outputs `data/iv_rank_percentile_latest.csv`
- `ic_analysis.py` — IC testing framework (requires historical data)
- `notes.md` — This file

## Next Steps

1. **Run daily via cron** — Build time series of percentiles
2. **Compute real rolling IC** — After 30+ days, test cross-sectional predictive power
3. **Test with true IV history** — Replace realized-vol proxy with stored option-chain snapshots
4. **Combine with IV Rank & Skew & Term Structure** — Multi-factor signal
5. **Add earnings filter** — Skip expirations containing earnings dates

## References

- "IV Rank and IV Percentile" — Tastytrade/Thinkorswim education
- "Volatility Surface" — Jim Gatheral
- "The Volatility Risk Premium" — Bollerslev, Tauchen, Zhou (2009)
- CBOE VIX methodology (model-free implied variance)
