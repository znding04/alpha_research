# IV Term Structure Slope Alpha Signal

## Hypothesis

The slope of the implied volatility term structure (short-dated vs long-dated ATM IV) exhibits mean-reversion properties. Extreme slopes—either steep contango (positive slope) or steep backwardation (negative slope)—tend to revert toward historical norms over time.

## Signal Definition

**Slope** = (Long_DTE_IV - Short_DTE_IV) / Long_DTE_IV

- **Short DTE**: 5-10 days (target ~7 days)
- **Long DTE**: 45-75 days (target ~60 days)
- **Positive slope**: Normal term structure (contango) — long-dated IV > short-dated IV
- **Negative slope**: Inverted term structure (backwardation) — short-dated IV > long-dated IV

## Rationale

1. **Term structure dynamics**: The IV term structure reflects market expectations of future volatility. Steep slopes indicate significant differences in near-term vs long-term risk perception.

2. **Mean reversion**: Extreme term structure slopes are often driven by transient events (earnings, macro announcements, hedging flows) and tend to normalize as these events pass.

3. **Cross-sectional signal**: Different tickers exhibit different term structure slopes at any given time, creating cross-sectional ranking opportunities.

## Implementation

- **Universe**: 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ)
- **Data source**: yfinance option chains
- **ATM IV**: Median of strikes within ±2% moneyness
- **Liquidity filter**: Volume > 10 OR Open Interest > 100
- **IV filter**: 0.05 < IV < 3.0

## Expected Behavior

- **High positive slope**: Market pricing significant near-term uncertainty relative to long-term; may revert downward
- **High negative slope**: Market pricing near-term calm relative to long-term uncertainty; may revert upward
- **Cross-sectional ranking**: Tickers with extreme slopes (either direction) may offer mean-reversion opportunities

## Next Steps

1. Accumulate daily snapshots to build time-series
2. Compute rolling IC vs 5-day forward returns
3. Test mean-reversion hypothesis with historical data
4. Refine parameters (DTE ranges, moneyness bands) based on IC stability