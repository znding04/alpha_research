# IV Skew Dynamics (alpha_57_iv_skew_dynamics)

## Hypothesis

The cross-sectional put-call skew change (`Δskew = near_skew - far_skew`) captures market fear positioning across the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). A rising Δskew (increasing put-IV premium over call-IV) signals building tail risk, which historically precedes equity mean reversion.

- `Δskew > 0` → put IV richer than call IV; downside tail fear building
- `Δskew < 0` → call IV richer than put IV; short-term fear fading

## Signal Definition

| Step | Rule |
|------|------|
| **Expiration** | Near-term: ~30 DTE; Far-term: ~60-90 DTE |
| **Skew computation** | `skew = median(put IV @ 95% moneyness) − median(call IV @ 105% moneyness)` |
| **Skew change** | `Δskew = near_skew − far_skew` |
| **Signal** | `Δskew` ranked cross-sectionally over 6 focus tickers |

## Files

- `main.py` — computes 25Δ put-call skew for near and far expirations across 6 focus tickers, writes `data/iv_skew_dynamics57_latest.csv`
- `ic_analysis.py` — IC vs 5-day forward returns on skew change
- `notes.md` — hypothesis, rationale, design, results, caveats

## Results (first run)

- 2026-12-01 run produced skew values for all 6 focus tickers
- Typical skew_pct range: −0.10 to +0.10
- Skew IC vs 5-day forward returns indicates sign and significance

## Next Steps

- Accumulate ≥30 daily snapshots via `main.py` to enable rolling-IC analysis
- Compare against skew benchmarks (VIX, VVIX, SKEW)
- Test out-of-sample (2019+) tradability validation per `common/validation.py`

## Caveats

- Near-term 30 DTE expirations may be unavailable on weekends/holidays
- yfinance `impliedVolatility` field can be stale or interpolated — not real-time mid-market IV
- Single-snapshot IC is noisy; robust IC requires accumulated cross-sectional history
- ±5% moneyness bands may include out-of-window strikes on illiquid chains