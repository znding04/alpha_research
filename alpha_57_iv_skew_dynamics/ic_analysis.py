#!/usr/bin/env python3
"""IC analysis for IV Skew Dynamics alpha signal (cross-sectional skew change vs forward returns)."""
import os, sys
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
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "iv_skew_dynamics57_latest.csv")
    if not os.path.exists(path):
        return None
    return pd.read_csv(path)

def compute_forward_returns(tickers, days=5):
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
        print("No skew snapshot found at data/iv_skew_dynamics57_latest.csv")
        return

    fwd = compute_forward_returns(FOCUS_TICKERS, days=5)
    df['fwd_ret_5d'] = df['ticker'].map(fwd)
    df = df.dropna(subset=['fwd_ret_5d'])

    if len(df) < 2:
        print("Insufficient rows with forward returns for IC computation.")
        return

    skew_ic = compute_ic(df['skew'], df['fwd_ret_5d'])
    skew_pct_ic = compute_ic(df['skew_pct'], df['fwd_ret_5d'])

    print("\n📈 IV Skew Dynamics IC Analysis (5-day forward returns)")
    print("=" * 50)
    print(f"   Skew IC:       {skew_ic:+.4f}")
    print(f"   Skew% IC:      {skew_pct_ic:+.4f}")
    print("\n   Interpretation: positive skew → put IV richer than call IV (downside fear);")
    print("   rising Δskew (fear building) typically precedes equity underperformance → negative IC.")

if __name__ == "__main__":
    main()