# alpha_78_vrp_garch — VRP (IV² − GARCH_RV²): IV² − 30d-ahead GARCH(1,1) forecast

## Hypothesis

VRP measures whether current implied volatility (IV) is over- or under-priced relative to realized volatility. A positive VRP (IV > GARCH forecast) implies options are rich (short-vol premium); a negative VRP (IV < GARCH forecast) implies options are cheap (long-vol / cheap-vol).

**Signal = VRP = ATM_IV² − GARCH_RV²** (annualized variance units), computed cross-sectionally across focus tickers.

The GARCH(1,1) model is the standard conditional-volatility model: σ²_{t+1} = ω + α·r_t² + β·σ²_t, fit by Gaussian MLE to ~2 years of daily close-to-close log returns. The forecast used for the benchmark is the average variance of the next 30 trading days, annualized (×252), then sqrt'ed to a 30-day-ahead realized-vol forecast.

Expected alpha: names with IV far below the GARCH-implied realized vol (negative VRP) look cheap for volatility; high positive VRP suggests overpriced vol.

## Method

1. **ATM IV**: median implied vol within ±2% moneyness, IV > 5%, nearest expiration in the 14–60 DTE window. Volume/OI filters: volume > 10 or openInterest > 100; IV > 0.01; IV < 3.0; lastPrice > 0.
2. **GARCH(1,1) fit**: daily log returns from yfinance prices (~730 calendar days), constant mean, Gaussian likelihood MLE via scipy.optimize Nelder–Mead (no `arch` dependency).
3. **GARCH forecast**: E[σ²_{t+h}] = ω·(1−(α+β)^h)/(1−(α+β)) + (α+β)^h·σ²_t for h = 1..30; average over the horizon, annualized (×252) → GARCH_RV (30-day-ahead realized-vol forecast).
4. **VRP = ATM_IV² − GARCH_RV²** (both in annualized variance units). Also reports VRP ratio = VRP / GARCH_RV².
5. Forward returns: 5-day close-to-close forward returns from common.utils.
6. IC: Spearman rank correlation between VRP (or VRP ratio) and 5-day forward returns.

## Results

First run 2026-12-22 (pending actual numbers):
- All six tickers processed (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ).
- ATM IV floored at 0.0625 for most tickers (overnight yfinance IV floor), so VRP is dominated by GARCH forecast differences.
- IC pending (needs 5 forward trading days after the signal date).
- Daily history persisted to data/vrp_garch_history.json (max 120 days) for future ΔVRP / pooled IC work.

## Distinctness from other VRP alphas

- alpha_39: HAR forecast (daily/weekly/monthly components, Corsi 2009)
- alpha_60: HAR forecast (β≈(0.3, 0.3, 0.3) long-memory structure)
- alpha_65: trailing 60-day RV (realized, not forecast)
- alpha_61/64: trailing 252-day RV (realized, not forecast)
- alpha_69/73: constant-maturity IV tenor interpolation (VRP from IV only)
- alpha_04/59: simple trailing-RV VRPs
- This alpha: GARCH(1,1) conditional-volatility model (ω, α, β estimated per ticker) + 30-day-ahead multi-step average variance forecast.

## Caveats / Next Steps

- Overnight yfinance IV floor (0.0625) depresses ATM IV for most tickers; ATM IV estimates are upper bounds until intraday data exists.
- ~500 log returns per ticker for the GARCH fit; results are noisy per ticker but the cross-sectional rank is what matters.
- 6 tickers is a small cross-section; IC computed from 6 observations is noisy.
- Future work: pool daily snapshots for rolling IC; add ΔVRP (change in GARCH forecast) as a dynamics signal; compare against trailing-RV VRPs.

## Files

- `main.py` — computation, writes `data/vrp_garch_latest.csv` + `data/vrp_garch_history.json`
- `ic_analysis.py` — IC testing against forward returns
