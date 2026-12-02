# VRP (Variance Risk Premium) Alpha Signal

## Hypothesis

The Variance Risk Premium (VRP = Implied Volatility² − Realized Volatility²) exhibits a persistent sign and magnitude that predicts future equity returns. The VRP represents the market price of variance risk: when implied vol exceeds realized vol, sellers of variance risk earn a premium, and this premium should correlate with future risk-adjusted returns.

## Signal Definition

**VRP** = ATM_IV² − RV²

Where:
- **ATM_IV** = Annualized implied volatility at-the-money, from option chain mid prices
- **RV** = Annualized close-to-close realized volatility over a 20-trading-day window

**VRP Ratio** = VRP / RV² (dimensionless, expresses VRP as a proportion of realized variance)

- **VRP > 0**: IV > RV → Implied volatility exceeds realized → option premium is "rich" → short volatility bias
- **VRP < 0**: IV < RV → Implied volatility falls short of realized → options are "cheap" → long volatility bias

## Rationale

1. **Variance risk premium puzzle**: Empirically, VRP is consistently positive in equity markets (IV > RV), compensated by a negative risk premium similar to the equity premium. However, the sign and magnitude fluctuate around the mean, creating cross-sectional and timing opportunities.

2. **Cross-sectional ranking**: Different stocks exhibit different VRP levels at any given time, ranked from richest to cheapest vol. Extreme VRP levels may revert or persist based on market regime.

3. **Forward return correlation**: A positive VRP (IV > RV) may correlate with lower future returns (volatility drag), while a negative VRP may correlate with higher returns. The sign and strength of this IC relationship is the primary testable hypothesis.

## Implementation

- **Universe**: 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ)
- **Data source**: yfinance option chains for ATM IV; yfinance close prices for RV
- **ATM IV**: Nearest liquid expiration, median of strikes within ±5% moneyness
- **RV**: 20-trading-day close-to-close annualized vol
- **Filters**: Volume > 10 OR OI > 100; IV in [3%, 300%]; moneyness ±5%

## Expected Behavior

- **Typical sign**: VRP slightly positive on average (IV > RV is the norm for equity options)
- **Cross-sectional ranking**: Tickers with the richest/cheapest vol offer relative value signals
- **Forward IC**: The sign and magnitude of IC(VRP, forward_return) is the primary performance metric
- **Mean reversion**: Extreme VRP levels (very positive or very negative) may revert toward historical mean

## Next Steps

1. Accumulate daily snapshots to build time-series VRP
2. Compute rolling IC vs 5-day and 20-day forward returns
3. Test mean-reversion hypothesis: extreme VRP → reversion vs persistency
4. Compare VRP sign vs simple long/short volatility strategy P&L
5. Refine RV window and IV moneyness based on IC stability