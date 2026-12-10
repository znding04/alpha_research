#!/usr/bin/env python3
"""IC analysis for IV Skew Dynamics — alpha_67_iv_skew_dynamics.

Tests whether the CM-30d put-call skew level and its 1d/5d changes predict
5-day forward returns, cross-sectionally across the 6 focus tickers.
Hypothesis: falling skew (fear unwind) predicts positive forward returns,
i.e. IC(delta_skew_5d -> 5d fwd return) < 0. A single-day 6-name IC is
indicative only; a real IC needs daily snapshots pooled over time (see
common.utils.forward_returns_available).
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

SIGNAL_PATH = "data/iv_skew_dyn67_latest.csv"
SIGNAL_COL = "skew_30d_cm"
DELTA_COLS = ("delta_skew_1d", "delta_skew_5d")


def main():
    if not os.path.exists(SIGNAL_PATH):
        print(f"❌ Signal file not found: {SIGNAL_PATH}\n   Run: python3 alpha_67_iv_skew_dynamics/main.py")
        return
    df = pd.read_csv(SIGNAL_PATH)
    as_of = signal_as_of(SIGNAL_PATH)
    print(f"📅 Signal as of: {as_of.date()}  ({len(df)} tickers)")

    df["forward_return_5d"] = [forward_return(t, as_of, days=5) for t in df["ticker"]]
    if not forward_returns_available(df["forward_return_5d"], as_of, days=5):
        print(df[["ticker", SIGNAL_COL, *DELTA_COLS, "forward_return_5d"]].to_string(index=False))
        return

    valid = df.dropna(subset=["forward_return_5d"])
    for col in (SIGNAL_COL, *DELTA_COLS):
        s = valid.dropna(subset=[col])
        if len(s) < 3:
            print(f"   IC({col}): insufficient non-NaN (n={len(s)})")
            continue
        ic = compute_ic(s[col], s["forward_return_5d"])
        print(f"   IC({col} → 5d fwd return) = {ic:.4f}  (n={len(s)}, indicative only)")
    print("\nSign convention: delta_skew < 0 = fear falling. Negative IC "
          "(falling skew ranks low -> higher fwd ret) would support the "
          "fear-unwind hypothesis.")


if __name__ == "__main__":
    main()
