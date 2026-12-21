# IV Skew Dynamics Alpha Signal

## Hypothesis
The difference between ATM IV and median IV across the option chain (IV skew) reflects convexity vs tail-hedge demand.
Signal: skew = ATM IV − median IV.
- Positive skew → call premium (upside convexity demand).
- Negative skew → put premium (downside tail protection demand).
Large absolute skew indicates significant implied volatility divergence.

## Method
- Use yfinance option chain for the nearest meaningful expiration (>2 DTE).
- Filter liquid strikes (volume > 10 or OI > 100).
- Compute ATM IV as median IV of strikes within ±2% moneyness with IV > 5%.
- Compute median IV across all valid contracts.
- Skew = ATM IV − median IV.

## Results
Pending — run `main.py` to generate `data/skew_latest.csv`.