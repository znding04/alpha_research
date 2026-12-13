# Alpha 70 — IV Term Structure Slope (Constant Maturity 7/30/90d)

## Hypothesis

When the implied-volatility term structure is **backwardated** (short-dated IV
well above long-dated IV), option markets are pricing near-term stress/fear.
Such stress tends to **mean-revert**: backwardated names should underperform
over the next 5 trading days, while contango names (long IV above short IV,
calm/complacent pricing) should outperform.

Cross-sectional prediction: `IC(slope_7_90, 5d forward return) > 0`, where
`slope_7_90 = (IV_90d^CM − IV_7d^CM) / IV_30d^CM`. Negative slope =
backwardation = predicted underperformer.

## Methodology

1. **Universe**: 6 focus tickers — AAPL, MSFT, GOOGL, AMZN, SPY, QQQ
   (`common.universe.FOCUS_TICKERS`).
2. **ATM IV per expiry**: median implied volatility of strikes within ±2%
   moneyness with IV > 5% (closest-strike fallback if fewer than 3 candidates).
   Liquidity filter follows the repo standard from alpha_01:
   `(volume > 10) | (openInterest > 100)`, IV in (0.01, 3.0), `lastPrice > 0`.
   Volume/OI are cast via `fillna(0).replace([inf,-inf],0).astype(int)` **before**
   any comparison (the alpha_01 int64 fix).
3. **BS-inversion fallback**: when yfinance floors ATM IV at 0.0625, ATM IV is
   re-derived by Black-Scholes inversion of (bid+ask)/2 mid prices
   (lastPrice fallback; alpha_39/alpha_66 pattern), keeping IVs in (0.03, 2.0).
4. **Constant-maturity interpolation**: total variance `w = IV² × T` is linearly
   interpolated in T between bracketing expirations (up to 8 expiries straddling
   the 7d/30d/90d targets), then converted back: `IV_CM = sqrt(w_CM / T_target)`.
   Extrapolation is allowed only within 20 days of the nearest available expiry.
5. **Signals**:
   - `slope_7_90 = (IV_90 − IV_7) / IV_30` — main signal (full-curve slope)
   - `slope_7_30 = (IV_30 − IV_7) / IV_30` — front-end slope
   - `slope_30_90 = (IV_90 − IV_30) / IV_30` — back-end slope
   - `slope_rank` — cross-sectional rank, 1 = most backwardated
6. **History**: daily `slope_7_90` appended to `data/iv_term_slope70_history.json`
   (max 120 days) for future Δslope and pooled-IC work.

## Distinct From Prior Term-Structure Alphas

- **alpha_66** (`alpha_66_iv_term_slope_cm`): 30d/90d log-ratio slope only, no
  7d anchor. Alpha_70 adds the 7d front end, capturing the front-end kink where
  event/stress premia concentrate, and decomposes slope into front/back pieces.
- **alpha_27** (`alpha_27_iv_term_refined`): discrete ~7d/~49d expiries without
  constant-maturity interpolation — tenor gaps vary by ticker/date, adding noise.
- **alpha_03 / alpha_25 / alpha_48 / alpha_56 / alpha_58**: nearest-expiry
  discrete picks; no total-variance CM interpolation to fixed 7/30/90d tenors.

## Initial Results (first live run, 2026-12-13)

| Ticker | Price | IV_7d | IV_30d | IV_90d | slope_7_90 | slope_7_30 | slope_30_90 | Rank |
|--------|-------|-------|--------|--------|-----------|-----------|-------------|------|
| SPY   | 705.29 | 0.2301 | 0.2030 | 0.1992 | −0.1525 | −0.1338 | −0.0187 | 1 |
| QQQ   | 640.57 | 0.3157 | 0.2860 | 0.2772 | −0.1347 | −0.1040 | −0.0306 | 2 |
| MSFT  | 439.91 | 0.4216 | 0.3753 | 0.4108 | −0.0286 | −0.1233 | +0.0947 | 3 |
| GOOGL | 268.85 | 0.4364 | 0.4040 | 0.4331 | −0.0083 | −0.0802 | +0.0719 | 4 |
| AMZN  | 252.39 | 0.4014 | 0.3654 | 0.4008 | −0.0016 | −0.0986 | +0.0969 | 5 |
| AAPL  | 338.65 | 0.2748 | 0.2499 | 0.3010 | +0.1048 | −0.0999 | +0.2048 | 6 |

Reading: SPY and QQQ show the steepest backwardation, driven almost entirely by
the front end (slope_7_30 ≈ −0.13/−0.10) while the back end (slope_30_90) is
nearly flat — a near-term stress kink rather than a whole-curve shift. AAPL is
the only name in contango (+0.1048), with a strongly rising back end
(+0.2048). Under the hypothesis, SPY/QQQ are the predicted 5-day
underperformers and AAPL the predicted outperformer.

**IC**: forward returns are not yet available for the 2026-12-13 snapshot
(5 trading days required after the signal date). Real IC needs daily snapshots
pooled over ≥10 observations (`common.utils.compute_ic`). The synthetic rolling
IC in `ic_analysis.py` is a demo only, not evidence.

## Limitations

- Single-day cross-section of 6 names is a snapshot, not a validated signal;
  magnitudes (especially front-end IVs from thin 7d chains) are noisy.
- Overnight/weekend runs rely on lastPrice where bid/ask are stale, which can
  distort short-dated IVs (and hence the front slope).
- True validation requires accumulated daily snapshots (`collect_snapshots.py`)
  and pooled IC / Δslope analysis — history persistence is wired up for this.

## Outputs

- Live snapshot: `data/iv_term_slope70_latest.csv`
- History: `data/iv_term_slope70_history.json`
- Code: `main.py` (signal), `ic_analysis.py` (5d forward-return IC)
