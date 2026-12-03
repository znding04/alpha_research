# VRP (HAR-RV Forecast) Alpha Signal — alpha_60_vrp_har

## Hypothesis

The Variance Risk Premium (VRP = Implied Volatility² − Realized Volatility²) exhibits a persistent sign and magnitude that predicts future equity returns. This alpha distinguishes itself from existing VRPs by using a **Heterogeneous Autoregressive (HAR) realized-volatility forecast** (Corsi 2009) instead of a simple trailing realized vol window.

The HAR model decomposes realized volatility into components operating at different time horizons:
- **Daily**: yesterday's realized vol (short-term market impact / news)
- **Weekly**: 5-day average realized vol (weekly trader behavior)
- **Monthly**: 22-day average realized vol (institutional rebalancing / macro)

The forecast is: E[RV_{t+1}] = β₀ + β_d·RV_d + β_w·RV_w + β_m·RV_m

Standard literature coefficients (β_d ≈ β_w ≈ β_m ≈ 0.3, intercept ≈ 0) capture the well-documented long memory of realized volatility without overfitting on a single trailing window.

**VRP** = ATM_IV² − HAR_RV_forecast²

- **VRP > 0**: IV > HAR-RV forecast → implied vol exceeds forecasted realized → options "rich" → short volatility bias
- **VRP < 0**: IV < HAR-RV forecast → implied vol below forecast → options "cheap" → long volatility bias

## Signal Definition

| Step | Rule |
|------|------|
| Expiration | Nearest liquid expiration within 180 DTE, target ~30 DTE |
| Liquidity filter | `volume > 10` OR `openInterest > 100`; `0.03 < IV < 3.0`; `lastPrice > 0`; ≥10 contracts |
| ATM IV | Median IV of strikes within ±5% moneyness |
| HAR-RV forecast | Corsi (2009) components: daily (1d), weekly (5d avg), monthly (22d avg) realized vol, β≈0.3 each |
| Signal | `vrp = atm_iv² − har_rv_forecast²`, `vrp_ratio = vrp / har_rv_forecast²` |

## Rationale

1. **Realized vol long memory**: Realized volatility exhibits strong persistence across daily/weekly/monthly horizons. A simple 20-day trailing RV misses this multi-horizon structure; HAR captures it explicitly.

2. **Cross-sectional ranking**: Different stocks exhibit different VRP levels at any given time. Tickers where IV systematically exceeds HAR-RV forecast represent persistent volatility risk premium candidates.

3. **Forward return correlation**: A positive VRP may correlate with lower future returns (volatility drag priced into options), while a negative VRP may correlate with higher returns. The IC test is the primary evaluation.

## Implementation

- **Universe**: 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ) from `common/universe.py`
- **Data source**: yfinance option chains for ATM IV; yfinance close prices for HAR-RV
- **ATM IV**: Nearest liquid expiration, median of strikes within ±5% moneyness
- **HAR-RV**: Daily log returns; rolling components at 1d/5d/22d; β=(0.3, 0.3, 0.3)
- **Filters**: Volume > 10 OR OI > 100; IV in [3%, 300%]; moneyness ±5%

## Files

- `main.py` — computes VRP with HAR-RV forecast, writes `data/vrp60_har_latest.csv`
- `ic_analysis.py` — IC vs 5-day forward returns
- `notes.md` — this file

## Expected Behavior

- **Typical sign**: VRP slightly positive on average (IV > realized vol is the norm for equity options)
- **Cross-sectional ranking**: Tickers with richest/cheapest vol relative to HAR-RV forecast offer relative value
- **Forward IC**: IC(VRP_ratio → forward_return) is the primary performance metric
- **Distinction from existing VRPs**: Uses multi-horizon HAR-RV forecast instead of simple trailing RV (alpha_04/21/23/33/38/41/52/53/59)

## Next Steps

1. Accumulate daily snapshots to build time-series VRP HAR
2. Compute rolling IC vs 5-day and 20-day forward returns
3. Test whether HAR-RV forecast improves IC vs simple trailing RV
4. Compare VRP sign vs simple long/short volatility strategy P&L
5. Consider fitting HAR coefficients per-ticker instead of fixed β=(0.3,0.3,0.3)
