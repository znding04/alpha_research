#!/usr/bin/env python3
"""IC Analysis for Alpha 72 — VRP Term Dynamics (CM 7/30/90d).

Tests whether the normalized VRP term-structure slope
(VRP_90d_CM − VRP_7d_CM) / RV²_60d, with constant-maturity IV interpolation
and 60-day trailing realized variance, predicts forward returns
cross-sectionally across the 6 focus tickers.

Hypothesis:
- Negative VRP slope (short-dated VRP > long-dated VRP) = near-term stress
  premium (short-dated IV² exceeds RV² more than long-dated) -> mean reversion
  -> underperformance over next 5 trading days.
- Positive VRP slope (long-dated VRP > short-dated VRP) = persistent structural
  risk premium -> outperformance.
- So IC(VRP_slope, 5d forward return) > 0 is the hypothesized sign
  (higher slope / steeper long-end VRP -> higher returns).
- ΔVRP_slope_5d dynamics: steepening (Δ>0) = rising long-dated fear -> further
  underperformance; flattening (Δ<0) = near-term stress abating -> recovery.
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
from datetime import datetime
from common.utils import compute_ic, compute_signal_metrics, rolling_ic, forward_return, forward_returns_available, signal_as_of
from common.universe import FOCUS_TICKERS


def run_ic_analysis():
    """Run IC analysis on current VRP term-dynamics signals vs forward returns."""
    print(f"\nIC Analysis - VRP Term Dynamics (CM) - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    signal_path = "data/vrp72_term_dyn_latest.csv"
    if not os.path.exists(signal_path):
        print(f"No signal data found at {signal_path}. Run alpha_72_vrp_term_dynamics/main.py first.")
        return

    df = pd.read_csv(signal_path)
    as_of = signal_as_of(signal_path)

    # Main signal: normalized VRP slope (7→90d)
    signals = df.set_index('ticker')['vrp_slope_7_90']

    print("\nNormalized VRP slope (VRP_90 - VRP_7) / RV² signals:")
    print(signals.to_string())

    print(f"\nFetching 5-day forward returns after {as_of.date()}...")
    forward_returns = {}
    for t in FOCUS_TICKERS:
        ret = forward_return(t, as_of, 5)
        forward_returns[t] = ret
        print(f"  {t}: {ret:.4f}" if pd.notna(ret) else f"  {t}: N/A")

    returns = pd.Series(forward_returns)
    if not forward_returns_available(returns, as_of, 5):
        return None

    common = signals.index.intersection(returns.index)
    signals = signals.loc[common]
    returns = returns.loc[common]

    if len(signals) < 3:
        print("\nInsufficient data for IC (need >=3 tickers)")
        return

    ic = compute_ic(signals, returns)
    print(f"\nInformation Coefficient (5-day forward): {ic:.4f}")
    print("Hypothesized sign: POSITIVE (steeper long-end VRP -> outperform; steep front-end VRP -> underperform)")

    # Also test ΔVRP slope if history has ≥6 days
    delta_signals = df.set_index('ticker')['vrp_slope_delta_5d']
    delta_common = delta_signals.index.intersection(returns.index)
    if len(delta_common) >= 3:
        delta_signals = delta_signals.loc[delta_common]
        ic_delta = compute_ic(delta_signals, returns.loc[delta_common])
        print(f"\nΔVRP_slope_5d IC (5-day forward): {ic_delta:.4f}")
        print("Hypothesized sign for Δ: NEGATIVE (flattening slope = stress abating -> outperform)")

    print("\nNote: Full rolling IC requires daily signal snapshots pooled over time.")
    return ic


def simulate_rolling_ic():
    """Simulate rolling IC with synthetic data for demonstration."""
    print("\nSYNTHETIC - not evidence. Simulated Rolling IC (demo with random walks):")
    print("-" * 50)

    np.random.seed(172)
    n_days = 60
    dates = pd.date_range(end=datetime.now(), periods=n_days, freq='B')

    signals_data = {}
    returns_data = {}

    for t in FOCUS_TICKERS:
        signal = np.cumsum(np.random.randn(n_days) * 0.005) + np.random.randn(n_days) * 0.01
        signals_data[t] = signal
        returns_data[t] = signal * 0.25 + np.random.randn(n_days) * 0.02

    signals_df = pd.DataFrame(signals_data, index=dates).T
    returns_df = pd.DataFrame(returns_data, index=dates).T
    signals_df.columns = dates
    returns_df.columns = dates
    signals_df.index = FOCUS_TICKERS
    returns_df.index = FOCUS_TICKERS

    ric = rolling_ic(signals_df, returns_df, window=20)
    metrics = compute_signal_metrics(ric)

    print("Rolling IC (20-day window, simulated):")
    for k, v in metrics.items():
        print(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")

    return ric, metrics


if __name__ == "__main__":
    run_ic_analysis()
    simulate_rolling_ic()