# IV Term Structure Slope — Cross-Sectional ATM IV Curve Slope (CM 14/30/60d)

## Hypothesis
When the constant-maturity ATM IV curve is steep (IV_14d >> IV_60d, negative slope), near-term stress is priced in relative to longer-term fear. Such transient stress mean-reverts, so tickers with the steepest front-end slope (most negative slope_14_60) should underperform over the next 5 trading days.

## Methodology
1. **Universe**: 6 focus tickers — AAPL, MSFT, GOOGL, AMZN, SPY, QQQ  
2. **Skew per expiry**: For each expiration chain:  
   - OTM puts: median IV of strikes at 85-95% moneyness (IV > 5%)  
   - OTM calls: median IV of strikes at 105-115% moneyness (IV > 5%)  
   - `skew = put_IV_OTM - call_IV_OTM`  
   - ATM IV: median IV of strikes within ±2% moneyness (IV > 5%)  
3. **Liquidity filter**:  
   - `(volume > 10) | (openInterest > 100)`  
   - IV in (0.01, 3.0)  
   - `lastPrice > 0`  
4. **Constant-maturity interpolation**:  
   - Total variance `w = IV² × T` linearly interpolated to 14d, 30d, 60d  
   - Skew interpolated in skew space (linear)  
   - Normalized slope: `slope_14_60 = (skew_60 - skew_14) / iv_60`  
   - `slope_14_30 = (skew_30 - skew_14) / iv_60`  
   - `slope_30_60 = (skew_60 - skew_30) / iv_60`  
5. **Rank**: Cross-sectional rank on `slope_14_60` (1 = most negative = steepest front-end fear)  
6. **History**: Daily `slope_14_60` appended to `data/iv_term_slope_cross_history.json` (max 120 days)

## Outputs
- Live snapshot: `data/iv_term_slope_cross_latest.csv`  
- History: `data/iv_term_slope_cross_history.json`  
- Code: `main.py` (computation), `ic_analysis.py` (5d forward-return IC), `notes.md` (this file)

## Known Limitations
1. **Single-day snapshot**: This is a snapshot, not a validated signal. Real evidence requires ≥10 daily snapshots pooled over time.  
2. **Term structure noise**: Near-term expirations (14d) may be contaminated by earnings events or thin trading.  
3. **Weekend floors**: yfinance often floors ATM IV at 0.0625 on weekends, depressing short-dated IVs.  
4. **No look-ahead**: Returns are computed from close-to-close after the signal date — no future data used.

## Outputs
- `data/iv_term_slope_cross_latest.csv`: Cross-sectional rank + slope values  
- `data/iv_term_slope_cross_history.json`: Daily slope values for Δslope and pooled IC analysis  
- `main.py`: Computes ATM IV, builds IV proxy history, computes slopes, ranks cross-sectionally  
- `ic_analysis.py`: Computes IC vs 5-day forward returns, simulates rolling IC for demo

## Next Steps
1. Run daily via cron to accumulate snapshots  
2. Compute rolling IC after 30+ days of data  
3. Test against VIX futures or straddle returns (not yet scored)  
4. Add earnings filter to exclude expiration dates containing earnings