# IV Smile-Slope Skew Dynamics — Alpha Signal Notes

## Hypothesis

**The slope of the implied-volatility smile — regressing IV against log-moneyness across all liquid out-of-the-money strikes — captures the *shape* of option demand, and a steepening of that slope predicts forward returns.**

- `slope < 0` (steeper) → downside skew richer than upside (put wing IV > call wing IV); classic equity "fear" / tail-hedge demand.
- `slope → 0` (flatter) → symmetric demand; skew normalizing.

**Why a slope, not a point estimate?** Prior skew alphas (02/24/26/28/31/35/42/46/51/54/57) all use a *single* reference point — a 25-delta risk reversal or a fixed 95%/105% moneyness pair. Those are noisy: one illiquid or mispriced strike swings the whole signal. A least-squares slope over **every** liquid OTM strike is far more robust and uses the full information in the smile. A steepening slope (Δslope < 0) means downside fear is building faster than upside — hypothesized to precede negative forward returns (cross-sectionally, the steepest-slope names underperform).

## Signal Definition

| Step | Rule |
|------|------|
| Expiration | Expiry closest to 30 DTE, accepting 14–60 DTE |
| Liquidity filter | `volume > 10` OR `openInterest > 100`; `0.05 < IV < 3.0`; `lastPrice > 0`; ≥6 contracts |
| OTM wings | Puts with moneyness < 0.95, calls with moneyness > 1.05 (≥2 strikes each) |
| Regression | OLS of `IV` on `log(strike/spot)` across all OTM strikes (≥4 points) |
| Signal | `slope` = d(IV)/d(log-moneyness); `slope_change_5d` = today − 5 sessions ago |
| Cross-section | Rank slope across the 6 focus tickers (most negative = steepest put skew) |

## Files

- `main.py` — computes the smile slope per ticker, persists history, writes `data/iv_skew_slope_latest.csv` + `data/iv_skew_slope_history.json`
- `ic_analysis.py` — single-snapshot IC of slope vs 5-day forward returns + synthetic rolling-IC demo; appends results to this file

## Design Rationale

- **Cross-sectional, 6 focus names** (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ) — matches the repo's focus-ticker convention for cross-sectional signals.
- **No Black-Scholes delta root-finding** — pure fixed-moneyness regression, transparent and dependency-free (distinct from the delta-solved RR25 alphas).
- **Full-smile regression** — the key differentiator: uses all OTM strikes, not one point, so a single bad quote cannot dominate.
- **5-day change** from persisted JSON history — captures skew *dynamics* (steepening/flattening) once ≥5 daily snapshots accumulate.

## Expected Decay

Skew dynamics are slow-moving (days-to-weeks). Expect the level to carry information over ~5–10 sessions; the 5-day change should lead the level. Real IC needs ≥30 accumulated daily snapshots before it is meaningful (single-day 6-name cross-sections are noise).

## Results

_Pending — first live snapshot generated on first run. IC requires accumulated history._