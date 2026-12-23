# Alpha Research

This repo is dedicated exclusively to **alpha signal discovery** — not strategy backtesting.

## Scope

### What goes here ✅
- Predictive features/signal computation (raw alphas)
- Cross-sectional factor research
- Volatility surface / options IV signals
- Factor decomposition analysis
- Signal decay & predictability tests (IC, IR, turnover)
- Data pipelines for alternative data or raw inputs

### What does NOT go here ❌
- Strategy backtests (→ `QuantConnectProjects/`)
- Trading execution rules (entries/exits, stops)
- Portfolio allocation logic
- Performance attribution at portfolio level

## Folder Structure
```
alpha_research/
├── alpha_*/              # One folder per signal
│   ├── main.py           # Live signal from today's yfinance option chains
│   ├── historical.py     # Historical version from CBOE vol indices (where possible)
│   ├── validation.py     # Pre-registered tradability test (design in its docstring)
│   ├── ic_analysis.py    # Forward-return IC on accumulated live snapshots
│   └── notes.md          # Hypothesis, rationale, results
├── common/
│   ├── universe.py       # Ticker universe (12 ETFs + 4 single names) & CBOE index map
│   ├── history.py        # CBOE implied-vol index + price history loader (cached)
│   ├── ic_engine.py      # Shared historical IC engine (cross-sectional & time-series)
│   ├── hedged.py         # Delta-hedged straddle / variance-swap P&L targets
│   ├── vix_futures.py    # CBOE VX settlements → 30d constant-maturity VIX futures returns
│   ├── validation.py     # Shared tradability test: strategies, benchmarks, alpha regression, pass rule
│   ├── instruments.py    # Tradable instruments + cost assumptions (SPY, VIX futures, VIXY, hedged straddles)
│   └── utils.py          # IC helpers, forward returns for live snapshots
├── run_historical.py     # Runs every alpha_*/historical.py → results/ + figures/historical/
├── run_validation.py     # Runs every alpha_*/validation.py → results/VALIDATION.md + figures/validation/ (--selftest)
├── collect_snapshots.py  # Runs every main.py, archives outputs to data/snapshots/<date>/
├── results/              # historical_ic.csv, HISTORICAL.md, VALIDATION.md, validation/
├── figures/              # historical/ (cumulative IC), validation/ (strategy equity curves)
├── data/                 # Latest outputs (gitignored); data/snapshots/ IS versioned
└── README.md
```

## Universe

**Live (option chains):** SPY, QQQ, IWM, DIA, GLD, SLV, TLT, EEM, EWZ, FXI, GDX, USO + AAPL, MSFT, GOOGL, AMZN (`common/universe.py`).

**Historical:** the 17 underlyings with a CBOE 30-day implied-vol index: SPY (VIX), QQQ (VXN), IWM (RVX), DIA (VXD), GLD (GVZ), SLV, TLT, EEM, EWZ, FXI, GDX, USO (OVX), AAPL, AMZN, GOOGL, GS, IBM. Most series start 2009–2011, VIX/TLT 2004. No CBOE index exists for MSFT. SPX-only signals use VIX9D/VIX/VIX3M/VIX6M, SKEW and COR3M.

## Implemented Signals

Status legend (2026-10-20). **Live status**: ✅ signal computes on today's chains · 🔄 needs accumulated snapshots · ⚠️ data issue. **Historical IC**: rank IC of the signal vs the next 21-day return (signal at close t, return from close t+1), Newey-West t-stat. **Delta-hedged IC**: IC vs the return of a daily delta-hedged 30d ATM straddle (vol P&L with price exposure removed; `common/hedged.py`). ✅ = |t| ≥ 2, sign as hypothesized and stable post-2019 · ⚠️ = borderline or wrong sign · ❌ = not significant · n/a = smile/OI signals that need option-chain history (no free historical source). Full grid in [results/HISTORICAL.md](results/HISTORICAL.md). **Tradability test**: pre-registered out-of-sample (2019+) test on a tradable instrument after costs, against benchmark strategies; see [Tradability Validation](#tradability-validation) and [results/VALIDATION.md](results/VALIDATION.md).

| Signal | Folder | Description | Live status | Historical IC (21d fwd return) | Delta-hedged IC | Tradability test |
|---|---|---|---|---|---|---|
| **IV Rank** | `alpha_01_iv_rank/` | ATM IV vs median IV spread across liquid contracts | ✅ Snapshot OK | n/a — needs option-chain snapshots | n/a | n/a |
| **IV Rank Percentile** | `alpha_30_iv_rank_percentile/` | ATM IV percentile vs near-term option-chain range (30d) | ✅ Snapshot OK | n/a — needs accumulated snapshots | not yet tested | n/a |
| **IV Rank Percentile** | `alpha_75_iv_rank_percentile/` | Current ATM IV percentile vs trailing 1-year IV proxy history (yfinance closes → rolling 20-day annualized vol); high percentile = rich vol, low = cheap vol | ✅ Snapshot OK (14 tickers, 2026-12-18; weekend IV floor 0.0625 depresses percentiles to ~0) | n/a — needs accumulated snapshots | not yet tested | n/a |
| **IV Skew Dynamics** | `alpha_02_iv_skew_dynamics/` | 25-delta put-call skew (Black-Scholes delta) at ~30d / ~75d & skew term slope | ✅ Snapshot OK | ❌ **−0.020** (t −0.3), SPY time-series | not yet tested | not tested (historical IC not significant) |
| **IV Skew Dynamics** | `alpha_28_iv_skew_dynamics/` | Cross-sectional 25d put-call IV skew across expirations; near-term skew vs forward returns | ✅ Snapshot OK | ❌ None (new signal) | not yet tested | n/a |
| **IV Term Structure Slope (Refined)** | `alpha_27_iv_term_refined/` | ATM IV term structure slope normalized by near IV (near ~7 DTE, far ~49 DTE or farthest available) — cross-sectional mean-reversion stress signal | ✅ Snapshot OK (16 tickers, 2026-10-30) | n/a — needs accumulated snapshots | not yet tested | not tested |
| **VRP (Variance Risk Premium)** | `alpha_04_vrp/` | IV² − RV² variance risk premium | ✅ Snapshot OK | ❌ **+0.007** (t +0.4), 17-name cross-section | not yet tested | ❌ FAIL — hedged straddles: IC −0.03, gross Sharpe 0.89, break-even cost 0.6% < spreads |
| **IV Rank Percentile** | `alpha_05_iv_rank_percentile/` | Current ATM IV percentile vs 1-year range | ⚠️ Live history synthetic (historical version OK) | ❌ **−0.010** (t −0.6), 17-name cross-section | not yet tested | ❌ FAIL — hedged straddles: OOS IC −0.084 (t −5.0), gross Sharpe 1.35, but break-even cost 0.8% of premium |
| **VRP Term Structure** | `alpha_06_vrp_term_structure/` | VRP slope & curvature across expirations (also covers VRP carry) | ✅ Snapshot OK | ❌ **−0.041** (t −0.6), SPY time-series | not yet tested | not tested (historical IC not significant) |
| **IV Dispersion** | `alpha_07_iv_dispersion/` | Index vs constituent IV spread (SPY/QQQ vs top holdings) | ✅ Snapshot OK (SPY, QQQ only) | ⚠️ **+0.119** (t +1.9), SPY time-series | not yet tested | ❌ FAIL on SPY (= VIX-level timing). Lead: VIX futures alpha +26%/yr (t +1.9, secondary) |
| **Gamma Exposure (GEX)** | `alpha_08_gamma_exposure/` | Net dealer gamma exposure from OI; zero-gamma flip level | ✅ Snapshot OK | n/a — needs option-chain snapshots | n/a | n/a |
| **IV Surface Curvature** | `alpha_09_iv_surface_curvature/` | Quadratic OTM smile fit & 25Δ butterfly at ~30 DTE | ✅ Snapshot OK | n/a — needs option-chain snapshots | n/a | n/a |
| **Vol-of-Vol** | `alpha_11_vol_of_vol/` | Realized vol of ATM IV (20d rolling) | 🔄 Live needs 20d snapshots (historical version OK) | ❌ **+0.028** (t +1.7), 17-name cross-section | not yet tested | not tested (historical IC not significant) |
| **IV Momentum** | `alpha_12_iv_momentum/` | 5-day ATM IV change (also covers removed alpha_22) | ⚠️ Live history placeholder (historical version OK) | ❌ **−0.007** (t −0.9), 17-name cross-section | not yet tested | ❌ FAIL — hedged straddles: OOS IC −0.064 (t −3.7), gross Sharpe 0.52, break-even 0.4% |
| **IV Skew Momentum** | `alpha_13_iv_skew_momentum/` | 5-day change of 25-delta put-call skew | 🔄 Live needs snapshots | ❌ **+0.008** (t +0.1), SPY time-series | not yet tested | not tested (historical IC not significant) |
| **Put/Call OI-Weighted IV Spread** | `alpha_14_iv_smile_asymmetry/` | Volume/OI-weighted put-call IV spread & put/call ratios | ✅ Snapshot OK | n/a — needs option-chain snapshots | n/a | n/a |
| **IV Term Structure Momentum** | `alpha_15_iv_term_momentum/` | Rate of change of IV term structure slope | 🔄 Live needs snapshots | ❌ **−0.007** (t −0.1), SPY time-series | not yet tested | not tested (historical IC not significant) |
| **IV Skew Convexity** | `alpha_16_iv_skew_convexity/` | Tail butterfly convexity (10Δ/5Δ wings) at ~30 DTE | ✅ Snapshot OK (no DIA) | n/a — needs option-chain snapshots | n/a | n/a |
| **IV Rank Percentile (Live Snapshot)** | `alpha_17_iv_rank_percentile/` | Current ATM IV percentile vs 1-year rolling realized vol proxy (yfinance); live main.py snapshot computation | ✅ Snapshot OK | n/a — needs accumulated snapshots | not yet tested | not tested |
| **IV Surface Skewness** | `alpha_19_iv_surface_skewness/` | 3rd/4th moments of IV smile across strikes | ✅ Snapshot OK | n/a — needs option-chain snapshots | n/a | n/a |
|| **VRP Skew** | `alpha_20_vrp_skew/` | Put VRP minus Call VRP (IV²−RV² asymmetry) | ⚠️ IC script uses synthetic back-filled history | n/a — needs option-chain snapshots | n/a | n/a |
|| **VRP Change** | `alpha_21_vrp/` | Day-over-day change in variance risk premium (IV² − RV²) | ✅ Snapshot OK; 🔄 needs 2+ days history for change | n/a — needs snapshots | n/a | n/a |
| **IV Term Structure Slope** | `alpha_48_iv_term_slope/` | Cross-sectional short vs long ATM IV slope (mean-reversion stress signal) | 🔄 Live needs snapshots | n/a — needs accumulated snapshots | not yet tested | not tested |
|| **IV Skew Dynamics (25Δ RR v2)** | `alpha_46_iv_skew_dynamics/` | Cross-sectional 25Δ put-call skew rank (extreme put fear) vs cross-section | ✅ Live snapshot OK | ⚠️ needs ≥10 daily snapshots for stable IC | n/a — needs option-chain snapshots | n/a | n/a |
|| **VRP (Variance Risk Premium) Cross-Sectional** | `alpha_47_vrp/` | VRP = IV² − RV² variance risk premium (cross-sectional rank across 6 focus names); ATM IV from nearest 14–60 DTE, 30d RV | ✅ Snapshot OK | n/a — needs accumulated snapshots | not yet tested | n/a |

||| **Put-Call Parity Residual** | `alpha_22_put_call_parity/` | Put-call parity residual (C−P vs S−Ke^{-(r−q)T}) using traded mid prices; captures borrow-cost / skew anomalies | ✅ Snapshot OK; 4 tickers (after-hours quote limits) | n/a — needs option-chain snapshots | n/a | n/a |
|| **VRP Refined** | `alpha_23_vrp/` | IV² − RV² with 30d RV, cross-section rank (live, 16 tickers); refined over alpha_04 | ✅ Snapshot OK (16 tickers, 2026-10-24) | n/a — needs 30+d daily snapshots for stable IC | not yet tested | not tested |
||| **IV Skew Momentum Refined** | `alpha_24_iv_skew_momentum_refined/` | 5-day change in 25-delta put-call skew using Black-Scholes delta interpolation | ✅ Snapshot OK (13 tickers) | n/a — needs accumulated snapshots | n/a | n/a |
|||| **IV Skew-Term Structure** | `alpha_18_iv_skew_term_structure/` | Combined IV term structure slope + skew slope composite signal (mean reversion) | ✅ Snapshot OK (16 tickers, 2026-10-28) | n/a — needs accumulated snapshots | not yet tested | not tested |
|| **IV Skew Dynamics (refined)** | `alpha_26_iv_skew_dynamics/` | 25Δ put-call skew term slope (OTM put vs OTM call IV at ~30d / ~75d) — live snapshot; preliminary single-day IC +0.436 (noise) | ✅ Snapshot OK (13 tickers, 2026-10-29) | n/a — needs accumulated snapshots | not yet tested (single-day 13-name cross-section, not valid) | not tested |
|| **IV Term Structure Slope (Refined)** | `alpha_27_iv_term_refined/` | ATM IV term structure slope normalized by near IV (near ~7 DTE, far ~49 DTE or farthest available) — cross-sectional mean-reversion stress signal | ✅ Snapshot OK (16 tickers, 2026-10-30) | n/a — needs accumulated snapshots | not yet tested | not tested |
|| **IV Skew Dynamics** | `alpha_35_iv_skew_dynamics/` | Cross-sectional put-call IV skew (±2% moneyness, ~30 DTE) | ✅ Snapshot OK | n/a — needs accumulated snapshots | n/a | n/a |
|| **IV Skew-Term Structure Composite** | `alpha_29_iv_skew_term_structure/` | Combined IV skew + term structure slope interaction; negative = backwardation + steepening skew = stress | ✅ Snapshot OK (15 tickers, 2026-11-01) | n/a — needs accumulated snapshots | not yet tested | not tested |
|| **VRP (EWMA-vol Forecast)** | `alpha_39_vrp_ewma/` | VRP = IV² − E[RV_ewma]² (RiskMetrics λ=0.94 EWMA vol forecast); ATM IV via BS inversion from chain mid prices | ✅ Snapshot OK (16 tickers, 2026-11-13) | n/a — forward returns not yet available for live signal | not yet tested | n/a |
| **VRP Core** | `alpha_41_vrp_core/` | VRP = IV² − trailing 252d RV²; 16-ticker cross-section | ✅ Snapshot OK (16 tickers, 2026-11-14) | n/a — needs accumulated snapshots | not yet tested | not tested |
|| **VRP-Range (Parkinson RV)** | `alpha_44_vrp_range/` | VRP = IV² − Parkinson RV² (range-based realized vol, 60d window); Garman-Klass robustness; 6-name focus cross-section with vrp_rank | ✅ Snapshot OK (16 tickers, 2026-11-17) | n/a — needs accumulated snapshots | not yet tested | not tested |
|| **IV Term-Structure Convexity** | `alpha_45_iv_term_convexity/` | ATM IV term-structure butterfly curvature across ~14d/30d/75d tenors (`IV_mid − 0.5·(IV_short + IV_long)`, IV-normalized); captures humped vs trough curve shape that pure slope measures miss | ✅ Snapshot OK (16 tickers, 2026-11-18) | n/a — needs accumulated snapshots | not yet tested | not tested |
| **IV Skew Dynamics (25δ RR)** | `alpha_42_iv_skew_dynamics/` | 25-delta put-call risk reversal RR25 = IV_put(25Δ) − IV_call(25Δ), BS-delta solved; +5d change from persisted history | ✅ Snapshot OK (16 tickers, 2026-11-15) | n/a — forward returns not yet available for live signal | not yet tested | not tested |
|| **IV Rank Percentile (1Y Snapshot History)** | `alpha_43_iv_rank_percentile_1y/` | ATM IV percentile rank vs true 1-year range built from accumulated daily option-chain snapshots (`data/snapshots/`); high pctl = rich vol (mean-reversion bearish), low pctl = cheap vol | ✅ Snapshot OK (16 tickers, 2026-11-16; percentiles default 0.5 until snapshots accumulate) | n/a — needs ≥30 daily snapshots | not yet tested | not yet tested |
|| **IV Rank Percentile** | `alpha_50_iv_rank_percentile/` | Current ATM IV percentile vs 1-year historical range | ✅ Snapshot OK | n/a — needs accumulated snapshots | not yet tested | n/a |
| **VRP (14–45 DTE, Close-to-Close RV)** | `alpha_52_vrp/` | VRP = IV² − RV²; ATM IV from 14–45 DTE narrow tenor window, 252d close-to-close RV with 60d min-period floor; 6-name focus cross-section | ✅ Snapshot OK | n/a — needs accumulated snapshots | not yet tested | n/a |
| **VRP (IV² − RV², 14–60 DTE)** | `alpha_53_vrp/` | VRP = IV² − RV² cross-sectionally ranked across 6 focus tickers; ATM IV from nearest liquid 14–60 DTE expiration, strict ±2% moneyness filter; 252d RV with 60d min-period floor; VRP + VRP_ratio reported | ✅ Snapshot OK (6 focus tickers) | n/a — needs accumulated snapshots | not yet tested | n/a |
|| **IV Skew Dynamics** | `alpha_54_iv_skew_dynamics/` | Put-call IV skew at ~30 DTE using fixed moneyness (put ≈ 95% spot − call ≈ 105% spot), no BS delta solve; cross-sectional rank over 6 focus tickers + 5-day skew change (Δskew) from persisted history | ✅ Snapshot OK (6 focus tickers) | n/a — needs accumulated snapshots | not yet tested | n/a |
|| **VRP (14–60 DTE, 6‑focus ticker)** | `alpha_55_vrp_focus/` | VRP = IV² − RV² with ATM IV from 14–60 DTE ±2% moneyness, RV 252d with 60d floor, cross‑sectionally ranked over AAPL, MSFT, GOOGL, AMZN, SPY, QQQ | ✅ Snapshot OK (6 focus tickers) | n/a — needs accumulated snapshots | not yet tested | n/a |

||| **IV Term Structure Slope** | `alpha_56_iv_term_slope/` | ATM IV curve slope (near ~7 DTE vs far ~45-60 DTE), normalized by far IV; cross-sectional rank over 6 focus tickers + IC vs 5-day forward returns | ✅ Snapshot OK (4 DTE / 46 DTE, values pending live data) | n/a — needs accumulated snapshots | not yet tested | not tested |
|||| **IV Skew Dynamics (Cross-Skew Δ)** | `alpha_57_iv_skew_dynamics/` | Cross-sectional near (~30 DTE) vs far (~60-90 DTE) 25Δ put-call skew change (Δskew = near_skew − far_skew); cross-sectional rank over 6 focus tickers | ✅ Snapshot OK (6 focus tickers) | n/a — needs accumulated snapshots | not yet tested | not tested |
|| **VRP (IV² − RV²)** | `alpha_61_vrp/` | Variance Risk Premium — ATM IV² − trailing 1-year RV² (252d close-to-close log-return std × √252), cross-sectionally ranked across the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). ATM IV = median IV within ±2% moneyness, IV > 5%, nearest liquid expiration >2 DTE; RV = last-252-day annualized realized vol. Reports VRP (variance units) and VRP_ratio (dimensionless). Live snapshot → `data/vrp61_latest.csv`; main + ic_analysis + notes.md complete. Distinct from simple-trailing-RV VRPs by using a fixed trailing-1-year window and vrp_rank cross-section instead of HAR/forecast variants. | ✅ Snapshot OK | n/a — needs accumulated snapshots | not yet tested | n/a |
|| **IV Smile-Slope Skew Dynamics** | `alpha_62_iv_skew_slope/` | OLS slope of IV vs log-moneyness across all liquid OTM strikes at ~30 DTE (14–60 DTE window); negative slope = steeper put skew. Cross-sectional rank over 6 focus tickers + 5-day slope change (Δslope) from persisted history. Live snapshot → `data/iv_skew_slope_latest.csv`; main + ic_analysis + notes.md complete. Distinct from point-estimate skew alphas by using full-smile regression. | ✅ Snapshot OK | n/a — needs accumulated snapshots | not yet tested | n/a |
| **VRP (IV² − RV², 60-day RV)** | `alpha_65_vrp/` | VRP = IV² − trailing 60-day RV², cross-sectionally ranked across the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ); ATM IV from nearest liquid expiration in 14–60 DTE ±2% moneyness, IV > 5%; RV = 60-trading-day close-to-close log-return std × √252; reports VRP (variance units), VRP_ratio (dimensionless), ATM IV, RV, expiry, DTE, contract count. Distinct from alpha_61 (252-day RV), alpha_59 (20-day RV), and alpha_64 (252-day RV ±5% moneyness) by using a 60-day window. Output → data/vrp65_latest.csv; main + ic_analysis + notes.md complete. | ✅ Snapshot OK (6 focus tickers, 2026-12-08) | n/a — needs accumulated snapshots | not yet tested | n/a |

| **IV Term Structure Slope (Constant Maturity)** | `alpha_66_iv_term_slope_cm/` | ATM IV term-structure slope with total-variance interpolation to fixed 30d/90d constant maturities; slope = ln(IV90^CM/IV30^CM), cross-sectional rank over 6 focus tickers + 5-snapshot Δslope from persisted history. BS-inversion fallback when yfinance IV sits at its 0.0625 floor. Distinct from nearest-expiry slope alphas (48/56/58, 27) by fixing the tenor gap. Output → data/iv_term_slope_cm_latest.csv; main + ic_analysis + notes.md complete. | ✅ Snapshot OK (MSFT −1.17, QQQ −0.91, SPY −0.54 backwardation; AAPL/GOOGL/AMZN at IV floor overnight, 2026-12-09) | n/a — needs accumulated snapshots | not yet tested | not tested |
| **IV Skew Dynamics (CM Δskew)** | `alpha_67_iv_skew_dynamics/` | 5-day change in constant-maturity (~30d) fixed-moneyness put–call skew — skew = IV_put(95%) − IV_call(105%), wing IVs interpolated in log-moneyness then total-variance interpolated to exactly 30d; Δskew_5d cross-sectionally ranked over the 6 focus tickers (level reported alongside). BS-inversion fallback when yfinance IV sits at its 0.0625 floor. Distinct from alpha_54 (nearest-expiry skew, no CM/BS fallback), alpha_56 (25Δ near/far), alpha_62 (OLS smile slope). Output → data/iv_skew_dyn67_latest.csv; main + ic_analysis + notes.md complete. | ✅ Snapshot OK (SPY skew +0.1020 rank 6, GOOGL +0.0322 rank 1; Δskew pending history, 2026-12-10) | n/a — needs accumulated snapshots | not yet tested | not tested |
| **IV Term Structure Slope (CM 7/30/90d)** | `alpha_70_iv_term_structure_cm/` | ATM IV term-structure slope interpolated in total variance to fixed 7d/30d/90d constant maturities — slope = (IV_90d^CM − IV_7d^CM)/IV_30d^CM — cross-sectionally ranked over the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ), plus front slope (7→30d) and back slope (30→90d) decomposition. BS-inversion fallback when yfinance IV sits at its 0.0625 floor. Distinct from alpha_66 (30d/90d log-ratio, no 7d anchor), alpha_27 (~7d/~49d discrete expiries), and nearest-expiry slopes (48/56/58) by fixing all three tenors via CM interpolation. Output → data/iv_term_slope70_latest.csv; history → data/iv_term_slope70_history.json; main + ic_analysis + notes.md complete. | ✅ Snapshot OK (SPY −0.1525 rank 1 backwardation, QQQ −0.1347, AAPL +0.1048 contango rank 6, 2026-12-13) | n/a — needs accumulated snapshots | not yet tested | not tested |
| **IV Skew Term Structure (CM 7/30/90d)** | `alpha_71_iv_skew_term_structure/` | IV skew term-structure slope interpolated to fixed 7d/30d/90d constant maturities — skew_slope = (skew_90d^CM − skew_7d^CM)/IV_30d^CM where skew = put IV (85-95% moneyness) − call IV (105-115% moneyness) — cross-sectionally ranked over the 6 focus tickers, plus front slope (7→30d) and back slope (30→90d) decomposition. Skew linearly interpolated, ATM IV via total variance. BS-inversion fallback when yfinance IV sits at its 0.0625 floor. Distinct from alpha_68/67 (single-maturity skew), alpha_70/66 (ATM IV term slope, not skew term slope), and discrete-expiry skews by fixing all tenors via CM interpolation. Output → data/iv_skew_term71_latest.csv; history → data/iv_skew_term71_history.json; main + ic_analysis + notes.md complete. | ✅ Snapshot OK (weekend quantized IVs; GOOGL +0.1428, AMZN +0.2857 front-end slopes, 2026-12-14) | n/a — needs accumulated snapshots | not yet tested | not tested |
| **VRP Term Dynamics (CM 7/30/90d)** | `alpha_72_vrp_term_dynamics/` | VRP = IV²_CM − RV²_60d across 7d/30d/90d constant maturities (total-variance interpolation); slope = (VRP_90d − VRP_7d)/RV², front/back decomposition + 5d Δslope dynamics from history. BS-inversion fallback at 0.0625 floor. Distinct from alpha_69 (single-tenor VRP level), alpha_70 (IV-only slope), alpha_06 (discrete-expiry VRP slope), alpha_63 (cross-sectional VRP slope, no term structure). Output → data/vrp72_term_dyn_latest.csv; history → data/vrp72_term_dyn_history.json; main + ic_analysis + notes.md complete. | ✅ Snapshot OK (AAPL −1.78 rank 1, SPY −0.63 rank 6, 2026-12-15) | n/a — needs accumulated snapshots | not yet tested | not tested |
| **IV Term Structure Slope (CM 14/30/60d)** | `alpha_76_iv_term_slope_cross/` | ATM IV term-structure slope interpolated in total variance to fixed 14d/30d/60d constant maturities — slope_14_60 = (IV_60d_CM − IV_14d_CM) / IV_30d_CM — cross-sectionally ranked over 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ), plus front slope (14→30d) and back slope (30→60d) decomposition. BS-inversion fallback at 0.0625 floor. Distinct from alpha_66 (30d/90d log-ratio) and alpha_70 (7d/30d/90d slope) by fixing nearer tenors at 14d/30d/60d. Output → data/iv_term_slope_cross_latest.csv; history → data/iv_term_slope_cross_history.json; main + ic_analysis + notes.md complete. | ✅ Snapshot OK (GOOGL slope −0.1474 rank 1 backwardation, MSFT +0.0717 rank 6 contango, 2026-12-19) | n/a — needs accumulated snapshots | not yet tested | not tested |
**Removed duplicates**


## Historical Analysis

Run `python3 run_historical.py` (add `--refresh` to re-download data). Each alpha with a `historical.py` is rebuilt daily from CBOE implied-vol indices, then scored against forward returns (does it predict price?) and forward changes in the underlying's 30d IV (does it predict vol?).

| Alpha | Kind | Hyp. | IC (21d ret) | t | IC post-2019 | IC (21d ΔIV) | t | Verdict |
|---|---|---|---|---|---|---|---|---|
| alpha_02_iv_skew_dynamics | ts | + | -0.020 | -0.3 | -0.121 | +0.124 | +2.0 | ❌ not significant |
| alpha_03_iv_term_structure | ts | − | -0.195 | -2.8 | -0.255 | +0.431 | +6.1 | ✅ significant, as hypothesized |
| alpha_04_vrp | cs | + | +0.007 | +0.4 | +0.035 | -0.144 | -9.5 | ❌ not significant |
| alpha_05_iv_rank_percentile | cs | + | -0.010 | -0.6 | -0.002 | -0.353 | -24.8 | ❌ not significant |
| alpha_06_vrp_term_structure | ts | − | -0.041 | -0.6 | -0.072 | +0.018 | +0.3 | ❌ not significant |
| alpha_07_iv_dispersion | ts | + | +0.120 | +1.9 | +0.213 | -0.252 | -4.0 | ❌ not significant |
| alpha_11_vol_of_vol | cs | − | +0.028 | +1.7 | -0.005 | +0.003 | +0.2 | ❌ not significant |
| alpha_12_iv_momentum | cs | − | -0.007 | -0.9 | -0.008 | -0.142 | -16.3 | ❌ not significant |
| alpha_13_iv_skew_momentum | ts | − | +0.008 | +0.1 | +0.015 | +0.018 | +0.3 | ❌ not significant |
| alpha_15_iv_term_momentum | ts | + | -0.007 | -0.1 | +0.002 | +0.132 | +1.9 | ❌ not significant |

**Key findings**
- **The best candidate, the IV term structure (alpha_03), failed a pre-registered tradability test.** It predicts index returns (IC −0.19 at 21d, t −2.8) and delta-hedged straddle returns (IC +0.13 at 1d, t +8), but the return IC is mostly the VIX level, and on VIX futures (2019–2026 out-of-sample, after costs) its timing strategy is a near-copy of futures-basis timing (beta 1.00) with no significant extra return (+5%/yr, t +1.3). VIX futures lose money in every signal quintile, so the signal ranks losses rather than finding gains. Verdict: real information about volatility, but already priced; not a valid alpha. Details: `alpha_03_iv_term_structure/notes.md`.
- **Implied correlation (alpha_07, COR3M)** is borderline: +0.12 at 21d (t +1.9), +0.07 at 5d with t ≈ 2 across all four index ETFs.
- **VRP, IV percentile, IV momentum, vol-of-vol show no return predictability**, cross-sectionally or per ticker. VRP's cross-sectional IC was negative 2011–2017 and positive since 2021, so it is regime-dependent, not a stable premium.
- **Many signals strongly predict the *change in IV*** (IV percentile −0.35, t −25; IV momentum −0.14; VRP −0.14): high or rising IV falls back. That is ordinary vol mean reversion. It is **not directly tradable**: VIX futures and variance swaps already price the expected reversion (the futures curve slopes toward the mean), so a spot-IV forecast is not a P&L forecast. Testing against VIX-futures or straddle returns is the next step before treating these as vol alphas.

**Caveats:** SPX-only signals are a single time series (~15 years, few independent 21-day periods); persistent signals make their t-stats optimistic. CBOE index IVs are 30-day constant-maturity proxies, not the exact ATM IV the live `main.py` scripts compute. Smile-shape and OI-based alphas (01, 08, 09, 14, 16, 19, 20) have no free historical source; they are scored only as live snapshots accumulate (`collect_snapshots.py`).

## Tradability Validation

An IC is not an alpha. Run `python3 run_validation.py` (all alphas with a `validation.py`) or `python3 run_validation.py --selftest` (a look-ahead signal must pass and a random one must fail; it does). Every test follows the same rule (`common/validation.py`):

1. **Pre-register.** The design (signal, primary instrument, controls, costs) goes in the alpha's `validation.py` docstring *before* any strategy numbers exist. Only the primary test decides; secondary tests are context and cannot be promoted after the fact.
2. **Tradable instrument + costs** (`common/instruments.py`): SPY (1 bp), 30d constant-maturity VIX futures (0.025 vol-pt half-spread), VIXY (5 bp + 3% borrow), or a weekly long/short book of delta-hedged 30d straddles (3% of premium round trip).
3. **Fit only the direction in-sample** (≤ 2018); judge out-of-sample (2019+), 1-day lag.
4. **Pass** = OOS IC with the in-sample sign and |t| ≥ 2, **and** positive OOS alpha (Newey-West t ≥ 2) after regressing on every benchmark (buy & hold / always short, VIX-level timing, futures-basis timing, equal-weight short straddles, IV-level long/short).
5. Report gross returns and the **break-even cost** too, so a failure says how far the signal is from tradable.

Pre-registered test per alpha (design in each `alpha_*/validation.py`, rule in `common/validation.py`). In-sample ≤ 2018-12-31 (only the trade direction is chosen there), out-of-sample ≥ 2019-01-01, after costs, 1-day execution lag. **Pass** = OOS IC with the in-sample sign and |t| ≥ 2, **and** positive OOS alpha (NW t ≥ 2) after regressing on every benchmark strategy. Only the primary test decides; secondary tests are context.

| Alpha | Signal | Test | Instrument | IS IC | OOS IC (t) | OOS alpha /yr (t) | OOS net ret /yr (Sharpe) | OOS gross Sharpe | Break-even cost (assumed) | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| alpha_03_iv_term_structure | IV term structure (VIX3M/VIX − 1) | primary | 30d VIX futures | +0.062 | +0.149 (+3.0) | +6.1% (+1.5) | -9.7% (+0.07) | +0.20 | 0.21% (0.13%) | ❌ FAIL |
| alpha_03_iv_term_structure | IV term structure (VIX3M/VIX − 1) | secondary | VIXY | +0.035 | +0.155 (+3.1) | +5.7% (+1.5) | -6.5% (+0.14) | +0.20 | 0.22% (0.05%) | fail |
| alpha_04_vrp | VRP (IV² − RV²) | primary | delta-hedged straddles (15 names) | -0.023 | -0.030 (-2.0) | -149.5% (-5.0) | -72.2% (-3.54) | +0.89 | 0.61% (3.00%) | ❌ FAIL |
| alpha_04_vrp | VRP (IV² − RV²) | secondary | 30d VIX futures | -0.090 | -0.023 (-0.5) | -8.1% (-0.5) | -16.2% (-0.05) | +0.06 | 0.07% (0.13%) | fail |
| alpha_05_iv_rank_percentile | IV percentile (252d) | primary | delta-hedged straddles (15 names) | -0.055 | -0.083 (-5.0) | -120.6% (-5.4) | -68.6% (-3.57) | +1.35 | 0.82% (3.00%) | ❌ FAIL |
| alpha_05_iv_rank_percentile | IV percentile (252d) | secondary | 30d VIX futures | -0.070 | -0.086 (-1.7) | -13.6% (-2.0) | -27.3% (-0.30) | -0.21 | -0.30% (0.13%) | fail |
| alpha_07_iv_dispersion | SPX implied correlation (COR3M) | primary | SPY | +0.107 | +0.112 (+2.2) | +2.0% (+0.9) | +2.3% (+0.22) | +0.25 | 0.11% (0.01%) | ❌ FAIL |
| alpha_07_iv_dispersion | SPX implied correlation (COR3M) | secondary | 30d VIX futures | -0.145 | -0.157 (-3.1) | +26.0% (+1.9) | +4.0% (+0.34) | +0.42 | 0.67% (0.13%) | fail |
| alpha_12_iv_momentum | IV momentum (5d) | primary | delta-hedged straddles (15 names) | -0.036 | -0.064 (-3.7) | -167.5% (-4.1) | -76.6% (-3.20) | +0.52 | 0.42% (3.00%) | ❌ FAIL |
| alpha_12_iv_momentum | IV momentum (5d) | secondary | 30d VIX futures | -0.099 | -0.076 (-1.5) | -2.5% (-0.2) | -10.3% (+0.04) | +0.23 | 0.15% (0.13%) | fail |

IC horizon: 5d forward return for timing tests, one 5-day period for cross-section tests. Break-even cost = OOS gross mean return / mean turnover: the cost per unit traded (fraction of notional; of straddle premium for the panel, round trip) at which the net return is zero. Grids: `results/validation/`. Charts: `figures/validation/`.

**Findings (2026-10-20): no alpha passes.**
- **IV mean reversion is real in option P&L but costs too much to trade weekly.** IV percentile (alpha_05) ranks next-week hedged-straddle returns across names (OOS IC −0.084, t −5.0) and earns +41%/yr gross (Sharpe 1.35), but needs round-trip straddle costs below 0.8% of premium. A lower-turnover version with real bid/ask is the next test.
- **Implied correlation (alpha_07) is the best lead.** On SPY it is just VIX-level timing. On VIX futures (secondary test) it beats VIX-level, futures-basis and always-short strategies by +26%/yr (t +1.9 OOS, +2.9 full sample), and it is not the futures basis in disguise. It needs a fresh pre-registered test on forward data before it can count.
- **alpha_03's term structure** is the futures basis in disguise (rejected 2026-10-18; confirmed by the pipeline).

## Alpha Development Workflow

1. **Hypothesis**: Write `notes.md` with the idea, why it should work, expected decay
2. **Compute**: Generate signal values on a universe of securities over time
3. **Rank**: Cross-sectionally rank instruments by signal strength
4. **Test**: Compute IC, IR, half-life of predictive power (`historical.py` → `run_historical.py`)
5. **Validate**: Pre-register a tradability test (`validation.py` → `run_validation.py`); only a pass counts as an alpha
6. **Document**: Record pass/fail, edge cases, look-ahead risks

## Key Files
- `common/ic_engine.py` — the single IC methodology used for all historical results
- `common/validation.py` — the single tradability test and pass rule; `common/instruments.py` — instruments and costs
- `common/history.py` — historical data (CBOE + yfinance), cached in `data/history/`
- `common/utils.py` — IC helpers and forward returns for live snapshots

## Notes
- All alphas must be tested against look-ahead bias
- Use forward-looking returns only (no peeking into future bars)
- Prefer daily resolution unless intraday alpha requires otherwise

## New Signals Added (2026-11-20)

- **VRP Cross-Sectional (`alpha_47_vrp/`)**: Variance Risk Premium — ATM IV² − 30-day RV², cross-sectionally ranked across the 6 focus names (AAPL, SPY, QQQ, MSFT, GOOGL, AMZN). ATM IV from nearest liquid expiration in 14–60 DTE, volume-weighted across strikes within ±5% moneyness; RV from 30-day trailing log returns annualized with √252. Output → `data/vrp_latest.csv`. main + ic_analysis + notes.md complete.

## New Signals Added (2026-11-15)

- **IV Skew Dynamics (25-delta risk reversal)** (`alpha_42_iv_skew_dynamics/`): 25-delta put-call risk reversal RR25 = IV_put(25Δ) − IV_call(25Δ), with 25-delta strikes solved via Black-Scholes delta root-finding against chain-interpolated IV (moneyness fallback when solve fails). Tracks RR25 level cross-sectionally and 5-day change from persisted history (`data/iv_skew_dynamics_42_history.json`). Live snapshot → `data/iv_skew_dynamics_42_latest.csv`. main + ic_analysis + notes.md complete.

## New Signals Added (2026-11-18)

- **IV Term-Structure Convexity** (`alpha_45_iv_term_convexity/`): ATM IV term-structure butterfly curvature — `curvature = IV_mid − 0.5·(IV_short + IV_long)` across ~14d/30d/75d tenors, normalized by `IV_mid` for cross-section comparability. Distinct from the pure-slope alphas (03/25/27/37) because it captures a humped/trough curve shape that slope alone cannot: positive curvature = rich mid-tenor belly (event risk priced into the belly), negative = cheap belly (smooth contango). Cross-sectional `curvature_rank` over the 6 focus names (AAPL, SPY, QQQ, MSFT, GOOGL, AMZN). Live snapshot → `data/iv_term_convexity_latest.csv`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix already in place).

## New Signals Added (2026-11-17)

- **VRP-Range (Parkinson realized vol)** (`alpha_44_vrp_range/`): Variance Risk Premium with a range-based realized-vol benchmark instead of the usual close-to-close RV — `VRP_range = ATM_IV² − RV_parkinson²` over a 60d OHLC window, with Garman-Klass as a robustness check. Distinct from every prior VRP alpha (01/04/21/23/33/34/38/39/41), all of which use close-to-close RV; the range estimator is ~5x more efficient and robust to overnight gaps. Cross-sectional `vrp_rank` over the 6 focus names (AAPL, SPY, QQQ, MSFT, GOOGL, AMZN). Live snapshot → `data/vrp_range_latest.csv`; main + ic_analysis + notes.md complete.

## New Signals Added (2026-11-16)

- **IV Rank Percentile (1-Year Snapshot History)** (`alpha_43_iv_rank_percentile_1y/`): ATM IV percentile rank vs true 1-year historical range built from accumulated daily option-chain snapshots in `data/snapshots/`; high percentile → IV rich vs history (short vol / bearish), low percentile → IV cheap (long vol / bullish). Lives at `data/iv_rank_percentile_1y_latest.csv`. main + ic_analysis + notes.md complete.

## New Signals Added (2026-11-14)

- **VRP Core (IV² − RV²) cross-sectional alpha** (`alpha_41_vrp_core/`): Variance Risk Premium — IV² minus trailing 252-day realized vol squared, computed per ticker. Live snapshot → `data/vrp_core_latest.csv`.



## New Signals Added (2026-11-13)
- **VRP with EWMA-vol Forecast** (alpha_39_vrp_ewma/): VRP = IV² − E[RV_ewma]², where E[RV_ewma] is the RiskMetrics λ=0.94 EWMA forecast of next ~30-day annualized realized vol. ATM IV recovered via Black-Scholes inversion from option-chain mid prices (yfinance `impliedVolatility` is unreliable on this day). Lives at data/vrp_ewma_latest.csv; main + ic_analysis + notes.md complete.

## New Signals Added (2026-11-12)
- **VRP (Variance Risk Premium)** (alpha_38_vrp/): IV² − RV² variance risk premium — lives at data/vrp_latest.csv; main + ic_analysis + notes.md complete.

## New Signals Added (2026-11-09)
- **IV Skew Dynamics** (alpha_02_iv_skew_dynamics): Put-call 25-delta IV skew change vs forward returns — lives at data/iv_skew_dynamics_latest.csv; main + ic_analysis + notes.md complete.
- IV Skew Dynamics (alpha_31_iv_skew_dynamics/): Put-call 25-delta IV skew change vs forward returns — lives at data/iv_skew_dynamics_latest.csv; main + ic_analysis + notes.md complete.
- **VRP (Variance Risk Premium)** (alpha_36_vrp/): IV^2 − RV^2 variance risk premium — lives at data/vrp_latest.csv; main + ic_analysis + notes.md complete.

## New Signals Added (2026-11-22)

- **VRP Focus** (`alpha_49_vrp_focus/`): VRP = IV² − RV² variance risk premium, cross-sectional across 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ); ATM IV from nearest 14–60 DTE, 30d realized vol from close-to-close returns; main + ic_analysis + notes.md complete.


## New Signals Added (2026-11-24)

- **IV Skew Dynamics (alpha_51)** (`alpha_51_iv_skew_tail/`): Cross-sectional 25-delta put-call risk reversal (RR25 = IV_put(25Δ) − IV_call(25Δ)) at ~30 DTE, solved via Black-Scholes delta root-finding against chain-interpolated IV. Positive RR25 = put skew richer than call skew (downside tail fear); cross-sectional rank over the 6 focus names. Live snapshot → `data/iv_skew_latest.csv`; main + ic_analysis + notes.md complete.

## New Signals Added (2026-11-26)

- **VRP (IV² − RV², 14–60 DTE)** (`alpha_53_vrp/`): Cross-sectional Variance Risk Premium across 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ); ATM IV from nearest liquid 14–60 DTE expiration with strict ±2% moneyness and IV > 5% filter; 252d close-to-close RV with 60d min-period floor; reports VRP (variance units) and VRP_ratio (dimensionless). Live snapshot → `data/vrp53_latest.csv`; main + ic_analysis + notes.md complete.

## New Signals Added (2026-11-27)

- **IV Skew Dynamics (alpha_54)** (`alpha_54_iv_skew_dynamics/`): Put-call IV skew at ~30 DTE using fixed moneyness — `skew = IV(put ≈ 95% spot) − IV(call ≈ 105% spot)` — with no Black-Scholes delta root-finding (transparent, dependency-free, distinct from delta-solved RR25 alphas 02/42/51). Cross-sectional rank over the 6 focus tickers plus a 5-day skew *change* (Δskew) computed from persisted snapshots (`data/iv_skew_54_history.json`) once ≥2 days exist. Positive skew = downside tail fear; rising Δskew = fear building. Live snapshot → `data/iv_skew_54_latest.csv`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix already in place).

## New Signals Added (2026-12-02)

- **VRP (Variance Risk Premium)** (`alpha_59_vrp/`): Classic variance risk premium signal — VRP = ATM_IV² − RV², computed per ticker across the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). ATM IV from nearest liquid expiration with ±5% moneyness filter; RV = 20-trading-day close-to-close realized vol annualized by √252. VRP > 0 → IV overstates RV (short vol premium); VRP < 0 → IV understates RV (rich vol). Cross-sectionally ranked by abs(VRP); VRP_ratio reports magnitude relative to RV². Live snapshot → `data/vrp59_latest.csv`; main + ic_analysis + notes.md complete.

## New Signals Added (2026-12-03)

- **VRP with HAR-RV Forecast** (`alpha_60_vrp_har/`): Variance Risk Premium with Heterogeneous Autoregressive realized-volatility forecast (Corsi 2009) — VRP = ATM_IV² − HAR_RV_forecast², where HAR_RV uses daily/weekly/monthly realized components instead of a simple trailing RV window. ATM IV from nearest liquid expiration with ±5% moneyness filter; HAR-RV forecast from 1d/5d/22d squared-return windows with β≈(0.3, 0.3, 0.3). Live snapshot → `data/vrp60_har_latest.csv`; main + ic_analysis + notes.md complete. Distinct from simple trailing-RV VRPs (04/21/23/33/38/41/52/53/59) by using multi-horizon volatility forecasting.

## New Signals Added (2026-12-05)

- **IV Smile-Slope Skew Dynamics** (`alpha_62_iv_skew_slope/`): OLS regression of IV against log-moneyness across all liquid OTM strikes at ~30 DTE (14–60 DTE window) for the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). Negative slope = steeper put skew (downside tail fear). Distinct from point-estimate skew alphas by using full-smile regression — more robust than a single delta point. Cross-sectional slope rank + 5-day slope change (Δslope) from persisted history. Live snapshot → `data/iv_skew_slope_latest.csv`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified).

## New Signal Added (2026-12-06)

- **VRP Cross-Sectional Slope** (`alpha_63_vrp_cross_slope/`): VRP = ATM_IV² − RV² cross-sectionally regressed on moneyness distance, then 5-day slope change to capture mean-reversion pressure. Tracks which names are experiencing stronger/weaker volatility risk premium and how that distribution shifts over time. Adds temporal dynamics via 5-day ΔVRP from accumulated daily snapshots. Distinct from alpha_61 (static VRP snapshot), alpha_59 (classic VRP per ticker), and alpha_62 (IV smile slope). Computes VRP level, ATM IV, realized vol, VRP ratio, and 5-day VRP change. Output: `data/vrp_cross_slope_latest.csv`. History: `data/vrp_cross_slope_history.json`. Main + ic_analysis + notes.md complete.

## New Signal Added (2026-12-07)

- **VRP Cross-Sectional (Plain VRP Level)** (`alpha_64_vrp/`): Classic Variance Risk Premium — VRP = ATM_IV² − trailing 1-year RV², computed across the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). ATM IV = median IV within ±5% moneyness from nearest liquid expiration in 14–60 DTE window (closest to 30 DTE); RV = 252-day close-to-close log-return std × √252 (60d min-period floor). Reports VRP (variance units), VRP_ratio (dimensionless), ATM IV, RV, expiry, DTE, contract count. Daily VRP persisted to `data/vrp64_history.json` (max 120 days) for future ΔVRP and pooled IC work. Distinct from alpha_61 (fixed ±2% moneyness, no daily persistence), alpha_63 (VRP regressed on moneyness + slope change), and alpha_59 (20-day RV). Output: `data/vrp64_latest.csv`. Main + ic_analysis + notes.md complete.


## New Signal Added (2026-12-08)

- **VRP (IV² − RV², 60-day RV)** (`alpha_65_vrp/`): Variance Risk Premium — ATM_IV² − trailing 60-day realized vol squared, computed per ticker across the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). ATM IV = median IV within ±2% moneyness, IV > 5%, nearest liquid expiration in 14–60 DTE window (closest to 30 DTE); RV = 60-trading-day close-to-close log-return std × √252 (window=60 trading days). Reports VRP (variance units), VRP_ratio (dimensionless), ATM IV, RV, expiry, DTE, contract count. Daily VRP persisted to data/vrp65_history.json (max 120 days) for future ΔVRP and pooled IC work. Distinct from alpha_61 (252-day RV), alpha_59 (20-day RV), and alpha_64 (252-day RV ±5% moneyness) by using a 60-day window. Live snapshot → data/vrp65_latest.csv; main + ic_analysis + notes.md complete.

## New Signal Added (2026-12-09)

- **IV Term Structure Slope (Constant Maturity)** (`alpha_66_iv_term_slope_cm/`): ATM IV term-structure slope interpolated in total variance to fixed 30d/90d constant maturities — `slope = ln(IV_90d^CM / IV_30d^CM)` — cross-sectionally ranked over the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ), plus 5-snapshot Δslope from persisted history (`data/iv_term_slope_cm_history.json`). Distinct from nearest-expiry slope alphas (48/56/58) and alpha_27 (~7d/~49d discrete expiries) by fixing the tenor gap at exactly 30d/90d for every name. When yfinance ATM IV sits at its 0.0625 floor, ATM IV is re-derived by Black-Scholes inversion of (bid+ask)/2 mids (lastPrice fallback overnight, alpha_39 pattern). First run 2026-12-09: MSFT −1.1674, QQQ −0.9083, SPY −0.5430 (backwardation, likely overstated by stale overnight lastPrices); AAPL/GOOGL/AMZN at the IV floor (slope 0.0). Live snapshot → `data/iv_term_slope_cm_latest.csv`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`).

## New Signal Added (2026-12-10)

|| **IV Skew Dynamics (CM Δskew)** | `alpha_67_iv_skew_dynamics/` | 5-day change in constant-maturity (~30d) fixed-moneyness put-call skew — `skew = IV_put(95% moneyness) − IV_call(105% moneyness)` — cross-sectionally ranked over the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ), with Δskew_1d, skew level, and ranks reported. Wing IVs are interpolated in log-moneyness across strikes, then total-variance interpolated to exactly 30d (alpha_66 CM discipline); BS-inversion fallback on floored yfinance IVs. Distinct from alpha_54 (nearest-expiry 95/105 skew + 5d change, no CM interpolation or BS fallback), alpha_56 (near/far 25Δ skew change), alpha_62 (OLS smile-slope change). First run 2026-12-10: SPY skew +0.1020 (level rank 6), AMZN +0.0852, QQQ +0.0813, AAPL +0.0657, MSFT +0.0517, GOOGL +0.0322 (rank 1); Δskew_1d/5d NaN until ≥2/≥6 daily snapshots accumulate (history → `data/iv_skew_dyn67_history.json`). Overnight stale lastPrices likely inflate wing IVs — treat levels as upper bounds until an intraday run. Live snapshot → `data/iv_skew_dyn67_latest.csv`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`). |
|| **IV Skew Dynamics (Fixed Moneyness, Cross-Sectional)** | `alpha_68_iv_skew_dynamics/` | Put-call IV skew at ~30 DTE using fixed moneyness — `skew = median IV(puts, 80–120% moneyness) − median IV(calls, 80–120% moneyness)`, `skew_norm = skew / ATM_IV` — cross-sectionally ranked over the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). Tries multiple expirations in 20–45 DTE window for robustness; lenient liquidity filters (vol > 5 or OI > 50); 25d skew approximation (95% put − 105% call) also reported. Positive skew = downside tail fear. Distinct from alpha_54 (strict ±5% moneyness, nearest expiry only, ±5% filter) by wider moneyness band (80–120%), multi-expiry fallback, and skew_norm for cross-ticker comparability. First run 2026-12-11: AMZN skew_norm +1.99 (rank 6), AAPL/MSFT/GOOGL/SPY +1.00 (rank 2-5), QQQ 0.00 (rank 1). Live snapshot → `data/iv_skew_dynamics68_latest.csv`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified). |

## New Signal Added (2026-12-11)

- **IV Skew Dynamics (Fixed Moneyness, Cross-Sectional)** (`alpha_68_iv_skew_dynamics/`): Put-call IV skew at ~30 DTE using fixed moneyness — `skew = median IV(puts, 80–120% moneyness) − median IV(calls, 80–120% moneyness)`, `skew_norm = skew / ATM_IV` — cross-sectionally ranked over the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). Tries multiple expirations in 20–45 DTE window for robustness; lenient liquidity filters (vol > 5 or OI > 50); 25d skew approximation (95% put − 105% call) also reported. Positive skew = downside tail fear. Distinct from alpha_54 (strict ±5% moneyness, nearest expiry only, ±5% filter) by wider moneyness band (80–120%), multi-expiry fallback, and skew_norm for cross-ticker comparability. First run 2026-12-11: AMZN skew_norm +1.99 (rank 6), AAPL/MSFT/GOOGL/SPY +1.00 (rank 2-5), QQQ 0.00 (rank 1). Live snapshot → `data/iv_skew_dynamics68_latest.csv`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified).

## New Signal Added (2026-12-12)

- **VRP with Constant-Maturity IV (alpha_69_vrp_cm/)**: Variance Risk Premium using ATM IV interpolated to exactly 30-day constant maturity via total-variance linear interpolation — `VRP = IV_CM(30d)² − RV²` with 60-day trailing realized vol. Cross-sectionally ranked over the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). BS-inversion fallback when yfinance ATM IV floors at 0.0625 (alpha_39 pattern). Distinct from alpha_65 (nearest-expiry IV + 60d RV) and alpha_61/64 (252d RV) by fixing the IV horizon at 30d for every name, removing tenor noise. First run 2026-12-12: MSFT VRP +0.0558 (rank 1), AAPL +0.0303 (rank 2), AMZN +0.0159 (rank 3), SPY −0.0029 (rank 4), GOOGL −0.0130 (rank 5), QQQ −0.0290 (rank 6). Live snapshot → `data/vrp69_cm_latest.csv`; history → `data/vrp69_cm_history.json`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`).

## New Signal Added (2026-12-13)

- **IV Term Structure Slope (Constant Maturity 7/30/90d)** (`alpha_70_iv_term_structure_cm/`): ATM IV term-structure slope interpolated in total variance to fixed 7d/30d/90d constant maturities — `slope = (IV_90d^CM − IV_7d^CM)/IV_30d^CM` — cross-sectionally ranked over the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ), plus front slope (7→30d) and back slope (30→90d) decomposition. BS-inversion fallback when yfinance IV sits at its 0.0625 floor. Distinct from alpha_66 (30d/90d log-ratio, no 7d anchor), alpha_27 (~7d/~49d discrete expiries), and nearest-expiry slopes (48/56/58) by fixing all three tenors via CM interpolation. First run 2026-12-13: SPY slope −0.1525 (rank 1, most backwardated), QQQ −0.1347, MSFT −0.0286, GOOGL −0.0083, AMZN −0.0016, AAPL +0.1048 (rank 6, contango). Front-end slope dominates the backwardation in SPY/QQQ (slope_7_30 ≈ −0.13/−0.10, back slope near flat) — a near-term stress kink. Live snapshot → `data/iv_term_slope70_latest.csv`; history → `data/iv_term_slope70_history.json`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`).

## New Signal Added (2026-12-14)

- **IV Skew Term Structure (Constant Maturity 7/30/90d)** (`alpha_71_iv_skew_term_structure/`): IV skew term-structure slope interpolated to fixed 7d/30d/90d constant maturities — `skew_slope = (skew_90d^CM − skew_7d^CM)/IV_30d^CM` where skew = put IV (85-95% moneyness) − call IV (105-115% moneyness) — cross-sectionally ranked over the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ), plus front slope (7→30d) and back slope (30→90d) decomposition. Skew linearly interpolated, ATM IV via total variance. BS-inversion fallback when yfinance IV sits at its 0.0625 floor. Distinct from alpha_68/67 (single-maturity skew level/change), alpha_70/66 (ATM IV term slope, not skew term slope), and discrete-expiry skews (alpha_02/26/28) by fixing all tenors via CM interpolation and measuring how downside fear varies across maturities. First run 2026-12-14 (weekend, quantized IVs): all skew slopes ≈ 0.0 due to yfinance weekend floors (0.0625/0.125); GOOGL front slope +0.1428, AMZN +0.2857 suggest slightly steeper 30d skew. Signal logic verified (7 expirations, 59-331 contracts/ticker). Live snapshot → `data/iv_skew_term71_latest.csv`; history → `data/iv_skew_term71_history.json`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`).


## New Signal Added (2026-12-15)
- **VRP with Constant-Maturity IV (alpha_69_vrp_cm/)**: Variance Risk Premium using ATM IV interpolated to exactly 30-day constant maturity via total-variance linear interpolation —  with 60-day trailing realized vol. Cross-sectionally ranked over the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). BS-inversion fallback when yfinance ATM IV floors at 0.0625 (alpha_39 pattern). Distinct from alpha_65 (nearest-expiry IV + 60d RV) and alpha_64 (252d RV ±5% moneyness) by fixing the IV horizon at 30d for every name, removing tenor noise. First run 2026-12-15: MSFT VRP +0.0558 (rank 1), AAPL +0.0303 (rank 2), AMZN +0.0159 (rank 3), SPY −0.0029 (rank 4), GOOGL −0.0130 (rank 5), QQQ −0.0290 (rank 6). Live snapshot → ; history → ; main + ic_analysis + notes.md complete. Also regenerated  (alpha_01 int64 dtype fix verified by re-running ).
## New Signal Added (2026-12-15)

## New Signal Added (2026-12-15)
- **VRP Term Dynamics (CM 7/30/90d)** (`alpha_72_vrp_term_dynamics/`): VRP term-structure slope — normalized VRP slope (VRP_90d_CM − VRP_7d_CM) / RV²_60d using constant-maturity interpolation to 7d/30d/90d via total variance; plus 5-day slope change Δ from persisted JSON history. Cross-sectionally ranked over 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). Live snapshot → `data/vrp72_term_dyn_latest.csv`; history → `data/vrp72_term_dyn_history.json`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`).

## New Signal Added (2026-12-16)
- **VRP CM 30d (alpha_73_vrp_cm_30d/)**: Variance Risk Premium using 30-day constant-maturity interpolated IV minus 30-trading-day trailing realized vol — `VRP = IV_CM(30d)² − RV_30d²` via total-variance linear interpolation of ATM IVs across expirations (2 < DTE ≤ 180), interpolated to exactly 30d. RV = 30-trading-day close-to-close log-return std × √252. Cross-sectionally ranked over the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). Live snapshot → `data/vrp73_cm_30d_latest.csv`; main + ic_analysis + notes.md complete. Distinct from existing VRPs by pairing CM IV(30d) with a 30d RV window — same-horizon IV vs RV premium to test cross-sectional predictive power. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`).

## New Signal Added (2026-12-17)

- **IV Skew Dynamics (nearest-expiry ATM put-call skew)** (`alpha_74_iv_skew_dynamics/`): Simple point-estimate skew = median IV(puts within ±2% moneyness) − median IV(calls within ±2% moneyness) at the nearest yfinance expiration >2 DTE, cross-sectionally ranked over the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ). Positive skew = puts richer than calls (downside tail-hedge demand). Live snapshot → `data/iv_skew_latest.csv`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`).

## New Signal Added (2026-12-18)

- **IV Rank Percentile** (`alpha_75_iv_rank_percentile/`): Current ATM IV percentile vs trailing 1-year IV proxy history (yfinance daily closes → rolling 20-day annualized vol). High percentile = rich vol (mean-reversion bearish / short vol), low percentile = cheap vol (mean-reversion bullish / long vol). Live snapshot → `data/iv_rank_percentile_latest.csv`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`).

### What it computes
- **Current ATM IV**: from nearest liquid expiration (2–180 DTE), ATM strike ±2% moneyness, IV > 5%.
- **IV proxy history**: yfinance daily close prices over 365 days → rolling 20-day annualized realized vol (√252).
- **IV percentile**: fraction of past daily IV proxies below current ATM IV × 100.
- Output saved to `data/iv_rank_percentile_latest.csv`.

### Interpretation
| Regime | IV Percentile | Expected Forward Return |
|--------|---------------|------------------------|
| Risk-off / Panic | High (>80%) | Mean-reversion down (IV falls) → short vol profitable |
| Risk-on / Complacent | Low (<20%) | Mean-reversion up (IV rises) → long vol profitable |
| Normal | 20–80% | Neutral / no strong view |

### Known Limitations
1. **Hybrid history** — Current IV is implied; history is realized-vol proxy. Not pure IV percentile.
2. **No historical option chains** — yfinance cannot provide true historical IV. True IV percentiles require stored daily option-chain snapshots.
3. **Weekend floors** — yfinance often floors ATM IV at 0.0625 (6.25%) overnight; depresses signal.
4. **Single expiration** — Nearest expiry ignores term structure; may be contaminated by earnings/events.

### Next Steps
1. Run daily via cron to accumulate snapshots.
2. Compute real rolling IC after 30+ days.
3. Test against VIX-futures or straddle returns (not yet scored).

## New Signal Added (2026-12-19)
- **IV Term Structure Slope (CM 14/30/60d)** (`alpha_76_iv_term_slope_cross/`): Constant-maturity ATM IV term-structure slope interpolated to fixed 14d/30d/60d constant maturities via total-variance linear interpolation — `slope_14_60 = (IV_60d_CM − IV_14d_CM) / IV_30d_CM` — cross-sectionally ranked over the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ), plus front slope (14→30d) and back slope (30→60d) decomposition. BS-inversion fallback when yfinance ATM IV floors at 0.0625. Distinct from alpha_66 (30d/90d log-ratio) and alpha_70 (7d/30d/90d slope) by fixing tenors at 14d/30d/60d for nearer-term stress measurement. First run 2026-12-19: GOOGL slope −0.1474 (rank 1, steepest backwardation), MSFT slope +0.0717 (rank 6, contango). Live snapshot → `data/iv_term_slope_cross_latest.csv`; history → `data/iv_term_slope_cross_history.json`; main + ic_analysis + notes.md complete. Also regenerated `data/iv_rank_latest.csv` (alpha_01 int64 dtype fix verified by re-running `alpha_01_iv_rank/main.py`).

## New Signal Added (2026-12-20)

- **IV Skew Dynamics** | `alpha_77_iv_skew_dynamics/` | Cross-sectional put-call IV skew (±2% moneyness, ~30 DTE) — Δskew = skew_today − skew_yesterday vs forward returns; tracks OTM put vs OTM call IV at ~92.5%/107.5% moneyness; BS-inversion fallback at yfinance IV floor 0.0625. Live snapshot → `data/iv_skew77_latest.csv`; history → `data/iv_skew77_history.json`; main + ic_analysis + notes.md complete. First run: AAPL Δskew +0.1406, MSFT −0.0068, GOOGL +0.1172, AMZN +0.0879, SPY +0.0586, QQQ +0.0508. IC needs ≥10 daily snapshots for real rank IC.

- **IV Skew Dynamics (1Y percentile)** | `alpha_99_skew_dynamics/` | Current ATM IV percentile rank vs 1-year historical range built from accumulated daily option-chain snapshots (`data/snapshots/`); high pctl = rich vol (mean-reversion bearish), low pctl = cheap vol. Live snapshot → `data/skew_latest.csv`; history → `data/skew_history.json`; main + ic_analysis + notes.md complete.

## New Signal Added (2026-12-22)

- **VRP with GARCH(1,1) forecast** (`alpha_78_vrp_garch/`): Variance Risk Premium — ATM_IV² − GARCH_RV², where GARCH_RV is the 30-day-ahead average variance forecast from a GARCH(1,1) model fit via Gaussian MLE to ~2 years of daily close-to-close log returns (scipy.optimize Nelder-Mead, no `arch` dependency). Computed per ticker across the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ); ATM IV from nearest liquid expiration in 14–60 DTE (±2% moneyness, IV > 5%). Reports VRP (variance units), VRP_ratio, vrp_rank (1 = cheapest vol vs forecast), plus GARCH parameters (ω, α, β, persistence). Distinct from every other forecast-based VRP: alpha_39 (EWMA λ=0.94), alpha_60 (HAR daily/weekly/monthly), alpha_69/73 (CM-IV tenors) — GARCH(1,1) is the canonical conditional-volatility forecast. Persists daily history (data/vrp_garch_history.json, max 120 days) for future ΔVRP IC work. Live snapshot → data/vrp_garch_latest.csv; main + ic_analysis + notes.md complete.


## New Signal Added (2026-12-23)

- **VRP with GJR-GARCH(1,1) forecast** (`alpha_79_vrp_gjr_garch/`): Variance Risk Premium — ATM_IV² − GJR_RV², where GJR_RV is the 30-day-ahead average variance forecast from a **GJR-GARCH(1,1)** model fit via Gaussian MLE to ~2 years of daily close-to-close log returns (scipy.optimize Nelder-Mead). The GJR extension adds the leverage-effect term γ·ε²·I[ε<0], so negative returns increase future volatility more than positive returns of equal magnitude — the canonical asymmetry in equity volatility (Black 1976, GJR 1993). Persistence = α + γ/2 + β. Computed per ticker across the 6 focus names (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ); ATM IV from nearest liquid expiration in 14–60 DTE (±2% moneyness, IV > 5%). Reports VRP (variance units), VRP_ratio, vrp_rank (1 = cheapest vol vs forecast), plus GJR parameters (ω, α, γ, β, persistence). Distinct from alpha_78 (symmetric GARCH) by the asymmetric γ term; distinct from alpha_39 (EWMA), alpha_60 (HAR), alpha_69/73 (CM-IV tenors), and trailing-window VRPs. Persists daily history (data/vrp_gjr_garch_history.json, max 120 days) for future ΔVRP IC work. Live snapshot → data/vrp_gjr_garch_latest.csv; main + ic_analysis + notes.md complete. First run: all tickers show γ > 0 (leverage effect present; SPY γ=0.21, AMZN γ=0.15), VRP all negative (IV ~6.25% vs GJR forecast 18–36% — yfinance off-hours floor 0.0625 depresses ATM IV; real IC needs daily snapshots).