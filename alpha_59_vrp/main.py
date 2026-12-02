#!/usr/bin/env python3
"""Compute VRP (Variance Risk Premium) alpha signal — IV² minus RV²."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta

from common.universe import FOCUS_TICKERS

# Parameters
ATM_IV_DTE = 30         # Nearest liquid expiration DTE window (±5 days)
RV_LOOKBACK = 20        # Trading days for realized vol window
RV_ANNUALIZATION = 252  # Trading days per year
IV_MONEYNESS_LOW = 0.95
IV_MONEYNESS_HIGH = 1.05
MIN_VOL = 0.03          # Minimum annualized IV threshold (3%)
MAX_VOL = 3.0           # Maximum annualized IV threshold (300%)

def compute_atm_iv(ticker_str, dte_target=None):
    """Compute ATM implied volatility for a ticker."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get('currentPrice') or info.get('regularMarketPrice')
        if price is None or price <= 0:
            return None

        expirations = list(tq.options)
        now = datetime.now()

        # Filter expirations: valid future date, <= 180 DTE
        valid_exps = []
        for e in expirations:
            try:
                d = datetime.strptime(e, "%Y-%m-%d")
                dte = (d.date() - now.date()).days
                if dte > 0 and dte <= 180:
                    valid_exps.append((d, dte, e))
            except ValueError:
                continue

        if not valid_exps:
            return None

        # Sort by DTE and pick nearest to target
        valid_exps.sort(key=lambda x: abs(x[1] - ATM_IV_DTE))
        target_exp = valid_exps[0][2]

        chain = tq.option_chain(target_exp)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)

        # Fix dtypes
        df['volume'] = df['volume'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        df['openInterest'] = df['openInterest'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

        # Liquidity + valid IV + reasonable price filter
        df = df[
            ((df['volume'] > 10) | (df['openInterest'] > 100)) &
            (df['impliedVolatility'].notna()) &
            (df['impliedVolatility'] > MIN_VOL) &
            (df['impliedVolatility'] < MAX_VOL) &
            (df['lastPrice'] > 0)
        ].copy()

        if len(df) < 10:
            return None

        # ATM IV: median of strikes within ±5% moneyness
        moneyness = df['strike'] / price
        atm_candidates = df[(moneyness >= IV_MONEYNESS_LOW) & (moneyness <= IV_MONEYNESS_HIGH) & (df['impliedVolatility'] > 0)]

        if len(atm_candidates) >= 3:
            atm_iv = atm_candidates['impliedVolatility'].median()
        else:
            valid_strikes = df[df['impliedVolatility'] > 0.01]
            if len(valid_strikes) == 0:
                return None
            atm_idx = (valid_strikes['strike'] - price).abs().idxmin()
            atm_iv = valid_strikes.loc[atm_idx, 'impliedVolatility']

        return {
            'ticker': ticker_str,
            'current_price': round(price, 2),
            'atm_iv': round(atm_iv, 4),
            'expiration': target_exp,
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {e}")
        return None

def compute_realized_vol(ticker_str, lookback=20):
    """Compute trailing close-to-close realized volatility (annualized)."""
    try:
        tq = yf.Ticker(ticker_str)
        # Fetch ~2x lookback calendar days to ensure enough trading days
        hist = tq.history(start=(datetime.now() - timedelta(days=lookback * 2)).strftime("%Y-%m-%d"),
                          end=datetime.now().strftime("%Y-%m-%d"),
                          auto_adjust=True)["Close"]
        if len(hist) < lookback + 2:
            print(f"  [DEBUG] {ticker_str}: insufficient history len={len(hist)}")
            return None
        # Use last `lookback` trading days
        hist = hist.iloc[-lookback:]
        # Daily log returns
        log_ret = np.log(hist / hist.shift(1)).dropna()
        if len(log_ret) < lookback - 1:
            print(f"  [DEBUG] {ticker_str}: insufficient log_ret len={len(log_ret)}")
            return None
        # Annualized RV
        rv = log_ret.std() * np.sqrt(RV_ANNUALIZATION)
        return float(rv)
    except Exception as e:
        print(f"  [DEBUG] {ticker_str} RV ERROR: {type(e).__name__}: {e}")
        return None

if __name__ == "__main__":
    print(f"🔍 VRP (Variance Risk Premium) — alpha_59_vrp — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    results = []

    for t in FOCUS_TICKERS:
        iv_res = compute_atm_iv(t)
        if iv_res is None:
            print(f"  {t}: Failed ATM IV computation")
            continue

        rv = compute_realized_vol(t, lookback=RV_LOOKBACK)
        if rv is None:
            print(f"  {t}: Failed RV computation, skipping")
            continue

        # VRP = IV² - RV² (both in annualized variance units)
        # Positive VRP → IV > RV → overpriced volatility (short vol premium)
        # Negative VRP → IV < RV → underpriced volatility (rich vol)
        vrp = (iv_res['atm_iv'] ** 2) - (rv ** 2)
        vrp_ratio = vrp / (rv ** 2) if rv != 0 else None

        results.append({
            'ticker': t,
            'current_price': iv_res['current_price'],
            'atm_iv': iv_res['atm_iv'],
            'realized_vol': round(rv, 4),
            'vrp': round(vrp, 4),
            'vrp_ratio': round(vrp_ratio, 4) if vrp_ratio is not None else None,
            'expiration': iv_res['expiration'],
        })
        print(f"  {t}: IV={iv_res['atm_iv']:.4f}, RV={rv:.4f}, VRP={vrp:+.4f} ({vrp_ratio:+.2%} ratio)")

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)
    # Sort by absolute VRP (most extreme first)
    df = df.reindex(df['vrp'].abs().sort_index(ascending=False).index)

    print(f"\n{'Ticker':<8} {'Price':>8} {'ATM IV':>8} {'RV':>8} {'VRP':>8} {'VRP%':>8}")
    print("-" * 60)
    for _, r in df.iterrows():
        print(f"{r['ticker']:<8} {r['current_price']:>8.2f} {r['atm_iv']:>8.4f} {r['realized_vol']:>8.4f} {r['vrp']:>+8.4f} {str(r['vrp_ratio'] or ''):>8}")

    print("\n💡 Interpretation:")
    print("   VRP > 0 → Implied vol > Realized vol → short volatility premium")
    print("   VRP < 0 → Implied vol < Realized vol → rich volatility")
    print("   VRP_ratio > 0 → IV² exceeds RV² (annualized); magnitude shows extent")
    print("   Typical: VRP tends to be slightly negative on average, positive in crisis")

    os.makedirs("data", exist_ok=True)
    path = "data/vrp59_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total cost: ~$0.10-0.25 per run")