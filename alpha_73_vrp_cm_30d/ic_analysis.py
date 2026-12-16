#!/usr/bin/env python3
"""IC Analysis for Alpha 73 — VRP CM 30d (IV_CM(30d)^2 − RV_30d^2).

Tests whether the VRP (constant-maturity interpolated 30d IV minus 30-day
trailing realized vol) predicts forward returns cross-sectionally across
the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ).

Hypothesis:
- Positive VRP (IV² > RV²): option premium overstates realized variance
  → short vol earns a risk premium → names with highest VRP outperform
- Negative VRP (IV² < RV²): option premium understates realized variance
  → vol is cheap → names with lowest VRP underperform
→ Hypothesized IC(VRP, 5d forward return) > 0
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings

warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
from datetime import datetime
from common.utils import compute_ic, compute_signal_metrics, rolling_ic, forward_return, forward_returns_available, signal_as_of
from common.universe import FOCUS_TICKERS


def run_ic_analysis():
    """Run IC analysis on current VRP CM 30d signals vs forward returns."""
    print(f"\nIC Analysis - VRP CM 30d - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    signal_path = "data/vrp73_cm_30d_latest.csv"
    if not os.path.exists(signal_path):
        print(f"❌ No signal data found at {signal_path}. Run alpha_73_vrp_cm_30d/main.py first.")
        return

    df = pd.read_csv(signal_path)
    as_of = signal_as_of(signal_path)

    signals = df.set_index("ticker")["vrp"]

    print("\nVRP = IV_CM(30d)^2 − RV_30d^2 signals:")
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
        print("\n⚠️ Insufficient data for IC (need ≥3 tickers)")
        return

    ic = compute_ic(signals, returns)
    print(f"\n📊 Information Coefficient (5-day forward): {ic:.4f}")
    print("Hypothesized sign: POSITIVE (higher VRP = vol expensive → outperform)")
    print("\nNote: Full rolling IC requires daily signal snapshots pooled over time.")
    return ic


def simulate_rolling_ic():
    """Simulate rolling IC with synthetic data for demonstration."""
    print("\n🔄 SYNTHETIC — not evidence. Simulated Rolling IC (demo with random walks):")
    print("-" * 50)

    np.random.seed(73)
    n_days = 60
    dates = pd.date_range(end=datetime.now(), periods=n_days, freq="B")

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
