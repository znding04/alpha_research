#!/usr/bin/env python3
"""IV Rank Percentile alpha signal.

Computes where the current ATM IV falls within its trailing 1-year IV range.
Signal = percentile rank of current IV vs historical IV proxy distribution.

- IV percentile > 80 → IV historically high → mean-reversion: sell vol / long convexity
- IV percentile < 20 → IV historically low → mean-reversion: buy vol / long vol

IV proxy history: yfinance daily closing prices (trailing 1y) → rolling 20-day
annualized realized vol → annualized IV proxy. Current IV comes from the
nearest-yfinance-expiration ATM option chain. Percentile = fraction of past
daily IV proxies below current IV.

Uses yfinance only (no paid APIs). Output saved to data/iv_rank_percentile_latest.csv.
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime

from common.universe import TICKERS


def get_atm_iv(ticker_str):
    """Get current ATM IV via nearest meaningful expiration (>2 DTE, <=180 DTE)."""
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
                    valid_exps.append(d)
            except ValueError:
                continue
        valid_exps.sort()

        if not valid_exps:
            return None

        target_exp = min(
            [e for e in valid_exps if (e - now).days > 2],
            default=valid_exps[0]
        )
        target_str = target_exp.strftime("%Y-%m-%d")
        chain = tq.option_chain(target_str)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)

        # Fix numpy int64 volume/OI dtypes for proper comparison
        df['volume'] = df['volume'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        df['openInterest'] = df['openInterest'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

        df = df[
            ((df['volume'] > 10) | (df['openInterest'] > 100)) &
            (df['impliedVolatility'].notna()) &
            (df['impliedVolatility'] > 0.01) &
            (df['impliedVolatility'] < 3.0) &
            (df['lastPrice'] > 0)
        ].copy()

        if len(df) < 10:
            return None

        moneyness = df['strike'] / current_price
        atm_candidates = df[(moneyness >= 0.98) & (moneyness <= 1.02) & (df['impliedVolatility'] > 0.05)]
        if len(atm_candidates) >= 3:
            atm_iv = atm_candidates['impliedVolatility'].median()
        else:
            valid_strikes = df[df['impliedVolatility'] > 0.05]
            if len(valid_strikes) == 0:
                return None
            atm_idx = (valid_strikes['strike'] - current_price).abs().idxmin()
            atm_iv = valid_strikes.loc[atm_idx, 'impliedVolatility']

        return atm_iv

    except Exception as e:
        print(f"  ⚠️ {ticker_str} ATM IV: {e}")
        return None


def build_iv_history(ticker_str, days=365):
    """Build trailing IV proxy history from yfinance daily closes.

    Returns annualized IV proxy series (decimal, e.g., 0.20 = 20% vol).
    Uses rolling 20-trading-day annualized std of log returns.
    """
    try:
        tq = yf.Ticker(ticker_str)
        hist = tq.history(period=f"{days}d", interval="1d", auto_adjust=False)
        if hist.empty or 'Close' not in hist.columns:
            return None
        closes = hist['Close'].dropna()
        if len(closes) < 25:
            return None
        log_ret = np.log(closes / closes.shift(1)).dropna()
        if len(log_ret) < 20:
            return None
        # Rolling 20-day annualized IV proxy
        iv_proxy = log_ret.rolling(window=20).std() * np.sqrt(252)
        iv_proxy = iv_proxy.dropna()
        return iv_proxy
    except Exception as e:
        print(f"  ⚠️ {ticker_str} history: {e}")
        return None


def compute_iv_percentile(ticker_str, history_days=365):
    """Compute IV percentile of current ATM IV vs trailing IV proxy history."""
    atm_iv = get_atm_iv(ticker_str)
    if atm_iv is None:
        return None

    iv_hist = build_iv_history(ticker_str, days=history_days)
    if iv_hist is None or len(iv_hist) < 20:
        return None

    # Current price
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        current_price = info.get('currentPrice') or info.get('regularMarketPrice')
    except Exception:
        current_price = None

    percentile = float((iv_hist.values < atm_iv).mean() * 100)

    return {
        'ticker': ticker_str,
        'current_price': round(current_price, 2) if current_price else None,
        'current_iv': round(atm_iv, 4),
        'iv_percentile': round(percentile, 2),
        'n_history_days': len(iv_hist),
    }


if __name__ == "__main__":
    print(f"\n📈 IV Rank Percentile Alpha Signal — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    results = []
    for t in TICKERS:
        r = compute_iv_percentile(t)
        if r:
            results.append(r)

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)
    print(df.to_string(index=False))

    print("\nInterpretation:")
    for _, r in df.iterrows():
        pct = r['iv_percentile']
        if pd.isna(pct):
            print(f"  {r['ticker']}: N/A")
            continue
        if pct > 80:
            print(f"  {r['ticker']}: {pct:.1f}% → HIGH IV → mean-reversion (sell vol / long convexity)")
        elif pct < 20:
            print(f"  {r['ticker']}: {pct:.1f}% → LOW IV → mean-reversion (buy vol / long vol)")
        else:
            print(f"  {r['ticker']}: {pct:.1f}% → NEUTRAL")

    # Save
    os.makedirs("data", exist_ok=True)
    path = "data/iv_rank_percentile_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total cost: ~$0.10-0.30 per run\n")
