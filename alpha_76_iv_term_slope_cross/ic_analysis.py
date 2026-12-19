#!/usr/bin/env python3
"""IC Analysis for Alpha 76 — IV Term Structure Slope (CM 14/30/60d).

Tests whether the normalized ATM IV term-structure slope
(slope_14_60 = (IV_60d_CM − IV_14d_CM) / IV_30d_CM) predicts forward returns
cross-sectionally across the 6 focus tickers.

Hypothesis: Negative slope (backwardation, IV_14d >> IV_60d) = near-term stress
-> mean reversion -> underperformance over next 5 trading days.
So IC(slope_14_60, fwd_ret) > 0 is the hypothesized sign (higher slope -> higher returns).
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


FOCUS_TICKERS = ["AAPL", "MSFT", "GOOGL", "AMZN", "SPY", "QQQ"]


def run_ic_analysis():
    """Run IC analysis on current slope signals vs forward returns."""
    print(f"\n📈 IC Analysis — IV Term Structure Slope (CM 14/30/60d) — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    signal_path = "data/iv_term_slope_cross_latest.csv"
    if not os.path.exists(signal_path):
        print(f"❌ No signal data found at {signal_path}. Run alpha_76_iv_term_slope_cross/main.py first.")
        return None

    df = pd.read_csv(signal_path)
    as_of = signal_as_of(signal_path)
    signals = df.set_index('ticker')['slope_14_60']

    print("\nTerm-structure slope signals (slope_14_60):")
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

    valid = signals.notna() & returns.notna()
    signals = signals[valid]
    returns = returns[valid]

    if len(signals) < 3:
        print("\n⚠️ Insufficient data for IC (need ≥3 tickers with valid signals)")
        return None

    ic = compute_ic(signals, returns)
    print(f"\n📊 Information Coefficient (5-day forward): {ic:.4f}")
    print("   Hypothesized sign: POSITIVE (higher slope / flatter curve -> higher returns)")

    if ic > 0.05:
        print("   → Positive IC: Higher slope predicts higher forward returns")
    elif ic < -0.05:
        print("   → Negative IC: Steeper backwardation predicts lower forward returns (mean reversion)")
    else:
        print("   → Near-zero IC: No clear predictive power at this horizon")

    print("\nNote: A single snapshot gives one IC point. Real evidence requires ≥10 daily snapshots pooled.")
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
    for t in FOCUS_TICKERS:
        # Slope oscillates around zero (backwardation/contango cycles)
        signal = np.cumsum(np.random.randn(n_days) * 0.005)
        signals_data[t] = signal
        # Mean reversion: negative slope -> negative returns
        returns_data[t] = -signal * 0.10 + np.random.randn(n_days) * 0.01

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