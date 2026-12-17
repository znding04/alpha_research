# IV Skew Dynamics — Alpha Signal (alpha_74)

## Hypothesis

**Put-call IV skew at the nearest liquid expiration measures downside tail-hedge demand relative to upside speculation.**  
When puts trade richer than calls at the same moneyness band (`skew > 0`), investors are buying protection; a rising skew often precedes equity drawdowns. Cross-sectionally, the tickers with the most positive skew (richest puts) may underperform, while those with negative skew may be complacent.

Signal direction hypothesized:
- `skew > 0` → downside fear building → lower forward returns
- `skew < 0` → upside complacency → higher forward returns (or future vol expansion)

## Signal Definition

| Step | Rule |
|------|------|
| Universe | Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ |
| Expiration | Nearest yfinance expiry with DTE > 2 and ≤ 180 |
| Liquidity filter | `volume > 10` OR `openInterest > 100`; `0.05 < IV < 3.0`; `lastPrice > 0` |
| ATM band | Strikes within ±2% moneyness of spot |
| ATM IV | Median IV of filtered puts; median IV of filtered calls |
| Signal | `iv_skew = put_atm_iv − call_atm_iv` |
| Output | `data/iv_skew_latest.csv` |

## Files

- `main.py` — computes the skew signal on today's yfinance option chains, writes CSV
- `ic_analysis.py` — IC vs 5-day forward returns on the current snapshot (demo; real IC needs daily snapshots)
- `notes.md` — this file: hypothesis, definition, results

## Results

First run on `2026-12-17` (nearest expiry >2 DTE, focus tickers):

| ticker | current_price | dte | call_atm_iv | put_atm_iv | iv_skew | iv_skew_pct | n_calls | n_puts |
|--------|--------------|-----|-------------|------------|---------|-------------|---------|--------|

*(Populated by `main.py` output — see console log above.)*

## IC

- **Real IC:** not available yet — one snapshot of 6 tickers is below `compute_ic`'s 10-observation minimum. Real IC needs daily snapshots accumulated over many sessions.
- `ic_analysis.py` uses `forward_return(ticker, as_of, 5)` from `common/utils.py` to compute 5-day forward returns after the snapshot date and runs Spearman rank IC between `iv_skew` and those returns.

## Caveats

- Nearest expiry may be only a few DTE; IVs there are noisy. A fixed ~30 DTE target would be more stable but removes same-day signal availability on some names.
- Skew depends on which strikes survive the liquidity filter; contract counts vary across tickers.
- yfinance IVs can sit at a 0.0625 floor overnight; treat floor values as stale bounds until an intraday run.

## Future Work

- Persist daily skews to `data/iv_skew_history.json` for Δskew (skew change) signal.
- Pooled IC over accumulated snapshots once ≥10 days exist.
- Compare skew change (Δskew_1d, Δskew_5d) vs forward returns rather than raw level.
