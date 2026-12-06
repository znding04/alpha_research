# VRP Cross-Sectional Slope

## Signal Description

### Core Idea

Compute VRP (Variance Risk Premium = IV² − RV²) for each focus ticker, then compute the **cross-sectional slope** of VRP across the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ).

### Why this is novel

- Existing VRP alphas (04, 21, 38, 39, 41, 52, 53, 55, 59, 60, 61) compute VRP level per ticker
- Alpha_61 computes VRP across tickers but without time-series slope (static snapshot)
- This signal adds **temporal dynamics**: computes VRP slope over time to capture mean-reversion pressure
- Adds forward-looking aspect: slope indicates which names are experiencing stronger/weaker volatility risk premium
- Distinct from alpha_61 (snapshot) and alpha_62 (skew dynamics)

### Technical Details

- VRP = IV² - RV² (ATM IV, 30-day close-to-close RV)
- ATM IV: nearest 14-60 DTE expiration, ±5% moneyness filter, IV > 5%
- RV: 252-day close-to-close realized vol, 60d min-period floor
- Cross-sectional slope: linear regression of VRP across tickers over time (time-series slope)
- 5-day slope change = slope(t) - slope(t-5)
- Primary output: cross-sectional VRP slope (per ticker) + 5-day slope change

### Output

- `data/vrp_cross_slope_latest.csv` (daily)
- `data/vrp_cross_slope_history.json` (persistent history)
- `notes.md` (hypothesis, results, IC analysis)
- `ic_analysis.py` (IC testing against forward returns)
