#!/usr/bin/env python3
"""IC analysis for the alpha_79 GJR-GARCH VRP signal.

Pools all daily snapshots in data/vrp_gjr_garch_history.json and scores the
cross-sectional GJR VRP rank against forward 5-day equity returns, per the
common.utils IC framework (no look-ahead: forward returns are computed from
the signal date's close onward).
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings("ignore")

import json
import numpy as np
import pandas as pd
from datetime import datetime

from common.universe import FOCUS_TICKERS
from common import utils

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIST_PATH = os.path.join(REPO_ROOT, "data", "vrp_gjr_garch_history.json")
FWD_DAYS = 5


def load_history():
    if not os.path.exists(HIST_PATH):
        return {}
    try:
        with open(HIST_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def main():
    history = load_history()
    dates = sorted(history.keys())
    print(f"🔍 IC Analysis — alpha_79_vrp_gjr_garch — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    print(f"Snapshots available: {len(dates)} ({dates[0] if dates else '-'} → {dates[-1] if dates else '-'})")
    print(f"Signal: cross-sectional GJR-VRP rank vs forward {FWD_DAYS}d returns\n")

    if len(dates) == 0:
        print("❌ No history yet — run main.py daily to accumulate snapshots.")
        sys.exit(1)

    rows = []
    for d in dates:
        snap = history[d]
        if len(snap) < 4:
            continue
        sig = pd.Series({t: v["vrp"] for t, v in snap.items()})
        for tkr in sig.index:
            fwd = utils.forward_return(tkr, d, days=FWD_DAYS)
            if not np.isnan(fwd):
                rows.append({"date": d, "ticker": tkr, "signal": sig[tkr], "fwd_ret": fwd})

    df = pd.DataFrame(rows)
    if df.empty:
        print("⏳ Forward returns not available yet — need trading days after each snapshot.")
        sys.exit(0)

    # Pooled rank IC
    ic = utils.compute_ic(df.set_index(["ticker", "date"])["signal"],
                          df.set_index(["ticker", "date"])["fwd_ret"])
    print(f"Pooled observations: {len(df)}")
    print(f"Pooled rank IC: {ic:+.4f}" if not np.isnan(ic) else "Pooled rank IC: insufficient data")

    # Per-date cross-sectional IC, averaged
    daily_ics = df.groupby("date").apply(
        lambda g: g["signal"].rank().corr(g["fwd_ret"].rank())
        if len(g) >= 4 and g["fwd_ret"].nunique() > 1 else np.nan
    ).dropna()
    if len(daily_ics) > 0:
        metrics = utils.compute_signal_metrics(daily_ics)
        print(f"Daily IC mean: {metrics.get('ic_mean', float('nan')):+.4f} | "
              f"IR: {metrics.get('ir', float('nan')):+.4f} | "
              f"win rate: {metrics.get('win_rate', float('nan')):.2%} | "
              f"n: {metrics.get('n_obs', 0)}")

    # Long-short spread (top vs bottom VRP tercile)
    spreads = []
    for d, g in df.groupby("date"):
        if len(g) < 6:
            continue
        g = g.sort_values("signal")
        k = max(len(g) // 3, 2)
        spreads.append(g["fwd_ret"].iloc[-k:].mean() - g["fwd_ret"].iloc[:k].mean())
    if spreads:
        print(f"\nLS spread (high VRP − low VRP tercile), fwd {FWD_DAYS}d: "
              f"mean {np.mean(spreads):+.4%} over {len(spreads)} dates")

    print("\nHypothesis: high VRP (IV rich vs GJR forecast) → negative forward returns")
    print("as vol overpricing decays; low VRP → positive forward returns.")


if __name__ == "__main__":
    main()
