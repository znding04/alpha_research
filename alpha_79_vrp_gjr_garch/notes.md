# alpha_79_vrp_gjr_garch — VRP with GJR-GARCH(1,1) Leverage Effect

## Hypothesis
Standard GARCH(1,1) (alpha_78) treats positive and negative return shocks symmetrically.
Equity markets exhibit a **leverage effect** (Black 1976): negative shocks increase future
volatility more than positive shocks of the same magnitude. The GJR-GARCH(1,1) model
(Glosten, Jagannathan, Runkle 1993) captures this via an asymmetric term:

    σ²_{t+1} = ω + α·ε_t² + γ·ε_t²·I[ε_t < 0] + β·σ²_t

where `γ > 0` quantifies the extra volatility following negative returns. Persistence is
`α + γ/2 + β` (expected squared shock under symmetry).

We forecast 30-day average realized variance from the fitted GJR-GARCH, compute
**VRP = ATM_IV² − GJR_RV²**, and rank cross-sectionally across the 6 focus tickers.
A more accurate RV forecast should sharpen the VRP signal → stronger IC.

## Signal Construction
1. **ATM IV**: Nearest liquid expiry in 14–60 DTE (target 30 DTE), median IV of
   strikes within ±2% moneyness, min IV 5% to filter stale quotes.
2. **GJR-GARCH(1,1) fit**: ~2 years of daily log returns (~500 obs), Gaussian MLE
   via Nelder–Mead. Parameters: ω, α, γ, β with constraints ω>0, α,γ,β≥0,
   persistence < 0.999.
3. **Forecast**: 30-day average annualized vol from recursive multi-step forecast
   using the fitted persistence `p = α + γ/2 + β`.
4. **VRP**: `IV² − GJR_RV²`. Positive = IV rich vs GJR forecast (short-vol bias).
5. **History**: Daily snapshots persisted to `data/vrp_gjr_garch_history.json`
   (rolling 120 days) for future ΔVRP and IC work.

## Expected Results
- **γ > 0** for most/all tickers (leverage effect present).
- **Sharper IC** vs alpha_78 (symmetric GARCH) because GJR reacts more strongly
  to recent drawdowns, better tracking the actual forward realized vol path.
- **Cross-sectional rank IC** (pooled) ideally > |0.05| with IR > 0.5.

## Files
- `main.py` — compute signal, save `data/vrp_gjr_garch_latest.csv` + history
- `ic_analysis.py` — score pooled & daily IC against forward 5d returns
- `notes.md` — this file

## Distinct From
| Alpha | Forecast Method | Asymmetry |
|-------|----------------|-----------|
| 78    | GARCH(1,1) symmetric | ❌ |
| 60    | HAR daily/weekly/monthly | ❌ |
| 39    | EWMA λ=0.94 | ❌ |
| 69/73 | Constant-maturity IV tenors | ❌ |
| 04/21/23/33/38/41/52/53/59/61/64/65 | Trailing RV windows | ❌ |
| **79** | **GJR-GARCH(1,1) — asymmetric** | ✅ **γ > 0 leverage effect** |

## Run
```bash
python3 alpha_79_vrp_gjr_garch/main.py
python3 alpha_79_vrp_gjr_garch/ic_analysis.py
```

## Next Steps
- Accumulate ~30+ daily snapshots for meaningful IC.
- Test ΔVRP (day-over-day VRP change) as momentum signal.
- Compare IC head-to-head with alpha_78 on same dates.
- Explore γ as a cross-sectional signal: high γ tickers may overreact to drawdowns.
