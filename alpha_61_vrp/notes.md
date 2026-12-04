# alpha_61_vrp — VRP (Variance Risk Premium): IV² − RV²

## Hypothesis

VRP measures whether current implied volatility (IV) is over- or under-priced relative
to trailing realized volatility (RV). A positive VRP (IV > RV) implies options are rich
(short-vol premium); a negative VRP (IV < RV) implies options are cheap (long-vol / cheap-vol).

**Signal = VRP = IV² − RV²** (annualized variance units), computed cross-sectionally across
6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ).

Expected alpha: stocks/ETFs with very negative VRP (IV far below realized) are under-priced
for volatility and may outperform on mean reversion; high positive VRP suggests overpriced vol.

## Method

1. **ATM IV**: median implied vol within ±2% moneyness, IV > 5%, nearest liquid expiration >2 DTE.
   Volume/OI filters: volume > 10 or openInterest > 100; IV between 1% and 300%.
2. **RV**: trailing 1-year annualized realized volatility = std(last 252 daily log returns) × sqrt(252).
3. **VRP = ATM_IV² − RV²** (both annualized, variance units). Also reports VRP ratio = VRP / RV².
4. **Forward returns**: 5-day close-to-close forward returns from common.utils.
5. **IC**: Spearman rank correlation between VRP (or VRP ratio) and 5-day forward returns.

## Results

First run 2026-12-04:
- All six tickers produced negative VRP (IV < RV). Most extreme: GOOGL (−0.1159), least extreme: SPY (−0.0186).
- ATM IV was capped at 0.0625 for every ticker (yfinance floor), so VRP magnitudes are driven mostly by RV differences.
- IC pending (needs 5 forward trading days after the signal date).

## Caveats / Next Steps

- ATM IV from yfinance is floored at 0.0625 for most strikes, limiting IV dispersion across tickers.
  This makes VRP essentially driven by realized-vol differences rather than implied-vs-realized divergence.
  Consider alternative IV extraction (e.g., use VIX-like indices for SPY/QQQ) or CBOE vol indices for better IV estimates.
- 6 tickers is a small cross-section; IC computed from 6 observations is noisy.
- Future work: pool daily snapshots to build a time series for robust IC / rolling IC, add term-structure or HAR-RV variants.

## Files

- `main.py` — computation, writes `data/vrp61_latest.csv`.
- `ic_analysis.py` — IC testing against forward returns.