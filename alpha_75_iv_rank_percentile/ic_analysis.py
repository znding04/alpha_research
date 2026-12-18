#!/usr/bin/env python3
"""IC Analysis for alpha_75 — IV Rank Percentile.

Tests whether the current IV percentile signal predicts forward returns.
A single cross-sectional snapshot gives one IC observation; real evidence
requires pooled daily snapshots over time.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
from datetime import datetime

from common.utils import (
    compute_ic,
    compute_signal_metrics,
    rolling_ic,
    forward_return,
    forward_returns_available,
    signal_as_of,
)
from common.universe import TICKERS


def run_ic_analysis():
    """Run IC analysis on current IV percentile signals vs forward returns."""
    print(f"\n📈 IC Analysis — IV Rank Percentile — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    signal_path = "data/iv_rank_percentile_latest.csv"
    if not os.path.exists(signal_path):
        print(f"❌ No signal data found at {signal_path}. Run alpha_75_iv_rank_percentile/main.py first.")
        return None

    df = pd.read_csv(signal_path)
    as_of = signal_as_of(signal_path)
    signals = df.set_index('ticker')['iv_percentile']

    print("\nIV Percentile signals:")
    print(signals.to_string())

    print(f"\nFetching 5-day forward returns after {as_of.date()}...")
    forward_returns = {}
    for t in TICKERS:
        ret = forward_return(t, as_of, 5)
        forward_returns[t] = ret
        print(f"  {t}: {ret:.4f}" if pd.notna(ret) else f"  {t}: N/A")

    returns = pd.Series(forward_returns)
    if not forward_returns_available(returns, as_of, 5):
        return None

    common = signals.index.intersection(returns.index)
    signals = signals.loc[common]
    returns = returns.loc[common]

    valid = signals.notna() & returns.notna()
    signals = signals[valid]
    returns = returns[valid]

    if len(signals) < 3:
        print("\n⚠️ Insufficient data for IC (need ≥3 tickers with valid signals)")
        return None

    ic = compute_ic(signals, returns)
    print(f"\n📊 Information Coefficient (5-day forward): {ic:.4f}")

    if ic > 0.05:
        print("   → Positive IC: Higher IV percentile predicts positive returns")
    elif ic < -0.05:
        print("   → Negative IC: Higher IV percentile predicts negative returns (mean reversion)")
    else:
        print("   → Near-zero IC: No clear predictive power at this horizon")

    print("\nNote: A single snapshot gives one IC point. Real evidence requires")
    print("      ≥30-60 daily snapshots pooled over time (run main.py daily via cron).")
    return ic


def simulate_rolling_ic():
    """Simulate rolling IC with synthetic data (demonstration only, NOT evidence)."""
    print("\n🔄 SYNTHETIC — not evidence. Simulated Rolling IC (mean-reversion demo):")
    print("-" * 50)

    np.random.seed(2026)
    n_days = 60
    dates = pd.date_range(end=datetime.now(), periods=n_days, freq='B')

    signals_data = {}
    returns_data = {}
    for t in TICKERS[:6]:
        # IV percentile signal mean-reverting around 50
        signal = 50 + np.cumsum(np.random.randn(n_days) * 2)
        signal = np.clip(signal, 5, 95)
        signals_data[t] = signal
        # Mean reversion: high IV percentile → negative returns
        returns_data[t] = -(signal - 50) / 50 * 0.005 + np.random.randn(n_days) * 0.01

    signals_df = pd.DataFrame(signals_data, index=dates).T
    returns_df = pd.DataFrame(returns_data, index=dates).T
    signals_df.columns = dates
    returns_df.columns = dates
    signals_df.index = TICKERS[:6]
    returns_df.index = TICKERS[:6]

    ric = rolling_ic(signals_df, returns_df, window=20)
    metrics = compute_signal_metrics(ric)

    print("Rolling IC (20-day window, simulated):")
    for k, v in metrics.items():
        print(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")

    return ric, metrics


if __name__ == "__main__":
    run_ic_analysis()
    simulate_rolling_ic()
