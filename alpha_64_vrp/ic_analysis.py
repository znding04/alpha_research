#!/usr/bin/env python3
"""IC Analysis for VRP (Variance Risk Premium) alpha.

Tests whether the variance risk premium predicts forward returns.

Hypotheses:
1. Cross-sectional rank IC: VRP level vs 5-day forward returns
   (rich vol / high VRP → lower returns? short-vol premium).
2. Time-series IC via accumulated daily history: pooled cross-sectional IC
   of VRP vs forward returns across the history panel.

Honest about data availability: a single-day cross-section of 6 names is
under-powered (n=6, not a valid IC). All ICs are reported with sample-size
warnings. Full rolling IC requires accumulated daily snapshots. Full rolling IC
requires accumulated daily snapshots.

History: data/vrp64_history.json
Data: data/vrp64_latest.csv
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
    if not os.path.exists("data/vrp64_history.json"):
        return {}
    try:
        with open("data/vrp64_history.json", 'r') as f:
            return json.load(f)
    except Exception:
        return {}


def panel_from_history(history):
    """Build a (ticker x date) VRP panel from persisted history."""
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

    # Keep only columns where all six focus tickers have an observation so
    # cross-sectional ICs are computed on the same universe each date.
    focus = [t for t in FOCUS_TICKERS if t in panel.index]
    if focus:
        panel = panel.loc[focus]
        panel = panel.dropna(axis=1, how='all')
    return panel


def main():
    print(f"📈 IC Analysis — VRP (alpha_64) — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    latest_path = "data/vrp64_latest.csv"
    if not os.path.exists(latest_path):
        print("❌ Missing latest data. Run alpha_64_vrp/main.py first.")
        return None

    latest_df = pd.read_csv(latest_path).set_index('ticker')
    as_of = signal_as_of(latest_path)

    # ---- 1. Cross-sectional IC (current snapshot) ----
    print(f"\nSignal as of: {as_of.date()}")
    print("\n[1] Cross-sectional IC — VRP level vs 5-day forward returns")
    forward_returns = {}
    for ticker in FOCUS_TICKERS:
        if ticker in latest_df.index:
            forward_returns[ticker] = forward_return(ticker, as_of, 5)
    returns = pd.Series(forward_returns)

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
    print("\n[2] Time-series IC — VRP level vs 5-day forward returns, pooled over history")
    history = load_history()
    panel = panel_from_history(history)
    n_dates = panel.shape[1] if not panel.empty else 0
    print(f"   Accumulated snapshot dates: {n_dates}")

    if n_dates < 6:
        print(f"   ⏳ Need ≥6 daily snapshots to estimate a pooled IC (have {n_dates}).")
        print("   Run main.py daily (collect_snapshots.py) to build the panel.")
    else:
        dates = list(panel.columns)
        daily_ics = []
        for i in range(len(dates) - 5):
            d0 = pd.Timestamp(dates[i])
            delta_sig = panel[dates[i]]
            fwd = {}
            for ticker in FOCUS_TICKERS:
                if ticker in panel.index:
                    fwd[ticker] = forward_return(ticker, d0, 5)
            fwd = pd.Series(fwd).dropna()
            common = delta_sig.dropna().index.intersection(fwd.index)
            if len(common) >= 3:
                ic = compute_ic(delta_sig.loc[common], fwd.loc[common])
                if not np.isnan(ic):
                    daily_ics.append(ic)
        if daily_ics:
            metrics = compute_signal_metrics(pd.Series(daily_ics))
            print(f"   Time-series IC over {len(daily_ics)} periods:")
            print(f"   {len(daily_ics)} periods")
            for k, v in metrics.items():
                print(f"     {k}: {v:+.4f}")
        else:
            print("   Not enough forward returns yet to compute time-series IC.")

    # ---- 3. VRP change summary (descriptive) ----
    print("\n[3] Current VRP level (descriptive):")
    if 'vrp' in latest_df.columns:
        chg = latest_df['vrp'].dropna()
        if len(chg):
            for t, v in chg.items():
                print(f"   {t}: VRP = {v:+.6f}")
        else:
            print("   No 5-day history yet (need ≥5 prior daily snapshots).")

    # ---- Append to notes.md ----
    alpha_folder = os.path.dirname(os.path.abspath(__file__))
    notes_path = os.path.join(alpha_folder, "notes.md")
    with open(notes_path, 'a') as f:
        f.write(f"\n## IC Analysis — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
        f.write(f"- Signal as of: {as_of.date()}\n")
        f.write(f"- Accumulated snapshot dates: {n_dates}\n")
        if 'vrp' in latest_df.columns:
            for t, v in latest_df['vrp'].items():
                f.write(f"  - {t}: VRP={v:+.6f}\n")
        f.write("- Note: IC needs ≥10 names / ≥6 daily snapshots to be valid.\n")


if __name__ == "__main__":
    main()