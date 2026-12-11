#!/usr/bin/env python3
"""Compute IV Skew Dynamics alpha signal — put-call skew level and change."""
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
TARGET_DTE = 30
DTE_MIN = 20
DTE_MAX = 45
MONEYNESS_LOW = 0.90
MONEYNESS_HIGH = 1.10

def get_valid_expirations(ticker):
    """Get valid expiration dates for a ticker."""
    try:
        tq = yf.Ticker(ticker)
        expiries = list(tq.options)
        now = datetime.now()
        valid = []
        for exp in expiries:
            try:
                d = datetime.strptime(exp, "%Y-%m-%d")
                dte = (d.date() - now.date()).days
                if DTE_MIN <= dte <= DTE_MAX:
                    valid.append((d, dte, exp))
            except:
                continue
        valid.sort(key=lambda x: abs(x[1] - TARGET_DTE))
        return valid
    except:
        return []

def compute_skew_metrics(ticker_str, exp_dates):
    """Compute put-call skew metrics, trying multiple expirations."""
    for exp_date in exp_dates:
        res = _compute_skew_single(ticker_str, exp_date)
        if res:
            return res
    return None

def _compute_skew_single(ticker_str, exp_date):
    """Compute put-call skew metrics for a single expiration."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get('currentPrice') or info.get('regularMarketPrice')
        if price is None or price <= 0:
            return None

        chain = tq.option_chain(exp_date)
        calls = chain.calls.copy()
        puts = chain.puts.copy()

        # Fix dtypes for both
        for df in (calls, puts):
            df['volume'] = df['volume'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
            df['openInterest'] = df['openInterest'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

        # Filter liquid options with valid IV - more lenient
        for df in (calls, puts):
            mask = (
                ((df['volume'] > 5) | (df['openInterest'] > 50)) &
                (df['impliedVolatility'].notna()) &
                (df['impliedVolatility'] > 0.03) &
                (df['impliedVolatility'] < 5.0) &
                (df['lastPrice'] > 0)
            )
            df.drop(df[~mask].index, inplace=True)

        if len(calls) < 3 or len(puts) < 3:
            return None

        # Moneyness filter - wider for robustness
        calls = calls[(calls['strike'] / price >= 0.80) & (calls['strike'] / price <= 1.20)]
        puts = puts[(puts['strike'] / price >= 0.80) & (puts['strike'] / price <= 1.20)]

        if len(calls) < 2 or len(puts) < 2:
            return None

        # Compute median IV for calls and puts
        call_iv_median = calls['impliedVolatility'].median()
        put_iv_median = puts['impliedVolatility'].median()

        # Skew: put IV - call IV (positive = puts more expensive = downside fear)
        skew = put_iv_median - call_iv_median

        # 25-delta skew approximation: 90% put IV - 110% call IV
        put_otm = puts[puts['strike'] / price <= 0.95]
        call_otm = calls[calls['strike'] / price >= 1.05]
        skew_25d = (put_otm['impliedVolatility'].median() - call_otm['impliedVolatility'].median()) if len(put_otm) >= 2 and len(call_otm) >= 2 else np.nan

        # ATM IV (average of call/put ATM) - wider band
        atm_calls = calls[(calls['strike'] / price >= 0.95) & (calls['strike'] / price <= 1.05)]
        atm_puts = puts[(puts['strike'] / price >= 0.95) & (puts['strike'] / price <= 1.05)]
        if len(atm_calls) >= 2 and len(atm_puts) >= 2:
            atm_iv = np.nanmedian([atm_calls['impliedVolatility'].median(), atm_puts['impliedVolatility'].median()])
        elif len(calls) >= 1 and len(puts) >= 1:
            call_atm_idx = (calls['strike'] - price).abs().idxmin()
            put_atm_idx = (puts['strike'] - price).abs().idxmin()
            atm_iv = np.nanmedian([calls.loc[call_atm_idx, 'impliedVolatility'], puts.loc[put_atm_idx, 'impliedVolatility']])
        else:
            atm_iv = np.nan

        # Normalize skew by ATM IV (skew ratio)
        skew_norm = skew / atm_iv if atm_iv and atm_iv > 0 else np.nan

        return {
            'ticker': ticker_str,
            'current_price': round(price, 2),
            'atm_iv': round(atm_iv, 4) if not np.isnan(atm_iv) else np.nan,
            'call_iv_median': round(call_iv_median, 4),
            'put_iv_median': round(put_iv_median, 4),
            'skew': round(skew, 4),
            'skew_norm': round(skew_norm, 4) if not np.isnan(skew_norm) else np.nan,
            'skew_25d': round(skew_25d, 4) if not np.isnan(skew_25d) else np.nan,
            'dte': (datetime.strptime(exp_date, "%Y-%m-%d").date() - datetime.now().date()).days,
            'exp_date': exp_date,
            'n_calls': len(calls),
            'n_puts': len(puts),
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str} {exp_date}: {e}")
        return None

if __name__ == "__main__":
    print(f"🔍 IV Skew Dynamics — alpha_68_iv_skew_dynamics — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    results = []

    for t in FOCUS_TICKERS:
        exps = get_valid_expirations(t)
        if not exps:
            print(f"  {t}: No valid expirations in {DTE_MIN}-{DTE_MAX} DTE")
            continue
        exp_dates = [e[2] for e in exps]  # list of expiration strings
        res = compute_skew_metrics(t, exp_dates)
        if not res:
            print(f"  {t}: Failed skew computation for all expirations")
            continue
        results.append(res)
        print(f"  {t}: DTE={res['dte']} ATM_IV={res['atm_iv']:.4f} Call={res['call_iv_median']:.4f} Put={res['put_iv_median']:.4f} Skew={res['skew']:+.4f} Skew_norm={res['skew_norm']:+.4f} Skew25d={res['skew_25d']:+.4f}")

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)
    print(f"\n{'Ticker':<8} {'Price':>8} {'ATM_IV':>8} {'Call_IV':>8} {'Put_IV':>8} {'Skew':>8} {'Skew_norm':>10} {'Skew25d':>9} {'DTE':>5}")
    print("-" * 90)
    for _, r in df.iterrows():
        print(f"{r['ticker']:<8} {r['current_price']:>8.2f} {r['atm_iv']:>8.4f} {r['call_iv_median']:>8.4f} {r['put_iv_median']:>8.4f} {r['skew']:>+8.4f} {r['skew_norm']:>+10.4f} {r['skew_25d']:>+9.4f} {int(r['dte']):>5}")

    print("\n💡 Interpretation:")
    print("   Positive skew → puts > calls (downside fear, risk premium)")
    print("   Negative skew → calls > puts (upside speculation)")
    print("   Skew_norm normalizes by ATM IV for cross-ticker comparison")
    print("   Mean-reversion signal: extreme skew_norm may revert to historical norms")

    os.makedirs("data", exist_ok=True)
    path = "data/iv_skew_dynamics68_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total cost: ~$0.15-0.30 per run")