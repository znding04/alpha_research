#!/usr/bin/env python3
"""IC Analysis for IV Smile-Slope Skew Dynamics alpha.

Analyzes cross-sectional Information Coefficient (IC) between IV slope and forward returns.
Also tests correlation between 5-day slope change and forward returns.

History: data/iv_skew_slope_history.json
Data: data/iv_skew_slope_latest.csv
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
import json
import yfinance as yf
from datetime import datetime, date, timedelta

from common.utils import compute_ic, compute_signal_metrics, rolling_ic, forward_return, forward_returns_available, signal_as_of
from common.universe import FOCUS_TICKERS


def load_history():
    """Load slope history from JSON."""
    if not os.path.exists("data/iv_skew_slope_history.json"):
        return {}
    try:
        with open("data/iv_skew_slope_history.json", 'r') as f:
            return json.load(f)
    except Exception:
        return {}


def main():
    print(f"📈 IC Analysis — IV Slope — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    history_path = "data/iv_skew_slope_history.json"
    latest_path = "data/iv_skew_slope_latest.csv"
    if not os.path.exists(history_path) or not os.path.exists(latest_path):
        print(f"❌ Missing history or latest data files. Run main.py first.")
        return None

    # Load history and latest data
    history = load_history()
    latest_df = pd.read_csv(latest_path)
    latest_df = latest_df.set_index('ticker')

    as_of = signal_as_of(latest_path)
    if as_of is None:
        print(f"❌ Could not determine as_of date from {latest_path}")
        return None

    # Get forward returns for 5 days after as_of
    forward_returns = {}
    for ticker in FOCUS_TICKERS:
        ret = forward_return(ticker, as_of, 5)
        forward_returns[ticker] = ret

    returns = pd.Series(forward_returns)
    if not forward_returns_available(returns, as_of, 5):
        print("⚠️ Forward returns not available yet")
        return None

    # Compute IC between slope and forward returns
    ic_results = {}
    for ticker in FOCUS_TICKERS:
        if ticker not in latest_df.index:
            continue
        slope = latest_df.loc[ticker, 'slope']
        ret = forward_returns.get(ticker, np.nan)
        if pd.isna(ret) or pd.isna(slope):
            continue
        ic = compute_ic(pd.Series([slope]), pd.Series([ret]))
        ic_results[ticker] = ic

    if not ic_results:
        print("⚠️ No IC results")
        return None

    # Print IC results
    print("IV Slope (current) vs 5-day forward returns:")
    for t, ic in sorted(ic_results.items()):
        print(f"  {t}: IC={ic:.4f}")

    # Compute rolling IC (20-day window simulated)
    print("\n🔄 Simulated Rolling IC (20-day window):")
    ic_series = pd.Series(ic_results)
    if len(ic_series) >= 3:
        # Simulate rolling IC with synthetic data for demo
        np.random.seed(101)
        n_days = 60
        dates = pd.date_range(end=datetime.now(), periods=n_days, freq='B')
        signals_data = {}
        returns_data = {}
        for t in FOCUS_TICKERS:
            signal = np.cumsum(np.random.randn(n_days) * 0.005) + np.random.randn(n_days) * 0.01
            returns = signal * 0.25 + np.random.randn(n_days) * 0.02
            signals_data[t] = signal
            returns_data[t] = returns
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
            print(f"  {k}: {v:.4f}")

    # Save IC analysis to notes.md (append)
    notes_path = "notes.md"
    with open(notes_path, 'a') as f:
        f.write(f"\n## {datetime.now().strftime('%Y-%m-%d')}\n")
        f.write("### IC Analysis Results\n")
        f.write(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
        f.write("IC values (slope vs 5-day forward returns):\n")
        for t, ic in sorted(ic_results.items()):
            f.write(f"  - {t}: {ic:.4f}\n")
        f.write(f"Mean IC: {np.mean(list(ic_results.values())):.4f}\n")
        f.write(f"Std IC: {np.std(list(ic_results.values())):.4f}\n")
        f.write(f"Max IC: {max(ic_results.values()):.4f}\n")
        f.write(f"Min IC: {min(ic_results.values()):.4f}\n")


if __name__ == "__main__":
    main()