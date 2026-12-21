#!/usr/bin/env python3
"""IC Analysis for IV Skew Dynamics signal."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
import numpy as np

from common.utils import compute_ic, forward_returns_available, forward_return

def main():
    print("📊 IV Skew Dynamics IC Analysis")
    print("=" * 50)
    
    # Load latest data
    latest_path = "data/iv_skew77_latest.csv"
    df = pd.read_csv(latest_path)
    
    if 'delta_skew' not in df.columns or df['delta_skew'].isna().all():
        print("❌ No delta_skew data available")
        return
        
    print(f"Loaded {len(df)} tickers with delta_skew data")
    
    # Compute IC for each ticker against 5-day forward returns
    ic_results = []
    for ticker in df['ticker'].unique():
        ticker_df = df[df['ticker'] == ticker].copy()
        if len(ticker_df) < 2:
            print(f"⚠️  {ticker}: insufficient data ({len(ticker_df)} rows)")
            continue
            
        # Get forward returns for this ticker
        as_of = ticker_df.iloc[-1]['date']
        forward_ret = forward_return(ticker, as_of, days=5)
        
        if forward_ret is None:
            print(f"⚠️  {ticker}: forward returns not available")
            continue
            
        # Create series for compute_ic
        signal_series = ticker_df['delta_skew'].reset_index(drop=True)
        return_series = pd.Series([forward_ret] * len(signal_series))  # Same return for all points in window
        
        ic = compute_ic(signal_series, return_series)
        ic_results.append({'ticker': ticker, 'ic': ic, 'n_obs': len(signal_series)})
        
        if ic is not None:
            print(f"  ✓ {ticker}: IC = {ic:.4f} (n={len(signal_series)})")
        else:
            print(f"  ⚠️  {ticker}: insufficient data")
            
    # Summary
    if ic_results:
        print("\n📊 IC Summary:")
        for res in ic_results:
            status = "✅" if abs(res['ic']) > 0.1 else "⚠️"
            print(f"  {status} {res['ticker']}: IC={res['ic']:.4f} (n={res['n_obs']})")
    else:
        print("❌ No valid IC results")
        

if __name__ == "__main__":
    main()