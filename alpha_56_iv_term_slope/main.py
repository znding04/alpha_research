#!/usr/bin/env python3
"""Compute IV Term Structure Slope alpha signal — alpha_56_iv_term_slope.

Signal: ATM IV curve slope (short-dated ATM IV − long-dated ATM IV).

  Positive slope (short > long) = steep contango / mean-reversion SHORT vol.
  Negative slope (long > short) = inverted / backwardation / mean-reversion LONG vol.

Interpretation:
  - steep positive slope (|slope| large) → short-term IV rich vs long-term → expected short vol to mean-revert down (equity overperformance).
  - negative slope → long-term IV rich → expected long vol to mean-revert (equity underperformance).

Cross-sectionally: rank the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ) by slope across expirations.
Hypotheses: large |slope| (steep contango or strong backwardation) → vol mean reversion / stress signal.

Distinct from alpha_48_iv_term_slope:
  - alpha_48 uses ALL tickers (16 names) and its own DTE windows (7-30 short, 30-90 long).
  - alpha_56 uses only the 6 focus tickers and a narrower near-term (7 DTE) vs far-term (45-60 DTE) pair,
    normalized to a percentage slope for cross-sectional comparability.

Files:
- main.py — computes term-structure slope for 6 focus tickers, writes data/iv_term_slope56_latest.csv
- ic_analysis.py — IC vs 5-day forward returns on slope
- notes.md — hypothesis, rationale, design, results, caveats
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

# Near-term (~7 DTE) vs far-term (~45-60 DTE) ATM IV
NEAR_DTE = 7
FAR_DTE_MIN = 45
FAR_DTE_MAX = 60

# Liquidity + IV sanity filters
MIN_LIQUID_VOLUME = 5
MIN_LIQUID_OI = 50
IV_MIN = 0.05
IV_MAX = 3.0


def compute_atm_iv_for_expiration(ticker_str, target_exp):
    """Compute ATM IV for a specific expiration date string."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        current_price = info.get('currentPrice') or info.get('regularMarketPrice')
        if current_price is None or current_price <= 0:
            return None

        chain = tq.option_chain(target_exp)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)

        # Fix dtypes: volume/OI are numpy int64
        df['volume'] = df['volume'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        df['openInterest'] = df['openInterest'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

        df = df[
            ((df['volume'] > MIN_LIQUID_VOLUME) | (df['openInterest'] > MIN_LIQUID_OI)) &
            (df['impliedVolatility'].notna()) &
            (df['impliedVolatility'] > IV_MIN) &
            (df['impliedVolatility'] < IV_MAX) &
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

        return {
            'ticker': ticker_str,
            'current_price': round(current_price, 2),
            'atm_iv': round(atm_iv, 4),
            'n_contracts': len(df),
            'expiration': target_exp,
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str} {target_exp}: {e}")
        return None


def get_valid_expirations(ticker_str):
    """Get valid expiration dates for a ticker within 2-180 days."""
    try:
        tq = yf.Ticker(ticker_str)
        expirations = list(tq.options)
        now = datetime.now()
        valid_exps = []
        for e in expirations:
            try:
                d = datetime.strptime(e, "%Y-%m-%d")
                dte = (d.date() - now.date()).days
                if dte > 0 and dte <= 180 and dte > 2:
                    valid_exps.append((d, dte, e))
            except ValueError:
                continue
        valid_exps.sort(key=lambda x: x[1])
        return valid_exps
    except Exception:
        return []


def find_near_far_expirations(valid_exps):
    """Find near-term (~7 DTE) and far-term (~45-60 DTE) expirations."""
    near = None
    far = None
    for d, dte, e in valid_exps:
        if abs(dte - NEAR_DTE) <= 3 and near is None:
            near = (d, dte, e)
        if FAR_DTE_MIN <= dte <= FAR_DTE_MAX and far is None:
            far = (d, dte, e)
    return near, far


if __name__ == "__main__":
    print(f"\n🔍 IV Term Structure Slope — alpha_56_iv_term_slope — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    results = []
    for t in FOCUS_TICKERS:
        valid_exps = get_valid_expirations(t)
        if not valid_exps:
            print(f"  {t}: No valid expirations")
            continue

        near, far = find_near_far_expirations(valid_exps)
        if near is None or far is None:
            print(f"  {t}: Could not find both near ({near and near[2]}) and far ({far and far[2]}) expirations")
            continue

        near_str = near[2]
        far_str = far[2]

        near_data = compute_atm_iv_for_expiration(t, near_str)
        far_data = compute_atm_iv_for_expiration(t, far_str)

        if near_data is None or far_data is None:
            print(f"  {t}: Failed to compute ATM IV for one or both expirations")
            continue

        near_iv = near_data['atm_iv']
        far_iv = far_data['atm_iv']

        slope = near_iv - far_iv
        slope_pct = slope / far_iv if far_iv > 0 else 0

        dte_near = near[1]
        dte_far = far[1]

        result = {
            'ticker': t,
            'current_price': near_data['current_price'],
            'near_iv': near_iv,
            'far_iv': far_iv,
            'slope': round(slope, 4),
            'slope_pct': round(slope_pct, 4),
            'dte_near': dte_near,
            'dte_far': dte_far,
            'n_contracts_near': near_data['n_contracts'],
            'n_contracts_far': far_data['n_contracts'],
        }
        results.append(result)

        print(f"  {t}: Near({dte_near}d)={near_iv:.4f} Far({dte_far}d)={far_iv:.4f} Slope={slope:+.4f} ({slope_pct:+.2%})")

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)
    print(f"\n{'Ticker':<8} {'Price':>8} {'Near IV':>8} {'Far IV':>8} {'Slope':>8} {'Slope%':>8} {'Near DTE':>9} {'Far DTE':>8}")
    print("-" * 80)
    for _, r in df.iterrows():
        print(f"{r['ticker']:<8} {r['current_price']:>8.2f} {r['near_iv']:>8.4f} {r['far_iv']:>8.4f} {r['slope']:>+8.4f} {r['slope_pct']:>+8.2%} {r['dte_near']:>9d} {r['dte_far']:>8d}")

    print("\n💡 Interpretation:")
    print("   slope > 0 (steep/contango) → near-term IV > long-term → mean-reversion SHORT vol (expect equity overperformance)")
    print("   slope < 0 (inverted/backwardation) → long-term IV > near-term → mean-reversion LONG vol (expect equity underperformance)")
    print("   |slope_pct| > 0.02 (>2%) → strong signal")

    # Save
    os.makedirs("data", exist_ok=True)
    path = "data/iv_term_slope56_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total cost: ~$0.15-0.40 per run\n")
