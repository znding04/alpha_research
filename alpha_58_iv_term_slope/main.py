#!/usr/bin/env python3
"""Compute IV Term Structure Slope alpha signal — short vs long DTE ATM IV slope."""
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
SHORT_DTE = 7
SHORT_DTE_MIN = 5
SHORT_DTE_MAX = 10
LONG_DTE = 60
LONG_DTE_MIN = 45
LONG_DTE_MAX = 75

def compute_atm_iv(ticker_str, exp_date):
    """Compute ATM IV for a given expiration."""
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
        
        # ATM IV: median of strikes within ±2% moneyness
        moneyness = df['strike'] / price
        atm_candidates = df[(moneyness >= 0.98) & (moneyness <= 1.02) & (df['impliedVolatility'] > 0.05)]
        
        if len(atm_candidates) >= 3:
            atm_iv = atm_candidates['impliedVolatility'].median()
        else:
            valid_strikes = df[df['impliedVolatility'] > 0.05]
            if len(valid_strikes) == 0:
                return None
            atm_idx = (valid_strikes['strike'] - price).abs().idxmin()
            atm_iv = valid_strikes.loc[atm_idx, 'impliedVolatility']
        
        return {
            'ticker': ticker_str,
            'current_price': round(price, 2),
            'atm_iv': round(atm_iv, 4),
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str} {exp_date}: {e}")
        return None

def get_valid_expirations(ticker):
    """Get valid expiration dates."""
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

def find_short_long(valid_exps):
    """Find short and long DTE expirations."""
    short, long = None, None
    for d, dte, exp in valid_exps:
        if SHORT_DTE_MIN <= dte <= SHORT_DTE_MAX and short is None:
            short = (d, dte, exp)
        if LONG_DTE_MIN <= dte <= LONG_DTE_MAX and long is None:
            long = (d, dte, exp)
    return short, long

if __name__ == "__main__":
    print(f"🔍 IV Term Structure Slope — alpha_58_iv_term_slope — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    results = []
    
    for t in FOCUS_TICKERS:
        exps = get_valid_expirations(t)
        if not exps:
            print(f"  {t}: No valid expirations")
            continue
        short, long = find_short_long(exps)
        if not short or not long:
            print(f"  {t}: Could not find short ({short}) or long ({long}) expirations")
            continue
        short_res = compute_atm_iv(t, short[2])
        long_res = compute_atm_iv(t, long[2])
        if not short_res or not long_res:
            print(f"  {t}: Failed ATM IV computation for {short[2]} or {long[2]}")
            continue
        
        # Slope: (long_iv - short_iv) / long_iv
        # Positive slope = normal term structure (contango)
        # Negative slope = inverted term structure (backwardation)
        slope = (long_res['atm_iv'] - short_res['atm_iv']) / long_res['atm_iv'] if long_res['atm_iv'] > 0 else 0
        
        results.append({
            'ticker': t,
            'current_price': short_res['current_price'],
            'short_iv': short_res['atm_iv'],
            'long_iv': long_res['atm_iv'],
            'slope': round(slope, 4),
            'short_dte': short[1],
            'long_dte': long[1],
        })
        print(f"  {t}: Short({short[1]}d)={short_res['atm_iv']:.4f} Long({long[1]}d)={long_res['atm_iv']:.4f} Slope={slope:+.4f}")
    
    if not results:
        print("No data collected.")
        exit(1)
        
    df = pd.DataFrame(results)
    print(f"\n{'Ticker':<8} {'Price':>8} {'Short IV':>8} {'Long IV':>8} {'Slope':>8} {'Short DTE':>10} {'Long DTE':>9}")
    print("-" * 80)
    for _, r in df.iterrows():
        print(f"{r['ticker']:<8} {r['current_price']:>8.2f} {r['short_iv']:>8.4f} {r['long_iv']:>8.4f} {r['slope']:>+8.4f} {r['short_dte']:>10d} {r['long_dte']:>9d}")
    
    print("\n💡 Interpretation:")
    print("   Positive slope → normal term structure (contango); long-dated IV > short-dated IV.")
    print("   Negative slope → inverted term structure (backwardation); short-dated IV > long-dated IV.")
    print("   Mean-reversion signal: extreme slopes may revert to historical norms.")
    
    os.makedirs("data", exist_ok=True)
    path = "data/iv_term_slope58_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total cost: ~$0.10-0.25 per run")