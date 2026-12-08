#!/usr/bin/env python3
"""IC analysis for VRP alpha signal — alpha_65_vrp.

Tests whether the VRP (IV² − RV²) signal predicts forward returns.
Uses 5-day forward returns; computes Spearman rank IC across the 6 focus tickers.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings

warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
from datetime import datetime

from common.utils import (
    compute_ic,
    compute_signal_metrics,
    signal_as_of,
    forward_return,
    forward_returns_available,
)
from common.universe import FOCUS_TICKERS


def load_signal():
    """Load latest VRP snapshot."""
    path = "data/vrp65_latest.csv"
    if not os.path.exists(path):
        print(f"❌ Signal file not found: {path}")
        return None
    return pd.read_csv(path)


def compute_ic_analysis(signal_df):
    """Compute IC between VRP signal (ratio) and 5-day forward returns."""
    as_of = signal_as_of("data/vrp65_latest.csv")
    print(f"📅 Signal as of: {as_of.date()}")

    # Compute 5-day forward returns for each ticker
    forward_rets = []
    for _, row in signal_df.iterrows():
        ticker = row["ticker"]
        ret_5d = forward_return(ticker, as_of, days=5)
        forward_rets.append(ret_5d)

    signal_df["forward_return_5d"] = forward_rets

    if not forward_returns_available(signal_df["forward_return_5d"], as_of, days=5):
        return None

    # IC on VRP ratio (dimensionless, comparable across tickers)
    ic_ratio = compute_ic(signal_df["vrp_ratio"], signal_df["forward_return_5d"])

    # IC on raw VRP as a cross-check
    ic_raw = compute_ic(signal_df["vrp"], signal_df["forward_return_5d"])

    print("\n📊 IC Analysis (5-day forward return):")
    print(f"   IC(VRP_ratio → forward return): {ic_ratio:.4f}")
    print(f"   IC(VRP_raw   → forward return): {ic_raw:.4f}")
    print(
        f"   Interpretation: {'Positive' if ic_ratio > 0 else 'Negative'} "
        f"correlation between VRP and forward returns"
    )

    # Signal metrics
    metrics = compute_signal_metrics(pd.Series([ic_ratio] if not np.isnan(ic_ratio) else []))
    if "error" not in metrics:
        print(f"   n observations: {metrics.get('n_obs', 0)}")

    return ic_ratio


if __name__ == "__main__":
    print(
        f"🔍 VRP (IV² − RV²) IC Analysis — alpha_65_vrp — "
        f"{datetime.now().strftime('%Y-%m-%d %H:%M')}"
    )
    print("=" * 70)

    signal_df = load_signal()
    if signal_df is None:
        exit(1)

    print(f"\nLoaded {len(signal_df)} tickers")
    cols = ["ticker", "atm_iv", "rv", "vrp", "vrp_ratio"]
    print(signal_df[cols].to_string(index=False))

    ic = compute_ic_analysis(signal_df)

    if ic is not None and not np.isnan(ic):
        print(f"\n✅ IC computed successfully: IC(VRP_ratio)={ic:.4f}")
    else:
        print("\n⏳ IC not available yet (need forward returns over next 5 trading days)")
