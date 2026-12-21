#!/usr/bin/env python3
"""IV Skew Dynamics (Δskew) — put-call skew change over time, vs forward returns."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime
from common.universe import FOCUS_TICKERS

HISTORY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "iv_skew77_history.json")
LATEST_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "iv_skew77_latest.csv")


def _load_history():
    if not os.path.exists(HISTORY_PATH):
        return {}
    import json
    with open(HISTORY_PATH) as f:
        return json.load(f)


def _load_last_skew(ticker):
    hist = _load_history()
    for t, d in hist.items():
        if t == ticker:
            return d.get("skew", None)
    return None


def compute_skew(ticker_str):
    """Compute put-call skew at nearest liquid expiration. Returns dict or None."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        current_price = info.get('currentPrice') or info.get('regularMarketPrice')
        if current_price is None or current_price <= 0:
            return None
        expirations = list(tq.options)
        now = datetime.now()
        valid_exps = []
        for e in expirations:
            try:
                d = datetime.strptime(e, "%Y-%m-%d")
                if d.date() > now.date() and (d - now).days <= 180:
                    valid_exps.append((d, e))
            except ValueError:
                continue
        valid_exps.sort(key=lambda x: x[0])
        if not valid_exps:
            return None
        target_str = valid_exps[0][1]

        chain = tq.option_chain(target_str)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)
        # Fix dtypes: volume/OI are numpy int64; fillna(0) then astype(int)
        df['volume'] = df['volume'].fillna(0).astype(int)
        df['openInterest'] = df['openInterest'].fillna(0).astype(int)
        df = df[
            ((df['volume'] > 10) | (df['openInterest'] > 100)) &
            (df['impliedVolatility'].notna()) &
            (df['impliedVolatility'] > 0.01) &
            (df['impliedVolatility'] < 3.0) &
            (df['lastPrice'] > 0)
        ].copy()
        if len(df) < 5:
            return None

        calls = chain.calls.copy()
        calls['putCall'] = 'C'
        puts = chain.puts.copy()
        puts['putCall'] = 'P'
        df = pd.concat([calls, puts], ignore_index=True)
        df['volume'] = df['volume'].fillna(0).astype(int)
        df['openInterest'] = df['openInterest'].fillna(0).astype(int)
        df = df[
            ((df['volume'] > 10) | (df['openInterest'] > 100)) &
            (df['impliedVolatility'].notna()) &
            (df['impliedVolatility'] > 0.01) &
            (df['impliedVolatility'] < 3.0) &
            (df['lastPrice'] > 0)
        ].copy()

        put_df = df[(df['strike'] < current_price) & (df['putCall'] == 'P')]
        call_df = df[(df['strike'] > current_price) & (df['putCall'] == 'C')]
        if put_df.empty or call_df.empty:
            return None
        put_m = current_price * 0.925
        call_m = current_price * 1.075
        put_iv_val = put_df.loc[(put_df['strike'] - put_m).abs().idxmin(), 'impliedVolatility']
        call_iv_val = call_df.loc[(call_df['strike'] - call_m).abs().idxmin(), 'impliedVolatility']
        if pd.isna(put_iv_val) or pd.isna(call_iv_val):
            return None
        skew = float(put_iv_val) - float(call_iv_val)
        return {'ticker': ticker_str, 'skew': round(skew, 4), 'price': round(current_price, 2), 'exp': target_str}
    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {e}")
        return None


def main():
    print(f"\n🔍 IV Skew Dynamics (Δskew) — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    results = []
    for t in FOCUS_TICKERS:
        r = compute_skew(t)
        if r:
            results.append(r)
    if not results:
        print("No data collected.")
        exit(1)
    df = pd.DataFrame(results)
    print(df.to_string(index=False))

    # Compute delta skew (change from last stored value)
    hist = _load_history()
    delta_skews = {}
    for _, r in df.iterrows():
        prev = _load_last_skew(r['ticker'])
        if prev is not None:
            delta_skews[r['ticker']] = round(r['skew'] - prev, 4)
        else:
            delta_skews[r['ticker']] = None

    # Add delta_skew column to DataFrame
    df['delta_skew'] = df['ticker'].map(delta_skews)

    # Save latest CSV
    os.makedirs(os.path.dirname(LATEST_PATH), exist_ok=True)
    out = df[['ticker', 'price', 'skew', 'delta_skew']].copy()
    out.to_csv(LATEST_PATH, index=False)
    print(f"\n✅ Saved to {LATEST_PATH}")

    # Update history JSON
    import json
    new_hist = {}
    for _, r in df.iterrows():
        new_hist[r['ticker']] = {'skew': r['skew'], 'date': datetime.now().strftime('%Y-%m-%d')}
    with open(HISTORY_PATH, 'w') as f:
        json.dump(new_hist, f, indent=2)
    print(f"✅ Updated history: {HISTORY_PATH}")


if __name__ == "__main__":
    main()
