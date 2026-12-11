#!/usr/bin/env python3
"""IC analysis for IV Skew Dynamics alpha signal."""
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
    path = "data/iv_skew_dynamics68_latest.csv"
    if not os.path.exists(path):
        print(f"❌ Signal file not found: {path}")
        return None
    df = pd.read_csv(path)
    return df

def compute_ic_analysis(signal_df):
    """Compute IC between signal and forward returns."""
    as_of = signal_as_of("data/iv_skew_dynamics68_latest.csv")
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

    # Compute IC for multiple signal variants
    print(f"\n📊 IC Analysis (5-day forward return):")
    
    # Primary signal: normalized skew
    ic_skew_norm = compute_ic(signal_df['skew_norm'], signal_df['forward_return_5d'])
    print(f"   IC (skew_norm):        {ic_skew_norm:.4f}")
    
    # Raw skew
    ic_skew = compute_ic(signal_df['skew'], signal_df['forward_return_5d'])
    print(f"   IC (skew):             {ic_skew:.4f}")
    
    # 25-delta skew
    ic_skew25 = compute_ic(signal_df['skew_25d'], signal_df['forward_return_5d'])
    print(f"   IC (skew_25d):         {ic_skew25:.4f}")
    
    # ATM IV (control)
    ic_atm = compute_ic(signal_df['atm_iv'], signal_df['forward_return_5d'])
    print(f"   IC (atm_iv):           {ic_atm:.4f}")

    # Pick best signal
    ics = {
        'skew_norm': ic_skew_norm,
        'skew': ic_skew,
        'skew_25d': ic_skew25,
        'atm_iv': ic_atm,
    }
    best_signal = max(ics, key=lambda k: abs(ics[k]) if not np.isnan(ics[k]) else -1)
    best_ic = ics[best_signal]
    
    print(f"\n   Best signal: {best_signal} (IC={best_ic:+.4f})")
    print(f"   Interpretation: {'Positive' if best_ic > 0 else 'Negative'} correlation with 5-day forward returns")

    return {'best_signal': best_signal, 'best_ic': best_ic, 'all_ics': ics}

if __name__ == "__main__":
    print(f"🔍 IV Skew Dynamics IC Analysis — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    signal_df = load_signal()
    if signal_df is None:
        exit(1)

    print(f"\nLoaded {len(signal_df)} tickers")
    print(signal_df[['ticker','current_price','atm_iv','skew','skew_norm','skew_25d','dte']].to_string(index=False))

    result = compute_ic_analysis(signal_df)

    if result:
        print(f"\n✅ IC computed successfully")
    else:
        print("\n⏳ IC not available yet (need forward returns)")