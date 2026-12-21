# IV Skew Dynamics (Δskew) — Alpha Signal Notes

## Hypothesis

**The change in put-call skew (Δskew) vs forward equity returns captures volatility-of-volatility regime shifts.** When skew becomes relatively more negative (puts richer than calls) or more positive (calls richer than puts), it signals an impending vol regime change that predicts forward returns through the vol-of-vol channel.

- `Δskew > 0` → skew increasing (puts relatively richer than calls) → typically precedes vol expansion → **bearish for equity**
- `Δskew < 0` → skew decreasing (calls relatively richer than puts) → typically precedes vol contraction → **bullish for equity**
- `|Δskew| ≈ 0` → skew stable → no strong forward signal

## Signal Definition

| Step | Rule |
|------|------|
| **Expiration** | Nearest liquid expiration >2 DTE, max 180 DTE |
| **Liquidity filter** | `volume > 10` OR `openInterest > 100`; `0.01 < IV < 3.0`; `lastPrice > 0`; ≥ 5 contracts |
| **ATM filter** | Only strikes below/above current price (put/call wings) |
| **Skew formula** | `skew = IV_put(strike ~92.5% moneyness) - IV_call(strike ~107.5% moneyness)` |
| **Δskew** | `skew_today - skew_yesterday` from accumulated history JSON |

## Data Sources

- **Live ATM IV:** yfinance option chains (current day)
- **Historical skew:** `data/snapshots/` archived by `collect_snapshots.py` (runs `alpha_01_iv_rank/main.py` daily) OR this signal's own `data/iv_skew77_history.json` (local accumulation)
- **Universe:** 6 focus tickers: `AAPL`, `MSFT`, `GOOGL`, `AMZN`, `SPY`, `QQQ`

## Output Files

- `data/iv_skew77_latest.csv` — latest snapshot with columns: `ticker, price, skew, delta_skew`
- `data/iv_skew77_history.json` — persisted daily skew per ticker (auto-updated by main.py)

## IC Analysis

**Real IC:** Requires ≥10 daily signal snapshots to accumulate meaningful cross-sectional IC between `delta_skew` and 5-day forward returns. A single snapshot yields 6 observations per date — below the 10-observation minimum.

**Rolling IC demo:** The `ic_analysis.py` script demonstrates the pipeline using `common.utils.compute_ic` (Spearman rank correlation). With multiple daily runs, IC becomes available for analysis.

**Expected behavior:** High positive `Δskew` → calls relatively richer → market pricing in future vol rise → equity returns tend to be lower. High negative `Δskew` → puts relatively richer → future vol expansion → equity returns tend to be lower (vol expansion typically coincides with equity drawdowns).

## Caveats & Limitations

1. **First-run default:** On the first run, `delta_skew` defaults to `None` for all tickers (no prior history saved). Subsequent runs accumulate skew values and compute `delta_skew = skew_today - skew_yesterday`.
2. **Snapshot frequency:** Daily runs are needed to build up history. With only 1-2 days of history, `delta_skew` will be `None` or noisy.
3. **yfinance IV quality:** yfinance `impliedVolatility` values can be placeholder/mid-price estimates. These may distort skew calculations on any given day.
4. **Expiration selection:** Using the nearest expiration can introduce DTE noise; a fixed ~30 DTE target would be more stable but requires additional expiry filtering.
5. **Cross-sectional normalization:** Signal ranks are computed across the 6 tickers each day; absolute skew levels vary widely across names.

## Quick Reference

```bash
# Run live signal computation
python3 alpha_77_iv_skew_dynamics/main.py

# Run IC analysis (needs accumulated snapshots)
python3 alpha_77_iv_skew_dynamics/ic_analysis.py

# View latest signal
cat data/iv_skew77_latest.csv

# View accumulated history
cat data/iv_skew77_history.json
```

## Example Snapshot (First Run — No History)

```
🔍 IV Skew Dynamics (Δskew) — 2026-12-20 02:09
======================================================================
ticker    skew  price        exp
  AAPL  0.1406 337.76 2026-12-21
  MSFT -0.0068 452.15 2026-12-21
 GOOGL  0.1172 282.49 2026-12-21
  AMZN  0.0879 264.38 2026-12-21
   SPY  0.0586 727.39 2026-12-21
   QQQ  0.0508 677.90 2026-12-21

✅ Saved to data/iv_skew77_latest.csv
✅ Updated history: data/iv_skew77_history.json
```

All delta_skew values will be `None` on the first run (no prior history). After running main.py a second time, `delta_skew` values will reflect day-over-day skew changes.

## Historical IC Engine (Future Enhancement)

Once ≥30 daily snapshots exist, a `run_historical.py` script can be used with a new `historical.py` to compute IC vs 21-day forward returns and 21-day Δskew, similar to the pattern in `run_historical.py` for other signals.

## Validation Status

| Test | Status |
|------|--------|
| Live snapshot | ✅ Works |
| IC analysis | ⚠️ Needs ≥10 daily snapshots |
| Historical IC | ⏳ Needs ≥30 daily snapshots |
| Tradability test | ⏳ Requires historical IC first |