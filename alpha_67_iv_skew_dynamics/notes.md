# alpha_67_iv_skew_dynamics — IV Skew Dynamics (CM Δskew_5d)

## Hypothesis

Put-call skew spikes when hedge demand surges: investors overpay for downside
protection, lifting OTM put IV above OTM call IV. If that fear is transient,
skew *falls* over the following days as the stress premium unwinds. Names whose
skew is falling fastest should therefore outperform over the next 5 trading
days (fear-unwind / skew-mean-reversion).

**Primary signal = Δskew_5d**, the 5-snapshot change in the constant-maturity
~30d fixed-moneyness skew, cross-sectionally ranked over the 6 focus tickers
(rank 1 = fastest-falling skew). Expected sign: IC(Δskew_5d → 5d forward
return) < 0. The skew **level** is reported alongside (rank 6 = highest
put premium) but the change is the tradable hypothesis.

## Method

1. For each focus ticker (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ), fetch the chain
   at up to 7 expiries (nearest 6 plus the first expiry ≥30 DTE), DTE in (2, 180].
   Liquidity filter: volume > 10 or openInterest > 100, with the alpha_01 int64
   `fillna(0).astype(int)` fix; strikes restricted to moneyness 0.75–1.30.
2. **Effective IV per contract**: yfinance IV when it is off its 0.0625 floor;
   otherwise IV is re-derived by Black-Scholes inversion of (bid+ask)/2 mids
   (lastPrice fallback overnight — the alpha_66/alpha_39 pattern). This matters:
   on overnight runs yfinance pins most IVs at exactly 0.0625, which would
   flatten every smile to skew ≈ 0.
3. **Wing IVs by smile interpolation**: put wing = interpolated IV at 95%
   moneyness (puts only), call wing = IV at 105% moneyness (calls only),
   linearly interpolated in log-moneyness over the liquid smile.
4. **Constant maturity**: each wing IV at each expiry becomes total variance
   `IV²·T` and is interpolated to exactly 30 DTE (alpha_66 discipline), then
   converted back. `skew_30d_cm = put_iv_cm − call_iv_cm`. Fallback when the
   curve cannot bracket 30d: nearest-expiry skew (recorded in `method`).
5. `delta_skew_1d` / `delta_skew_5d` vs persisted daily history
   (`data/iv_skew_dyn67_history.json`), once ≥1 / ≥5 prior snapshots exist.
6. IC: Spearman rank IC of skew level and Δskew vs 5-day forward close-to-close
   returns (`common.utils.forward_return`), no look-ahead.

Distinct from alpha_54 (nearest-expiry 95/105 skew + 5d change; no CM
interpolation, no BS fallback), alpha_56 (near/far 25Δ skew change), and
alpha_62 (OLS smile-slope change).

## Results

First run 2026-12-10 (02:07 ET, overnight), all 6 tickers via `cm30`:

| Ticker | skew_30d_cm | put_iv_cm | call_iv_cm | level rank |
|---|---|---|---|---|
| GOOGL | +0.0322 | 0.3969 | 0.3647 | 1 |
| MSFT | +0.0517 | 0.3891 | 0.3374 | 2 |
| AAPL | +0.0657 | 0.2720 | 0.2063 | 3 |
| QQQ | +0.0813 | 0.3120 | 0.2307 | 4 |
| AMZN | +0.0852 | 0.4148 | 0.3296 | 5 |
| SPY | +0.1020 | 0.2328 | 0.1308 | 6 |

- SPY carries the richest put premium (+0.1020); GOOGL the flattest smile.
- Δskew_1d/5d are NaN on the first run by construction — they populate once
  daily snapshots accumulate in `data/iv_skew_dyn67_history.json`.
- IC pending: forward returns need 5 trading days after 2026-12-10
  (`ic_analysis.py` reports "not available yet" correctly today).

**Caveat on magnitudes:** overnight, yfinance IVs sit at the 0.0625 floor, so
wing IVs come from BS inversion of mids/lastPrices. Stale overnight lastPrices
tend to inflate wing IVs (note AMZN/MSFT/GOOGL put IVs ≈ 0.39–0.41), so treat
these levels as upper bounds until an intraday snapshot confirms them.

## Caveats

- 6-ticker cross-section is small; pool snapshots over time before judging.
- Fixed-moneyness wings (95%/105%) are not delta-standardized; names with very
  different IV levels will have different moneyness-to-delta mappings.
- Total-variance interpolation to 30d smooths event humps between expiries by
  design (earnings-driven skew between 30d and the bracketing expiries is
  partially averaged out).

## Files

- `main.py` — computation → `data/iv_skew_dyn67_latest.csv` + history JSON
- `ic_analysis.py` — IC vs 5-day forward returns
