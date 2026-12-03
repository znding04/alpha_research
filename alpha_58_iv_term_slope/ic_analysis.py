#!/usr/bin/env python3
"""IC analysis for IV Term Structure Slope alpha signal."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from common.utils import compute_ic, compute_signal_metrics, signal_as_of, forward_return, forward_returns_available
from common.universe import FOCUS_TICKERS

def load_signal():
    """Load latest signal snapshot."""
    path = "data/iv_term_slope58_latest.csv"
    if not os.path.exists(path):
        print(f"❌ Signal file not found: {path}")
        return None
    df = pd.read_csv(path)
    return df

def compute_ic_analysis(signal_df):
    """Compute IC between signal and forward returns."""
    as_of = signal_as_of("data/iv_term_slope58_latest.csv")
    print(f"📅 Signal as of: {as_of.date()}")
    
    # Compute forward returns for each ticker
    forward_rets = []
    for _, row in signal_df.iterrows():
        ticker = row['ticker']
        ret_5d = forward_return(ticker, as_of, days=5)
        forward_rets.append(ret_5d)
    
    signal_df['forward_return_5d'] = forward_rets
    
    # Check if we have valid forward returns
    if not forward_returns_available(signal_df['forward_return_5d'], as_of, days=5):
        return None
    
    # Compute IC
    ic = compute_ic(signal_df['slope'], signal_df['forward_return_5d'])
    
    print(f"\n📊 IC Analysis:")
    print(f"   IC (5-day forward return): {ic:.4f}")
    print(f"   Interpretation: {'Positive' if ic > 0 else 'Negative'} correlation between slope and forward returns")
    
    return ic

if __name__ == "__main__":
    print(f"🔍 IV Term Structure Slope IC Analysis — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    
    signal_df = load_signal()
    if signal_df is None:
        exit(1)
    
    print(f"\nLoaded {len(signal_df)} tickers")
    print(signal_df.to_string(index=False))
    
    ic = compute_ic_analysis(signal_df)
    
    if ic is not None:
        print(f"\n✅ IC computed successfully: {ic:.4f}")
    else:
        print("\n⏳ IC not available yet (need forward returns)")