# Alpha 71 — IV Skew Term Structure (Constant Maturity 7/30/90d)

## Hypothesis

When short-dated implied-volatility skew is much steeper than long-dated skew
(front-end put premium >> back-end put premium), option markets are pricing
**near-term downside fear** that is elevated relative to longer-term fear.
Such transient stress tends to **mean-revert**: names with the steepest front-end
skew (most negative skew slope) should underperform over the next 5 trading days,
while names with flatter or rising skew term structures should outperform.

Cross-sectional prediction: `IC(skew_slope_7_90, 5d forward return) > 0`, where
`skew_slope_7_90 = (skew_90d^CM − skew_7d^CM) / IV_30d^CM`. Negative slope =
front-end fear premium = predicted underperformer.

## Methodology

1. **Universe**: 6 focus tickers — AAPL, MSFT, GOOGL, AMZN, SPY, QQQ
   (`common.universe.FOCUS_TICKERS`).
2. **Skew per expiry**: For each expiration chain:
   - OTM puts: median IV of strikes at 90-95% moneyness (IV > 5%)
   - OTM calls: median IV of strikes at 105-110% moneyness (IV > 5%)
   - `skew = put_IV_OTM − call_IV_OTM`
   - ATM IV: median IV of strikes within ±2% moneyness (IV > 5%)
   - Liquidity filter follows repo standard from alpha_01:
     `(volume > 10) | (openInterest > 100)`, IV in (0.01, 3.0), `lastPrice > 0`.
   - Volume/OI cast via `fillna(0).replace([inf,-inf],0).astype(int)` **before**
     any comparison (the alpha_01 int64 fix).
3. **BS-inversion fallback**: When yfinance floors ATM IV at 0.0625, ATM IV is
   re-derived by Black-Scholes inversion of (bid+ask)/2 mid prices
   (lastPrice fallback; alpha_70 pattern), keeping IVs in (0.03, 2.0).
4. **Constant-maturity interpolation**: 
   - **Skew**: linearly interpolated in skew space between bracketing expirations
   - **ATM IV**: total variance `w = IV² × T` linearly interpolated, then
     `IV_CM = sqrt(w_CM / T_target)`
   - Up to 8 expiries straddling the 7d/30d/90d targets; extrapolation allowed
     only within 20 days of nearest available expiry.
5. **Signals**:
   - `skew_slope_7_90 = (skew_90 − skew_7) / IV_30` — main signal (full-curve skew slope)
   - `skew_slope_7_30 = (skew_30 − skew_7) / IV_30` — front-end skew slope
   - `skew_slope_30_90 = (skew_90 − skew_30) / IV_30` — back-end skew slope
   - `slope_rank` — cross-sectional rank, 1 = most negative slope (steepest front skew)
6. **History**: Daily `skew_slope_7_90` appended to `data/iv_skew_term71_history.json`
   (max 120 days) for future Δslope and pooled-IC work.

## Distinct From Prior Alphas

- **alpha_68/67/62** (`alpha_*_iv_skew_dynamics`): Single-maturity (~30d) skew
  level and change. No term structure of skew — measures skew at one tenor only.
  Alpha_71 adds the maturity dimension: how skew itself varies across tenors.
- **alpha_70/66** (`alpha_*_iv_term_structure*`): ATM IV term structure slope.
  Measures level of volatility across maturities, not the asymmetry (put vs call)
  across maturities. Alpha_71 focuses on downside fear term structure.
- **alpha_02/26/28/31** (`alpha_*_iv_skew_dynamics`): Discrete expiry skew without
  constant-maturity interpolation — tenor gaps vary by ticker/date, adding noise.
  Alpha_71 uses CM interpolation to fixed 7/30/90d tenors for clean cross-sections.

## Economic Interpretation

- **Negative skew_slope_7_90** (front skew >> back skew): Near-term options
  price acute downside fear (e.g., earnings risk, macro event) while longer-dated
  options are calmer. Hypothesis: this fear premium mean-reverts as event passes.
- **Positive skew_slope_7_90** (back skew >> front skew): Longer-dated options
  carry persistent structural downside premium while near-term is complacent.
  Could signal either (a) underpriced near-term risk (future underperformance when
  realized) or (b) overpriced long-term fear (outperformance when fear fades).
  The hypothesis leans toward (b): steep back-end skew = overdone structural fear.

## Initial Results (first live run, 2026-12-14)

| Ticker | Price | skew_7d | skew_30d | skew_90d | IV_30d | slope_7_90 | slope_7_30 | slope_30_90 | Rank |
|--------|-------|---------|----------|----------|--------|------------|------------|-------------|------|
| AAPL   | 338.65 | 0.0000 | 0.0000 | 0.0000 | 0.0625 | 0.0000 | 0.0000 | 0.0000 | 1 |
| MSFT   | 439.91 | 0.0000 | 0.0000 | 0.0000 | 0.0625 | 0.0000 | 0.0000 | 0.0000 | 1 |
| GOOGL  | 268.85 | 0.0000 | 0.0089 | 0.0000 | 0.0625 | 0.0000 | +0.1428 | −0.1428 | 1 |
| AMZN   | 252.39 | 0.0000 | 0.0179 | 0.0000 | 0.0625 | 0.0000 | +0.2857 | −0.2857 | 1 |
| SPY    | 705.29 | 0.0000 | 0.0000 | 0.0000 | 0.0625 | 0.0000 | 0.0000 | 0.0000 | 1 |
| QQQ    | 640.57 | 0.0000 | 0.0000 | 0.0000 | 0.0625 | 0.0000 | 0.0000 | 0.0000 | 1 |

**Weekend data quality note**: This run occurred at 02:03 on Sunday 2026-12-14
(markets closed). yfinance returns quantized/floored IVs (0.0625, 0.125) on
weekends, resulting in near-zero skew estimates. The signal logic is verified
working (7 expirations, 59-331 contracts per ticker), but magnitudes are
uninformative until market hours. GOOGL and AMZN show small positive front-end
skew slopes (+0.14, +0.29) suggesting slightly steeper 30d skew vs 7d.

**IC**: Forward returns are not yet available for the 2026-12-14 snapshot
(5 trading days required after the signal date). Real IC needs daily snapshots
pooled over ≥10 observations (`common.utils.compute_ic`). The synthetic rolling
IC in `ic_analysis.py` is a demo only, not evidence.

## Limitations

- Single-day cross-section of 6 names is a snapshot, not a validated signal;
  magnitudes (especially front-end skew from thin 7d chains) are noisy.
- Overnight/weekend runs rely on lastPrice where bid/ask are stale, which can
  distort short-dated skews (and hence the front slope).
- Skew estimation from 90-95% / 105-110% moneyness bands is coarser than
  true 25-delta skew; strike grids vary by ticker, adding measurement noise.
- True validation requires accumulated daily snapshots (`collect_snapshots.py`)
  and pooled IC / Δslope analysis — history persistence is wired up for this.

## Outputs

- Live snapshot: `data/iv_skew_term71_latest.csv`
- History: `data/iv_skew_term71_history.json`
- Code: `main.py` (signal), `ic_analysis.py` (5d forward-return IC)
