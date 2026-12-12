# VRP with Constant-Maturity IV (alpha_69_vrp_cm)

## Hypothesis

The Variance Risk Premium (VRP = IV² − RV²) measured with **constant-maturity** implied volatility (interpolated to exactly 30 days via total-variance linear interpolation) provides a cleaner cross-sectional signal than nearest-expiry VRP. By fixing the IV horizon at 30d for every name, we remove tenor noise and isolate the true vol risk premium differential across tickers. Cross-sectionally, names with the highest VRP (IV_CM >> RV) should exhibit mean-reverting volatility (short-vol opportunity), while names with the lowest/negative VRP (IV_CM < RV) should see IV rise toward realized vol (long-vol opportunity).

## Signal Definition

**Primary Signal**: `vrp` = IV_CM(30d)² − RV² (variance units)

- **IV_CM(30d)**: ATM IV interpolated to exactly 30-day constant maturity via total-variance linear interpolation (same method as alpha_66)
  - Collect ATM IV at multiple expiries (nearest 6, + far if ≥90d)
  - Convert each to total variance: Var = IV² × T (T in years)
  - Linearly interpolate total variance to target T = 30/365
  - Convert back: IV_CM = √(Var_interp / T)
  - Black-Scholes fallback when yfinance ATM IV floors at 0.0625 (alpha_39 pattern)

- **RV**: Trailing 60-trading-day annualized realized volatility (close-to-close log returns, √252)
  - Same RV window as alpha_65 (60d) for fair comparison

**Secondary Signal**: `vrp_ratio` = VRP / RV² (dimensionless, comparable across vol regimes)

**Cross-Sectional Rank**: `vrp_rank` = rank of VRP across 6 focus tickers (1 = highest VRP = most overpriced vol)

## Rationale

1. **Tenor normalization**: Nearest-expiry ATM IV has variable DTE (e.g., 14d for one name, 42d for another). VRP computed from variable-horizon IV conflates term-structure effects with the true risk premium. Constant-maturity interpolation fixes the IV horizon at 30d for all names.

2. **Total-variance interpolation**: Using IV² × T (total variance) preserves the martingale property of variance. Linear interpolation in total variance space is theoretically sound and matches alpha_66's methodology.

3. **60-day RV window**: Shorter RV windows (20-60d) track recent vol regime better than 252d. alpha_65 established 60d RV as a balanced choice; we adopt the same window.

4. **Black-Scholes fallback**: yfinance floors ATM IV at 0.0625 (1/16) for many names/expires overnight. When detected (IV ≤ 0.0626), we re-derive IV by BS inversion of (bid+ask)/2 mids near ATM (alpha_39 pattern), with lastPrice fallback for stale overnight quotes.

5. **Cross-sectional focus**: 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ) provide a liquid, diverse universe for cross-sectional ranking without ETF-specific noise.

## Implementation

- **Universe**: 6 focus tickers from `common/universe.py`
- **Data source**: yfinance option chains + daily close prices
- **IV computation**: Median ATM IV (±2% moneyness, IV > 5%) per expiry
- **Liquidity filter**: Volume > 10 OR Open Interest > 100; IV in (0.01, 3.0); lastPrice > 0
- **Expiry selection**: All expiries 2 < DTE ≤ 180; use nearest 6 + first ≥90d
- **CM interpolation**: Require at least 2 expiries bracketing 30d ± 15d
- **RV computation**: 60-trading-day trailing log-return std × √252
- **History persistence**: `data/vrp69_cm_history.json` (deduped by date, capped at 130 snapshots)

## Expected Behavior

- **High positive VRP** (vrp_rank = 1): IV_CM significantly exceeds recent RV. Vol premium is rich; mean-reversion suggests IV compression (short-vol bias).
- **Low/negative VRP** (vrp_rank = 6): IV_CM is at or below RV. Vol is cheap relative to recent realization; IV may expand (long-vol bias).
- **Cross-sectional dispersion**: At any time, the 6 tickers will have different VRP levels due to earnings, sector flows, or idiosyncratic risk. Ranking isolates the most extreme names.
- **vrp_ratio**: Dimensionless metric; values > 0.5 indicate IV is > 22% above RV in vol terms; values < -0.5 indicate IV is > 22% below RV.

## Next Steps

1. Accumulate daily snapshots to build time-series (via `collect_snapshots.py`)
2. Compute rolling IC vs 5-day forward returns (this `ic_analysis.py`)
3. Test mean-reversion hypothesis with pooled cross-sectional + time-series IC
4. Compare IC stability vs alpha_65 (nearest-expiry IV + 60d RV) and alpha_61/64 (252d RV)
5. Pre-register tradability test in `validation.py` (delta-hedged straddles or VIX futures)
6. Explore ΔVRP (5-day change) as momentum signal once history accumulates