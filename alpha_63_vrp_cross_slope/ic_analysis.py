#!/usr/bin/env python3
"""IC Analysis for VRP Cross-Sectional Slope alpha.

Tests two hypotheses:
1. Cross-sectional rank IC: VRP level vs 5-day forward returns (rich vol → lower returns?)
2. Time-series IC: 5-day VRP *change* vs 5-day forward returns (mean-reversion pressure)

Honest about data availability: needs accumulated daily snapshots to build a real
cross-sectional panel. Until enough snapshots exist, reports the single-day
cross-section and explicitly flags it as under-powered (n=6 is not a valid IC).

History: data/vrp_cross_slope_history.json
Data: data/vrp_cross_slope_latest.csv
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
import json
from datetime import datetime

from common.utils import compute_ic, compute_signal_metrics, forward_return, forward_returns_available, signal_as_of
from common.universe import FOCUS_TICKERS


def load_history():
    """Load VRP history from JSON."""
    if not os.path.exists("data/vrp_cross_slope_history.json"):
        return {}
    try:
        with open("data/vrp_cross_slope_history.json", 'r') as f:
            return json.load(f)
    except Exception:
        return {}


def panel_from_history(history):
    """Build a (ticker x date) VRP panel from persisted history.

    Returns a DataFrame indexed by ticker, columns = dates, values = VRP.
    """
    rows = {}
    dates = set()
    for ticker, entries in history.items():
        rows[ticker] = {}
        for e in entries:
            if e.get('vrp') is not None:
                rows[ticker][e['date']] = e['vrp']
                dates.add(e['date'])
    if not dates:
        return pd.DataFrame()
    panel = pd.DataFrame(rows).T
    panel = panel[sorted(dates)]
    return panel


def main():
    print(f"📈 IC Analysis — VRP Cross-Sectional Slope — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    latest_path = "data/vrp_cross_slope_latest.csv"
    history_path = "data/vrp_cross_slope_history.json"
    if not os.path.exists(latest_path) or not os.path.exists(history_path):
        print("❌ Missing history or latest data files. Run main.py first.")
        return None

    history = load_history()
    latest_df = pd.read_csv(latest_path).set_index('ticker')
    as_of = signal_as_of(latest_path)

    # ---- 1. Cross-sectional IC (current snapshot) ----
    forward_returns = {}
    for ticker in FOCUS_TICKERS:
        if ticker in latest_df.index:
            forward_returns[ticker] = forward_return(ticker, as_of, 5)
    returns = pd.Series(forward_returns)

    print(f"\nSignal as of: {as_of.date()}")
    print("\n[1] Cross-sectional IC — VRP level vs 5-day forward returns")
    if not forward_returns_available(returns, as_of, 5):
        print("   (single snapshot is under-powered; need accumulated daily snapshots)")
    else:
        sig = latest_df['vrp']
        common = sig.index.intersection(returns.dropna().index)
        if len(common) >= 3:
            ic = compute_ic(sig.loc[common], returns.loc[common])
            print(f"   Cross-sectional rank IC = {ic:+.4f}  (n={len(common)} names)")
            if len(common) < 10:
                print(f"   ⚠️ n={len(common)} < 10 — NOT a statistically valid IC yet.")
        else:
            print("   Insufficient overlapping names for IC.")

    # ---- 2. Time-series IC via accumulated panel ----
    print("\n[2] Time-series IC — 5-day VRP change vs 5-day forward returns")
    panel = panel_from_history(history)
    n_dates = panel.shape[1] if not panel.empty else 0
    print(f"   Accumulated snapshot dates: {n_dates}")

    if n_dates < 6:
        print(f"   ⏳ Need ≥6 daily snapshots to estimate a time-series IC (have {n_dates}).")
        print("   Run main.py daily (collect_snapshots.py) to build the panel.")
    else:
        # For each date with a 5-day-ahead VRP change, compute the cross-sectional
        # IC of ΔVRP vs forward returns. Pool into a time series of daily ICs.
        dates = list(panel.columns)
        daily_ics = []
        for i in range(len(dates) - 5):
            d0 = pd.Timestamp(dates[i])
            d5 = pd.Timestamp(dates[i + 5])
            delta_vrp = panel[dates[i + 5]] - panel[dates[i]]
            fwd = {}
            for ticker in FOCUS_TICKERS:
                if ticker in panel.index:
                    fwd[ticker] = forward_return(ticker, d0, 5)
            fwd = pd.Series(fwd).dropna()
            common = delta_vrp.dropna().index.intersection(fwd.index)
            if len(common) >= 3:
                ic = compute_ic(delta_vrp.loc[common], fwd.loc[common])
                if not np.isnan(ic):
                    daily_ics.append(ic)
        if daily_ics:
            metrics = compute_signal_metrics(pd.Series(daily_ics))
            print(f"   Time-series IC over {len(daily_ics)} periods:")
            for k, v in metrics.items():
                print(f"     {k}: {v:+.4f}")
        else:
            print("   Not enough forward returns yet to compute time-series IC.")

    # ---- 3. VRP change summary (descriptive) ----
    print("\n[3] Current 5-day VRP change (descriptive):")
    if 'vrp_change_5d' in latest_df.columns:
        chg = latest_df['vrp_change_5d'].dropna()
        if len(chg):
            for t, v in chg.items():
                print(f"   {t}: ΔVRP(5d) = {v:+.6f}")
        else:
            print("   No 5-day history yet (need ≥5 prior daily snapshots).")

    # ---- Append to notes.md ----
    # Write to notes.md in this alpha folder (not CWD)
    alpha_folder = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    notes_path = os.path.join(alpha_folder, "notes.md")
    with open(notes_path, 'a') as f:
        f.write(f"\n## IC Analysis — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
        f.write(f"- Signal as of: {as_of.date()}\n")
        f.write(f"- Accumulated snapshot dates: {n_dates}\n")
        if 'vrp_change_5d' in latest_df.columns:
            chg = latest_df['vrp_change_5d'].dropna()
            if len(chg):
                f.write("- 5-day VRP changes:\n")
                for t, v in chg.items():
                    f.write(f"  - {t}: {v:+.6f}\n")
        f.write("- Note: IC needs ≥10 names / ≥6 daily snapshots to be valid.\n")


if __name__ == "__main__":
    main()