# alpha_66_iv_term_slope_cm — IV Term Structure Slope (constant maturity 30d/90d)

## Hypothesis

The shape of the ATM IV term structure encodes near-term stress. When short-dated
IV spikes above long-dated IV (backwardation), the market is pricing an acute,
hopefully transient event; history (see alpha_03's CBOE-index version) shows high
short IV relative to long IV predicts subsequent *declines* in vol and, weakly,
higher equity returns as stress mean-reverts. Conversely, steep contango marks
complacency.

**Signal = slope = ln(IV_90d^CM / IV_30d^CM)**, cross-sectionally ranked over the
6 focus tickers. Most negative slope (rank 1) = most backwardated.

## Method

1. For each focus ticker (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ), fetch ATM IV at up to
   7 expiries (nearest 6 plus the first expiry ≥90 DTE), DTE in (2, 180].
   ATM IV = median implied vol within ±2% moneyness, IV > 5%; liquidity filter
   volume > 10 or openInterest > 100 (with the alpha_01 int64 `fillna(0).astype(int)`
   fix), 0.01 < IV < 3.0, lastPrice > 0.
2. **Constant-maturity interpolation in total variance**: each point becomes
   `Var = IV²·T` (T in years); total variance is linearly interpolated to exactly
   30d and 90d, then converted back to IV. This fixes the tenor gap for every
   name, unlike nearest-expiry slope alphas (48/56/58) and unlike alpha_27 which
   uses discrete ~7d/~49d expiries.
3. `slope_rank` = ascending cross-sectional rank (1 = steepest backwardation).
4. `delta_slope_5d` = slope change vs 5 snapshots ago from persisted history
   (`data/iv_term_slope_cm_history.json`), once ≥5 daily snapshots exist.
5. IC: Spearman rank IC of slope (and Δslope) vs 5-day forward close-to-close
   returns (`common.utils.forward_return`), no look-ahead.

## Results

First run 2026-12-09 (02:00 ET, overnight):
- MSFT slope −1.1674 (IV30^CM 0.2750, IV90^CM 0.0856), QQQ −0.9083 (0.1799 / 0.0725),
  SPY −0.5430 (0.1133 / 0.0658) — steep backwardation at the front of the curve.
- AAPL, GOOGL, AMZN sat at the yfinance IV floor (0.0625 at every expiry) with no
  usable ATM mids overnight, so their slopes are 0.0 by data limitation, not signal.
- Where yfinance IV sits at its 0.0625 floor, `main.py` re-derives ATM IV by
  Black-Scholes inversion of (bid+ask)/2 mids, falling back to `lastPrice` when
  overnight bid/ask are zero (alpha_39 pattern). Intraday runs should use real mids.
- IC pending (needs 5 forward trading days after 2026-12-09).

**Caveat on the first-run magnitudes:** overnight `lastPrice` prints can be stale
relative to the reference spot, which inflates short-dated IV and steepens the
measured backwardation. Treat the 2026-12-09 MSFT/QQQ/SPY slopes as upper-bound
estimates until an intraday snapshot confirms them.

## Caveats

- yfinance IVs are floored/coarse (often 0.0625), which flattens measured curves;
  slopes near zero may reflect data resolution rather than true flat curves.
- 6-ticker cross-section is small; pool snapshots over time before judging.
- Variance interpolation assumes a smooth total-variance curve between expiries;
  event-driven humps (earnings between 30d and 90d) are smoothed away by design —
  that is the point of a constant-maturity slope, but it loses event information.

## Files

- `main.py` — computation → `data/iv_term_slope_cm_latest.csv` + history JSON
- `ic_analysis.py` — IC vs 5-day forward returns
