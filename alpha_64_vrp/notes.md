# VRP Cross-Sectional (alpha_64)

## Hypothesis

The Variance Risk Premium (VRP = ATM_IV^2 − RV^2) measures how much implied
volatility exceeds realized volatility. A positive VRP means options are
"rich" (the market overprices future realized vol); a negative VRP means
options are "cheap".

**Core idea:** The sign and magnitude of VRP across the six focus tickers
(AAPL, MSFT, GOOGL, AMZN, SPY, QQQ) carries cross-sectional predictive power
for forward returns — names with rich vol (high positive VRP) tend to
mean-revert lower as the premium fades; names with cheap vol tend to mean-revert
higher.

**Why it should work:**
- Equity option buyers pay a persistent premium over realized vol (VRP > 0 on
  average). Deviations from that baseline are mean-reverting.
- Cross-sectional ranking normalizes for each ticker's baseline vol regime,
  making names comparable.
- VRP level is a clean, convention-free signal — no delta-root-finding,
  no forward-vol assumptions, just ATM IV vs trailing realized vol.

**Expected decay:** VRP signals typically predict over a 5-21 day horizon.
This version tests against 5-day forward returns.

## Computation

For each of the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ):

1. **ATM IV**: Median implied volatility of options within ±5% moneyness from
   the nearest liquid expiration (14-60 DTE, closest to 30 DTE). Filters:
   volume > 10 OR openInterest > 100, IV > 5% (avoid placeholder bids),
   IV < 300%, lastPrice > 0.
   - `volume`/`openInterest` are cast from numpy int64 (yfinance returns them
     as int64 or float-with-NaN placeholders) via `fillna(0).replace(inf,0).astype(int)`
     so liquidity comparisons work reliably.
2. **Realized Vol (RV)**: 252-day close-to-close annualized realized volatility
   from yfinance daily history, √252 scaling, min 60 trading days.
3. **VRP**: `ATM_IV^2 − RV^2` (variance units). Also reports `vrp_ratio =
   VRP / RV^2` for dimensionless comparison.
4. **Persistence**: Each day's VRP is appended to `data/vrp64_history.json`
   (max 120 days retained) so future runs can compute ΔVRP and pooled ICs.

## Expected Behavior

- **VRP > 0**: IV overstates RV → options rich → short-vol / mean-reversion
  (vol falls back toward realized)
- **VRP < 0**: IV understates RV → options cheap → long-vol / tail hedge
- Magnitude: |vrp_ratio| > 1 means the premium exceeds a full RV^2 of variance
  — an extreme worth ranking first/last cross-sectionally.

## Data

- **Live snapshot**: `data/vrp64_latest.csv`
- **History**: `data/vrp64_history.json` (accumulates daily, up to 120 days)
- **IC analysis**: `ic_analysis.py` tests cross-sectional rank IC (VRP level
  vs 5-day forward returns) and pooled time-series IC once ≥6 daily snapshots
  exist.

## Status

- ✅ Live snapshot computation working (6 focus tickers)
- 🔄 IC analysis needs accumulated snapshots (≥6 daily) for time-series IC
- 🔄 Cross-sectional IC needs ≥10 names for statistical validity (currently 6)

## Notes

- Distinct from alpha_61_vrp (static VRP snapshot without daily persistence
  JSON history) — alpha_64 persists history for future ΔVRP/panel IC work.
- Distinct from alpha_63_vrp_cross_slope (VRP regressed on moneyness + 5-day
  slope change) — alpha_64 uses the classic plain VRP level.
- Same VRP formula (IV^2 − RV^2) as alpha_04/21/23/34/38/41/52/53/59/61,
  computed on the 6 focus names with a 14–60 DTE ATM-IV window.

## IC Analysis — 2026-12-07 02:06

- Signal as of: (pending first IC run after main.py generated data)
- Accumulated snapshot dates: 1
- Note: IC needs ≥10 names / ≥6 daily snapshots to be valid.

## IC Analysis — 2026-12-07 02:09
- Signal as of: 2026-12-07
- Accumulated snapshot dates: 1
  - SPY: VRP=-0.018982
  - QQQ: VRP=-0.052715
  - AAPL: VRP=-0.058759
  - MSFT: VRP=-0.111236
  - AMZN: VRP=-0.114301
  - GOOGL: VRP=-0.116950
- Note: IC needs ≥10 names / ≥6 daily snapshots to be valid.
