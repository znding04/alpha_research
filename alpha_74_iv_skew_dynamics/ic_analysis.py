#!/usr/bin/env python3
"""IC Analysis for Alpha 74 — IV Skew Dynamics.

Runs Information Coefficient between nearest-expiry ATM put-call skew and
5-day forward returns across the focus tickers.  Real IC needs daily snapshots
accumulated over time (>= 10 observations).  This script demonstrates the
pipeline on the current snapshot; see notes for interpretation.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd

from common.utils import forward_return, signal_as_of, compute_ic, forward_returns_available

from common.universe import FOCUS_TICKERS


def run_ic_analysis():
    csv_path = "data/iv_skew_latest.csv"
    if not os.path.exists(csv_path):
        print(f"❌ No signal data found at {csv_path}. Run main.py first.")
        return None

    df = pd.read_csv(csv_path)
    as_of = signal_as_of(csv_path)
    signals = df.set_index('ticker')['iv_skew']
    print(f"\n📊 IV Skew Dynamics — IC Analysis (signal as of {as_of.date()})")
    print("=" * 70)

    print("\nCurrent skew (put IV − call IV):")
    print(signals.to_string())

    print("\nFetching 5-day forward returns after signal date...")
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
        return None

    ic = compute_ic(signals, returns)
    print(f"\n📈 Information Coefficient (5-day forward): {ic:.4f}")

    if np.isnan(ic):
        print("\n⏳ IC could not be computed — fewer than 10 observations across the cross-section;")
        print("   real IC requires daily snapshots accumulated over many sessions.")
    else:
        print(f"\n💡 Interpretation:")
        print(f"   IC > 0 → higher skew tends to be followed by higher returns")
        print(f"   IC < 0 → higher skew tends to be followed by lower returns")
        print(f"   |IC| near 1 indicates strong predictive power; near 0 indicates none")

    return ic


if __name__ == "__main__":
    run_ic_analysis()
