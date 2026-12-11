# IV Skew Dynamics Alpha Signal

## Hypothesis

The put-call implied volatility skew (difference between put IV and call IV) exhibits mean-reversion dynamics. Extreme skew levels—driven by hedging flows, earnings risk, or macro uncertainty—tend to normalize as the catalyst passes. Cross-sectionally, tickers with extreme skew (normalized by ATM IV) may offer mean-reversion trading opportunities.

## Signal Definition

**Primary Signal**: `skew_norm` = (Put_IV_median - Call_IV_median) / ATM_IV

- **Target DTE**: 30 days (range 20-45 days)
- **Moneyness band**: 90%-110% for median IV calculation
- **Skew_25d**: 90% put IV - 110% call IV (approximate 25-delta skew)
- **Positive skew**: Puts more expensive than calls (downside protection demand)
- **Negative skew**: Calls more expensive than puts (upside speculation)

## Rationale

1. **Skew as risk premium**: Put IV > Call IV reflects the variance risk premium — investors pay for downside protection. This premium varies with market stress.

2. **Mean reversion**: Extreme skew spikes are often event-driven (earnings, Fed meetings, macro shocks). Post-event, skew compresses as uncertainty resolves.

3. **Cross-sectional dispersion**: Different tickers have different skew levels at any time due to idiosyncratic risk (earnings dates, sector news). Ranking by normalized skew identifies outliers.

4. **Normalization by ATM IV**: Raw skew scales with vol level. `skew_norm` makes skew comparable across high-IV (e.g., TSLA) and low-IV (e.g., SPY) names.

## Implementation

- **Universe**: 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ)
- **Data source**: yfinance option chains
- **ATM IV**: Median of call+put IV within ±2% moneyness
- **Median IV**: Median across strikes 90%-110% moneyness
- **Liquidity filter**: Volume > 10 OR Open Interest > 100
- **IV bounds**: 0.05 < IV < 3.0

## Expected Behavior

- **High positive skew_norm**: Elevated downside fear; may compress as event passes (short skew trade)
- **High negative skew_norm**: Unusual call demand (speculation/M&A); may revert (long skew trade)
- **Cross-sectional ranking**: Long low skew_norm, short high skew_norm (or vice versa depending on IC sign)
- **Skew_25d**: More robust to ATM noise; better for tail-risk signals

## Next Steps

1. Accumulate daily snapshots to build time-series
2. Compute rolling IC vs 5-day forward returns
3. Test mean-reversion hypothesis with historical skew data
4. Refine parameters (DTE, moneyness bands) based on IC stability
5. Explore skew change (Δskew) as momentum signal