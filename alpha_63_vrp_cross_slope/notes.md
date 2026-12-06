# VRP Cross-Sectional Slope (alpha_63)

## Hypothesis

The Variance Risk Premium (VRP = ATM_IV² − RV²) measures how much implied volatility exceeds realized volatility. A positive VRP means options are "rich" (market pays up for protection); a negative VRP means options are "cheap."

**Core idea:** Rather than just looking at the VRP *level* per ticker (as alpha_61 does), this signal tracks the **cross-sectional slope** of VRP — how the premium is distributed across the 6 focus names and how that distribution shifts over time.

**Why it should work:**
- When VRP is high and rising for a name, it signals the market is pricing in more downside protection than realized — a potential mean-reversion opportunity (vol will fall, or the underlying will rally as fear subsides).
- The 5-day change (ΔVRP) captures *momentum* in the premium: names where VRP is rapidly expanding are more likely to see vol mean-revert.
- Cross-sectional ranking ensures we're comparing relative richness, not absolute levels (which vary by ticker's baseline vol).

**Expected decay:** VRP signals typically have a 5-21 day horizon. The 5-day change should be most predictive at 5-day forward returns; longer horizons may see the premium fully priced in.

## Computation

For each of the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ):

1. **ATM IV**: Median implied volatility of options within ±5% moneyness from the nearest liquid expiration (14-60 DTE, closest to 30 DTE). Filters: volume > 10 OR OI > 100, IV > 5% (avoid placeholders), IV < 300%.

2. **Realized Vol (RV)**: 252-day close-to-close annualized realized volatility from yfinance daily history. Minimum 60 trading days required.

3. **VRP**: `ATM_IV² − RV²` (in variance units). Also reports `vrp_ratio = VRP / RV²` for dimensionless comparison.

4. **5-day change**: `ΔVRP = VRP(t) − VRP(t−5)` from persisted daily history in `data/vrp_cross_slope_history.json`.

## Expected Behavior

- **VRP > 0**: IV overstates RV → options rich → potential short-vol / mean-reversion signal
- **VRP < 0**: IV understates RV → options cheap → potential long-vol / tail-hedge signal
- **ΔVRP > 0 (rising)**: Premium expanding → fear building → contrarian bullish (vol will fall)
- **ΔVRP < 0 (falling)**: Premium collapsing → fear subsiding → contrarian bearish (vol will rise)

## Data

- **Live snapshot**: `data/vrp_cross_slope_latest.csv`
- **History**: `data/vrp_cross_slope_history.json` (accumulates daily, up to 120 days)
- **IC analysis**: `ic_analysis.py` tests cross-sectional rank IC (VRP level vs 5d forward returns) and time-series IC (ΔVRP vs 5d forward returns)

## Status

- ✅ Live snapshot computation working (6 focus tickers)
- 🔄 IC analysis needs accumulated snapshots (≥6 daily) for time-series IC
- 🔄 Cross-sectional IC needs ≥10 names for statistical validity (currently 6)

## Notes

- Distinct from alpha_61 (static VRP snapshot) by adding temporal dynamics
- Distinct from alpha_62 (IV smile slope) by focusing on variance premium, not skew
- Uses same VRP formula as alpha_59/61 but with cross-sectional slope framing
- History JSON enables 5-day change computation once ≥5 daily snapshots accumulate
## IC Analysis — 2026-12-06 02:02
- Signal as of: 2026-12-06
- Accumulated snapshot dates: 1
- Note: IC needs ≥10 names / ≥6 daily snapshots to be valid.

## IC Analysis — 2026-12-06 02:03
- Signal as of: 2026-12-06
- Accumulated snapshot dates: 1
- Note: IC needs ≥10 names / ≥6 daily snapshots to be valid.
