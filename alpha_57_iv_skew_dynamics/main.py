#!/usr/bin/env python3
"""Compute IV Skew Dynamics alpha signal — cross-sectional 25Δ put-call skew change."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime

from common.universe import FOCUS_TICKERS

# Parameters
NEAR_DTE = 30
FAR_DTE = 75
FAR_DTE_MIN = 60
FAR_DTE_MAX = 90
PUT_MONEYNESS = 0.95
CALL_MONEYNESS = 1.05

def compute_25delta_skew(ticker_str, exp_date):
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get('currentPrice') or info.get('regularMarketPrice')
        if price is None or price <= 0:
            return None
            
        chain = tq.option_chain(exp_date)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)
        
        # Fix dtypes
        df['volume'] = df['volume'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        df['openInterest'] = df['openInterest'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        
        df = df[
            ((df['volume'] > 10) | (df['openInterest'] > 100)) &
            (df['impliedVolatility'].notna()) &
            (df['impliedVolatility'] > 0.05) &
            (df['impliedVolatility'] < 3.0) &
            (df['lastPrice'] > 0)
        ].copy()
        
        if len(df) < 10:
            return None
            
        put_strikes = df[df['strike'] <= PUT_MONEYNESS * price]
        call_strikes = df[df['strike'] >= CALL_MONEYNESS * price]
        
        put_iv = put_strikes['impliedVolatility']
        call_iv = call_strikes['impliedVolatility']
        
        if len(put_strikes) < 5 or len(call_strikes) < 5:
            return None
            
        put_med = put_strikes['impliedVolatility'].median()
        call_med = call_strikes['impliedVolatility'].median()
        skew = put_med - call_med
        
        return {
            'ticker': ticker_str,
            'current_price': round(price, 2),
            'put_iv': round(put_med, 4),
            'call_iv': round(call_med, 4),
            'skew': round(skew, 4),
            'skew_pct': round(skew / call_med if call_med > 0 else 0, 4),
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str} {exp_date}: {e}")
        return None

def get_valid_expirations(ticker):
    try:
        tq = yf.Ticker(ticker)
        expiries = list(tq.options)
        now = datetime.now()
        valid = []
        for exp in expiries:
            try:
                d = datetime.strptime(exp, "%Y-%m-%d")
                dte = (d.date() - now.date()).days
                if dte > 0 and dte <= 180 and dte > 2:
                    valid.append((d, dte, exp))
            except:
                continue
        valid.sort(key=lambda x: x[1])
        return valid
    except:
        return []

def find_near_far(valid_exps):
    near, far = None, None
    for d, dte, exp in valid_exps:
        if abs(dte - NEAR_DTE) <= 3 and near is None:
            near = (d, dte, exp)
        if FAR_DTE_MIN <= dte <= FAR_DTE_MAX and far is None:
            far = (d, dte, exp)
    return near, far

if __name__ == "__main__":
    print(f"🔍 IV Skew Dynamics — alpha_57_iv_skew_dynamics — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    results = []
    
    for t in FOCUS_TICKERS:
        exps = get_valid_expirations(t)
        if not exps:
            print(f"  {t}: No valid expirations")
            continue
        near, far = find_near_far(exps)
        if not near or not far:
            print(f"  {t}: Could not find near ({near}) or far ({far}) expirations")
            continue
        near_res = compute_25delta_skew(t, near[2])
        far_res = compute_25delta_skew(t, far[2])
        if not near_res or not far_res:
            print(f"  {t}: Failed skew computation for {near[2]} or {far[2]}")
            continue
        results.append({
            'ticker': t,
            'current_price': near_res['current_price'],
            'near_iv': near_res['put_iv'],
            'far_iv': far_res['put_iv'],
            'skew': near_res['skew'] - far_res['skew'],
            'skew_pct': near_res['skew_pct'] - far_res['skew_pct'],
            'near_dte': near[1],
            'far_dte': far[1],
        })
        print(f"  {t}: Near({near[1]}d)={near_res['put_iv']:.4f} Far({far[1]}d)={far_res['put_iv']:.4f} SkewΔ={near_res['skew'] - far_res['skew']:+.4f} ({near_res['skew_pct'] - far_res['skew_pct']:+.2%})")
    
    if not results:
        print("No data collected.")
        exit(1)
        
    df = pd.DataFrame(results)
    print(f"\n{'Ticker':<8} {'Price':>8} {'Near IV':>8} {'Far IV':>8} {'Skew':>8} {'Skew%':>8} {'Near DTE':>9} {'Far DTE':>8}")
    print("-" * 80)
    for _, r in df.iterrows():
        print(f"{r['ticker']:<8} {r['current_price']:>8.2f} {r['near_iv']:>8.4f} {r['far_iv']:>8.4f} {r['skew']:>+8.4f} {r['skew_pct']:>+8.2%} {r['near_dte']:>9d} {r['far_dte']:>8d}")
    
    print("\n💡 Interpretation:")
    print("   Positive skew → put IV > call IV (downside fear); rising Δskew = increasing fear.")
    print("   Negative skew → call IV > put IV (upside bias); falling Δskew = fear fading.")
    
    os.makedirs("data", exist_ok=True)
    path = "data/iv_skew_dynamics57_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total cost: ~$0.10-0.25 per run")