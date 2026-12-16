# VRP CM 30d (Constant-Maturity IV − 30d RV) — Alpha Signal Notes

## Hypothesis

**The spread between constant-maturity interpolated 30-day ATM implied
volatility squared (IV_CM(30d)²) and trailing 30-trading-day realized
volatility squared (RV_30d²) — the Variance Risk Premium — captures how
expensive option-implied variance is relative to realized variance over the
same ~one-month horizon, and this cross-sectional variation predicts forward
equity returns.**

- `vrp > 0` → IV² > RV² (implied variance exceeds realized): option premium
  overstates realized variance → short vol earns a risk premium → names with
  highest VRP hypothesized to **outperform**
- `vrp < 0` → IV² < RV²: vol is cheap relative to realized → names with
  lowest VRP hypothesized to **underperform**

Cross-sectional prediction: **IC(VRP, 5-day forward return) > 0**.

## Signal Definition

| Step | Rule |
|------|------|
| 1. Spot price | `currentPrice` / `regularMarketPrice` from yfinance `info` |
| 2. Realized volatility | Trailing 30-trading-day close-to-close log-return std × √252 (`RV_30d`) |
| 3. Option chains | All expirations 2 < DTE ≤ 180 days |
| 4. ATM IV per expiry | Median IV within ±2% moneyness, IV > 5%, liquid (vol > 10 or OI > 100) |
| 5. BS-inversion fallback | When yfinance IV at 0.0625 floor: invert mid-prices via Black-Scholes |
| 6. Total variance interpolation | `w = IV² × T`; linear interpolate `w` in time; `IV_CM = √(w_CM / T_CM)` |
| 7. Constant-maturity IV | `IV_30d_CM` at exactly 30 days |
| 8. VRP | `VRP = IV_30d_CM² − RV_30d²` (annualized variance units) |
| 9. VRP ratio | `VRP / RV_30d²` (dimensionless) |

## Distinctness

| Alpha | Signal | IV horizon | RV window | CM interpolation | RV normalization |
|-------|--------|------------|-----------|------------------|------------------|
| **alpha_73** | VRP CM 30d | CM 30d | 30 trading days | Yes (total variance) | `RV²` |
| alpha_65 | VRP nearest-expiry | nearest exp | 60 trading days | No | `RV²` |
| alpha_69 | VRP CM 30d | CM 30d | 60 trading days | Yes | `RV²` |
| alpha_64 | VRP nearest-expiry | nearest exp | 252 trading days | No | `RV²` |
| alpha_59 | VRP nearest-expiry | nearest exp | 20 trading days | No | `RV²` |
| alpha_53 | VRP nearest-expiry | 14–60 DTE | full-chain | No | raw |
| alpha_60 | VRP HAR-RV | nearest exp | HAR forecast | No | `RV²` |

alpha_73 is the only VRP that pairs CM IV(30d) with a 30-trading-day RV
window so both legs share a ~one-month horizon. alpha_69 shares the same
CM IV but uses 60d RV, creating a horizon mismatch.

## Focus Tickers

AAPL, MSFT, GOOGL, AMZN, SPY, QQQ (6 cross-sectional signals).

## Output Files

| File | Description |
|------|-------------|
| `data/vrp73_cm_30d_latest.csv` | Current snapshot: ticker, price, RV_30d, IV_CM(30d), VRP, VRP ratio, rank |
| `alpha_73_vrp_cm_30d/main.py` | Signal computation |
| `alpha_73_vrp_cm_30d/ic_analysis.py` | IC vs 5-day forward returns + synthetic rolling IC demo |
| `alpha_73_vrp_cm_30d/notes.md` | This document |

## Validation Plan

1. **Snapshot IC**: Daily cross-sectional IC of `vrp` vs 5-day forward returns across 6 focus tickers.
2. **Rolling IC**: Once ≥20 daily snapshots accumulated, compute 20-day rolling IC, hit rate, IC IR.
3. **Benchmarks**: Regress on VIX level, VIX term structure (VIX3M/VIX), momentum.
