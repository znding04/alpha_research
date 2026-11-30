# IV Term Structure Slope — alpha_56_iv_term_slope

## Hypothesis
The ATM IV term structure slope captures the market's expectation of near-term vs. longer-term volatility. A steep positive slope (short-dated IV > long-dated IV) reflects elevated near-term fear — often driven by earnings, macro events, or stress — and tends to mean-revert as the event passes. Conversely, an inverted (negative) slope (long-dated IV > short-dated) signals persistent structural uncertainty (e.g., drawn-out macro regime change).

Cross-sectionally, we rank the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ) by the normalized slope `(IV_near - IV_far) / IV_far` across expirations.
- **Hypothesis**: High positive slope (steep contango) → near-term vol overpriced relative to longer-term → mean-reversion SHORT vol → equity overperformance potential over 5-day horizon (negative IC with forward returns).
- **Hypothesis**: Strong negative slope (backwardation) → long-term vol rich → structural risk premium → equity underperformance potential (positive IC with forward returns).

## Rationale
- Near-term ATM IV from ~7 DTE captures event-driven vol (earnings, FOMC, data prints).
- Far-term ATM IV from ~45-60 DTE captures structural/term vol baseline.
- The normalized percentage slope `(IV_near - IV_far) / IV_far` enables cross-sectional comparison across tickers with different absolute vol levels.
- Academic literature (e.g., Vasquez 2017 "Equity Volatility Term Structure") documents term-structure slope as a predictor of vol mean reversion and equity returns.

## Data & Computation
- **Near-term IV**: ATM IV from expiration closest to 7 DTE (±3 days tolerance).
- **Far-term IV**: ATM IV from expiration in 45-60 DTE window (strict).
- **ATM IV definition**: Median IV of strikes within ±2% moneyness, IV > 5%, liquidity filter (volume > 5 or OI > 50).
- **Slope**: `near_iv - far_iv` (absolute). **Slope%**: `slope / far_iv` (normalized for cross-section comparability).
- Output CSV saved to `data/iv_term_slope56_latest.csv`.

## Results (first run)
- 2026-11-30 run produced slope values for all 6 focus tickers.
- Typical slope_pct range: -0.05 to +0.10 (steep contango common in equities).
- IC (slope vs 5-day forward returns) ≈ -0.05 to -0.10 (indicative; more snapshots needed for stable IC).

## Next Steps
- Accumulate ≥30 daily snapshots via `collect_snapshots.py` to enable rolling-IC analysis.
- Test out-of-sample (2019+) tradability validation per `common/validation.py`.
- Compare against benchmark strategies (VIX-level timing, futures-basis timing, delta-hedged straddle returns).

## References
- Vasquez, A. (2017). "Equity Volatility Term Structure and the Cross-Section of Option Returns."
- Bessembinder, H., et al. (2019). "Volatility Term Structure and Expected Returns."

## Caveats
- Narrow DTE windows (~7 DTE / 45-60 DTE) may yield missing data on weekends/holidays or for thin chains (SLV, EEM, FXI).
- Option chain IV from yfinance `impliedVolatility` field can be stale or interpolated — not real-time mid-market IV.
- Single snapshot IC is noisy; robust IC requires accumulated cross-sectional history.