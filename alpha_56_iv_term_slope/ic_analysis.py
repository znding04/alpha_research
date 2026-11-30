#!/usr/bin/env python3
"""IC analysis for IV Term Structure Slope alpha signal (alpha_56_iv_term_slope).

Compares cross-sectional IV term-structure slope rank with 5-day forward returns.
Hypothesis: high slope (short IV > long IV, steep contango) → equity mean reversion / underperformance.
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta

from common.utils import compute_ic
from common.universe import FOCUS_TICKERS


def load_latest():
    """Load latest IV term slope snapshot from signal-local data/ directory."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "iv_term_slope56_latest.csv")
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)


def compute_forward_returns(tickers, days=5):
    """5-day forward returns for each ticker."""
    rets = {}
    for t in tickers:
        hist = yf.Ticker(t).history(period="3mo", interval="1d")
        if hist.empty or len(hist) < days + 1:
            continue
        closes = hist['Close'].dropna()
        if len(closes) < days + 1:
            continue
        ret = (closes.iloc[-1] / closes.iloc[-days-1]) - 1
        rets[t] = ret
    return rets


def main():
    df = load_latest()
    if df is None:
        print("No IV term slope snapshot found at data/iv_term_slope56_latest.csv")
        return

    # Add forward returns
    fwd = compute_forward_returns(FOCUS_TICKERS, days=5)
    df['fwd_ret_5d'] = df['ticker'].map(fwd)

    # Drop rows with missing fwd returns
    df = df.dropna(subset=['fwd_ret_5d'])

    if len(df) < 2:
        print("Insufficient rows with forward returns for IC computation.")
        return

    # IC between slope (ranked) and forward returns
    # Positive slope → expected short-vol mean reversion (equity underperformance) → negative correlation with fwd returns
    slope_ic = compute_ic(df['slope'], df['fwd_ret_5d'])
    slope_pct_ic = compute_ic(df['slope_pct'], df['fwd_ret_5d'])

    print("\n📈 IV Term Structure Slope IC Analysis (5-day forward returns)")
    print("=" * 50)
    print(f"   Slope IC:       {slope_ic:+.4f}")
    print(f"   Slope% IC:      {slope_pct_ic:+.4f}")
    print("\n   Interpretation: negative IC suggests high slope (short IV rich) predicts lower forward returns (mean reversion).")


if __name__ == "__main__":
    main()