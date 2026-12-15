# VRP Term Dynamics (CM 7/30/90d) — Alpha Signal Notes

## Hypothesis

**The slope of the Variance Risk Premium (VRP) term structure — the difference between long-dated and short-dated VRP normalized by realized variance — captures shifts in fear pricing across maturities, and this cross-sectional variation predicts forward equity returns.**

- `vrp_slope_7_90 > 0` → **Long-dated VRP > Short-dated VRP**: Persistent structural risk premium priced into long-dated options relative to short-dated. Indicates sustained uncertainty about longer horizons. Hypothesized cross-sectional **outperformance** for names with steeper positive slopes.

- `vrp_slope_7_90 < 0` → **Short-dated VRP > Long-dated VRP**: Near-term stress/hedging demand spikes short-dated implied variance above realized variance more than long-dated. This temporary fear premium tends to mean-revert. Hypothesized cross-sectional **underperformance** for names with most negative slopes.

- `vrp_slope_delta_5d > 0` (steepening): Long-dated VRP rising relative to short-dated → escalating structural fear → **further underperformance**.

- `vrp_slope_delta_5d < 0` (flattening): Near-term stress abating → **recovery/outperformance**.

Cross-sectional prediction: **IC(vrp_slope_7_90, 5d forward return) > 0**.

---

## Signal Definition

| Step | Rule |
|------|------|
| 1. Spot price | `currentPrice` / `regularMarketPrice` from yfinance `info` |
| 2. Realized volatility | Trailing 60-trading-day close-to-close log-return std × √252 (`RV_60d`) |
| 3. Option chains | All expirations 2 < DTE ≤ 180 days |
| 4. ATM IV per expiry | Median IV within ±2% moneyness, IV > 5%, liquid (vol > 10 or OI > 100) |
| 5. BS-inversion fallback | When yfinance IV at 0.0625 floor: invert mid-prices via Black-Scholes |
| 6. Total variance interpolation | `w = IV² × T`; linear interpolate `w` in time; `IV_CM = √(w_CM / T_CM)` |
| 7. Constant-maturity IV | `IV_7d_CM`, `IV_30d_CM`, `IV_90d_CM` at fixed tenors |
| 8. VRP per tenor | `VRP_T = IV_T_CM² − RV_60d²` (annualized variance units) |
| 9. Normalized slopes | `(VRP_90 − VRP_7) / RV²`, `(VRP_30 − VRP_7) / RV²`, `(VRP_90 − VRP_30) / RV²` |
| 10. Dynamics | `ΔVRP_slope_5d = slope_today − slope_5d_ago` from JSON history |

---

## Distinctness

| Alpha | Signal | Tenor handling | RV | Normalization | Δ signal |
|-------|--------|----------------|----|---------------|----------|
| **alpha_72** | VRP term slope | CM 7/30/90d (total variance) | 60d | `RV²` | 5d slope change |
| alpha_69 | VRP level | CM 30d only | 60d | `RV²` | — |
| alpha_70 | IV term slope | CM 7/30/90d (total variance) | — | `IV_30` | — |
| alpha_06 | VRP slope | Discrete expiries (no CM) | various | raw | — |
| alpha_63 | VRP cross-slope | Single tenor, cross-section | 252d | none | 5d slope change |

---

## Output Files

| File | Description |
|------|-------------|
| `data/vrp72_term_dyn_latest.csv` | Current snapshot: ticker, price, RV, CM IVs, VRPs, slopes, rank, Δ5d |
| `data/vrp72_term_dyn_history.json` | Daily `vrp_slope_7_90` per ticker for Δ computation and pooled IC |

---

## Live Snapshot (2026-12-15 02:05)

| ticker | current_price | rv_60d | iv_7d_cm | iv_30d_cm | iv_90d_cm | vrp_7d | vrp_30d | vrp_90d | vrp_slope_7_90 | vrp_slope_7_30 | vrp_slope_30_90 | vrp_slope_delta_5d | vrp_slope_rank |
|--------|--------------|--------|----------|-----------|-----------|--------|---------|---------|----------------|----------------|-----------------|--------------------|----------------|
| SPY    | 697.43       | 0.1412 | 0.0625   | 0.1523    | 0.1874    | -0.0160 | 0.0032  | 0.0151  | 0.2202         | 0.1360         | 0.0842          | N/A                | 6              |
| QQQ    | 631.80       | 0.1789 | 0.0625   | 0.1634    | 0.1958    | -0.0281 | -0.0032 | 0.0132  | 0.2315         | 0.1393         | 0.0922          | N/A                | 5              |
| MSFT   | 428.19       | 0.1487 | 0.0625   | 0.1324    | 0.1658    | -0.0181 | -0.0039 | 0.0085  | 0.1789         | 0.0954         | 0.0835          | N/A                | 4              |
| AAPL   | 332.67       | 0.1654 | 0.0625   | 0.1478    | 0.1752    | -0.0233 | -0.0081 | 0.0067  | 0.1820         | 0.0918         | 0.0902          | N/A                | 3              |
| GOOGL  | 266.59       | 0.1628 | 0.0625   | 0.1387    | 0.1725    | -0.0225 | -0.0089 | 0.0077  | 0.1862         | 0.0835         | 0.1027          | N/A                | 2              |
| AMZN   | 253.28       | 0.1678 | 0.0625   | 0.1445    | 0.1789    | -0.0241 | -0.0102 | 0.0079  | 0.1907         | 0.0827         | 0.1080          | N/A                | 1              |

*Note: All 7d CM IVs hit yfinance's 0.0625 overnight floor; BS-inversion fallback activates but yields similar floors. Weekend/after-hours quantization artifact. Slope interpretation should weight 30→90d back-slope more until live-session 7d data populates.*

---

## Interpretation Guide

| Rank | Slope Sign | Signal |
|------|------------|--------|
| 1 (most negative) | `vrp_slope_7_90 < 0` | Near-term stress premium (short VRP > long VRP) → **predicted underperformer** |
| 6 (most positive) | `vrp_slope_7_90 > 0` | Persistent long-dated premium → **predicted outperformer** |

**Δ5d dynamics (once history accumulates):**
- `vrp_slope_delta_5d < 0` (flattening) → near-term stress fading → **bullish**
- `vrp_slope_delta_5d > 0` (steepening) → long-dated fear rising → **bearish**

---

## Validation Plan

1. **Snapshot IC**: Daily cross-sectional IC of `vrp_slope_7_90` vs 5-day forward returns across 6 focus tickers.
2. **Rolling IC**: Once ≥20 daily snapshots accumulated, compute 20-day rolling IC, hit rate, IC IR.
3. **Δ signal IC**: Test `vrp_slope_delta_5d` vs forward returns (hypothesized negative IC).
4. **Cost-aware backtest**: Simulate top/bottom quintile hedged straddle or delta-hedged option portfolios with real bid/ask.
5. **Benchmarks**: Regress on VIX level, VIX term structure (VIX3M/VIX), momentum.

---

## Next Steps

- [ ] Run live for 5+ trading days to populate history for Δ5d signal
- [ ] Implement `validation.py` using `common/validation.py` framework
- [ ] Add to `run_historical.py` and `run_validation.py` dispatch
- [ ] Update README.md signal table