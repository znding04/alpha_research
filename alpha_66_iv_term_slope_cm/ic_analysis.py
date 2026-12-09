#!/usr/bin/env python3
"""IC analysis for IV Term Structure Slope (CM) — alpha_66_iv_term_slope_cm.

Tests whether the constant-maturity slope ln(IV90/IV30) (and its 5-snapshot
change) predicts 5-day forward returns, cross-sectionally across the 6 focus
tickers. A single-day 6-name IC is indicative only; a real IC needs daily
snapshots pooled over time (see common.utils.forward_returns_available).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings

warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd

from common.utils import (
    compute_ic,
    forward_return,
    forward_returns_available,
    signal_as_of,
)

SIGNAL_PATH = "data/iv_term_slope_cm_latest.csv"
SIGNAL_COL = "slope"
DELTA_COL = "delta_slope_5d"


def main():
    if not os.path.exists(SIGNAL_PATH):
        print(f"❌ Signal file not found: {SIGNAL_PATH}\n   Run: python3 alpha_66_iv_term_slope_cm/main.py")
        return
    df = pd.read_csv(SIGNAL_PATH)
    as_of = signal_as_of(SIGNAL_PATH)
    print(f"📅 Signal as of: {as_of.date()}  ({len(df)} tickers)")

    df["forward_return_5d"] = [forward_return(t, as_of, days=5) for t in df["ticker"]]
    if not forward_returns_available(df["forward_return_5d"], as_of, days=5):
        print(df[["ticker", SIGNAL_COL, DELTA_COL, "forward_return_5d"]].to_string(index=False))
        return

    valid = df.dropna(subset=["forward_return_5d"])
    for col in (SIGNAL_COL, DELTA_COL):
        s = valid.dropna(subset=[col])
        if len(s) < 3:
            print(f"   IC({col}): insufficient non-NaN (n={len(s)})")
            continue
        ic = compute_ic(s[col], s["forward_return_5d"])
        print(f"   IC({col} → 5d fwd return) = {ic:.4f}  (n={len(s)}, indicative only)")
    print("\nSign convention: slope<0 = backwardation/stress. Negative IC "
          "(low slope ranks high → higher fwd ret) would support the "
          "mean-reversion hypothesis.")


if __name__ == "__main__":
    main()
