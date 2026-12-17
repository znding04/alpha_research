#!/usr/bin/env python3
"""IV Skew Dynamics alpha signal — nearest-expiry ATM put-call skew.

Signal: skew = median IV(puts within ±2% moneyness) − median IV(calls within ±2% moneyness)
at the nearest expiration with DTE > 2.

Positive skew → puts richer than calls (downside tail-hedge demand / fear).
Negative skew → calls richer than puts (upside speculation / complacency).

Cross-sectional rank over the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ).
This is a simple point-estimate version; delta-interpolated 25Δ skews live in
alpha_02/28/42/51/54, and constant-maturity skews live in alpha_66/67/71.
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

from common.universe import FOCUS_TICKERS

MIN_LIQUID_VOLUME = 10
MIN_LIQUID_OI = 100
MIN_IV = 0.05
MAX_IV = 3.0
MONEYNESS_BAND = 0.02   # ±2% around ATM


def _clean_chain(df):
    """Filter an option chain (calls or puts) for liquidity and sane IV."""
    df = df.copy()
    df['volume'] = df['volume'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
    df['openInterest'] = df['openInterest'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
    return df[
        ((df['volume'] > MIN_LIQUID_VOLUME) | (df['openInterest'] > MIN_LIQUID_OI)) &
        (df['impliedVolatility'].notna()) &
        (df['impliedVolatility'] > MIN_IV) &
        (df['impliedVolatility'] < MAX_IV) &
        (df['lastPrice'] > 0)
    ].copy()


def _atm_iv(chain_df, current_price):
    """Median IV of liquid strikes within ±2% moneyness. Falls back to nearest strike."""
    if len(chain_df) == 0:
        return np.nan
    moneyness = chain_df['strike'] / current_price
    band = chain_df[(moneyness >= 1 - MONEYNESS_BAND) & (moneyness <= 1 + MONEYNESS_BAND)]
    if len(band) >= 2:
        return float(band['impliedVolatility'].median())
    valid = chain_df[chain_df['impliedVolatility'] > MIN_IV]
    if len(valid) == 0:
        return np.nan
    idx = (valid['strike'] - current_price).abs().idxmin()
    return float(valid.loc[idx, 'impliedVolatility'])


def compute_skew(ticker_str):
    """Compute nearest-expiry ATM put-call skew for a single ticker."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        current_price = info.get('currentPrice') or info.get('regularMarketPrice')
        if current_price is None or current_price <= 0:
            return None

        now = datetime.now()
        expirations = list(tq.options)
        target = None
        for e in expirations:
            try:
                d = datetime.strptime(e, "%Y-%m-%d")
                dte = (d.date() - now.date()).days
                if dte > 2 and dte <= 180:
                    if target is None or dte < target[1]:
                        target = (d, dte)
            except ValueError:
                continue
        if target is None:
            return None
        exp_date, dte = target
        exp_str = exp_date.strftime("%Y-%m-%d")

        chain = tq.option_chain(exp_str)
        calls = _clean_chain(chain.calls)
        puts = _clean_chain(chain.puts)

        call_iv = _atm_iv(calls, current_price)
        put_iv = _atm_iv(puts, current_price)

        if np.isnan(call_iv) or np.isnan(put_iv):
            return None

        skew = put_iv - call_iv

        return {
            'ticker': ticker_str,
            'current_price': round(float(current_price), 2),
            'dte': int(dte),
            'expiration': exp_str,
            'call_atm_iv': round(call_iv, 4),
            'put_atm_iv': round(put_iv, 4),
            'iv_skew': round(skew, 4),
            'iv_skew_pct': round(skew * 100, 2),
            'n_calls': int(len(calls)),
            'n_puts': int(len(puts)),
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {e}")
        return None


if __name__ == "__main__":
    print(f"\n📉 IV Skew Dynamics (nearest expiry) — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"Signal: put_atm_iv − call_atm_iv (ATM ±{MONEYNESS_BAND*100:.0f}%, nearest exp >2 DTE)")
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
    cols = ['ticker', 'current_price', 'dte', 'call_atm_iv', 'put_atm_iv',
            'iv_skew', 'iv_skew_pct', 'n_calls', 'n_puts']
    print(df[cols].to_string(index=False))
    print("\n💡 Interpretation:")
    print("   iv_skew > 0 → puts more expensive than calls (tail-hedge demand, downside fear)")
    print("   iv_skew < 0 → calls more expensive than puts (upside speculation, complacency)")
    print("   Cross-sectional rank over focus tickers; rising skew often precedes drawdowns")

    os.makedirs("data", exist_ok=True)
    path = "data/iv_skew_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total cost: ~$0.10-0.30 per run\n")
