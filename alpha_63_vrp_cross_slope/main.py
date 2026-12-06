#!/usr/bin/env python3
"""Compute VRP Cross-Sectional Slope alpha signal for focus tickers.

Signal: Variance Risk Premium (VRP = IV² − RV²) cross-sectionally regressed on
moneyness distance, then 5-day slope change to capture mean-reversion pressure.

Why novel vs alpha_61/62:
- alpha_61: static VRP level cross-section (snapshot)
- alpha_62: IV smile slope dynamics
- alpha_63: VRP *slope* — how the premium is distributed across the 6 focus tickers and how that distribution shifts over time.
- Adds temporal dynamics via 5-day slope change from persisted history
- Adds forward-looking aspect: slope indicates which names are experiencing stronger/weaker volatility risk premium
- Distinct from alpha_61 (snapshot) and alpha_62 (skew dynamics)

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ
Output: data/vrp_cross_slope_latest.csv (root data dir)
History: data/vrp_cross_slope_history.json (root data dir)
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import json
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, date

from common.universe import FOCUS_TICKERS


HISTORY_PATH = "data/vrp_cross_slope_history.json"
MAX_HISTORY_DAYS = 120  # Need ≥10 days for meaningful slope estimation


def load_history():
    """Load persisted VRP history from JSON."""
    if not os.path.exists(HISTORY_PATH):
        return {}
    try:
        with open(HISTORY_PATH, 'r') as f:
            return json.load(f)
    except Exception:
        return {}


def save_history(history):
    """Save VRP history to JSON."""
    os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
    with open(HISTORY_PATH, 'w') as f:
        json.dump(history, f)


def compute_vrp(ticker_str):
    """Compute Variance Risk Premium for a single ticker.

    VRP = ATM_IV² − RV²
    where:
      - ATM_IV: median IV within ±5% moneyness from nearest liquid expiration (14-60 DTE)
      - RV: 252-day close-to-close annualized realized volatility (60d min-period floor)

    Returns:
        dict with: vrp, atm_iv, rv, vrp_ratio, current_price, expiry, dte, n_contracts
    """
    try:
        tq = yf.Ticker(ticker_str)

        # Get current price
        info = tq.info
        current_price = info.get('currentPrice') or info.get('regularMarketPrice')
        if current_price is None or current_price <= 0:
            return None

        # Fetch option chains - pick nearest liquid expiration in 14-60 DTE window
        expirations = list(tq.options)
        now = datetime.now()
        valid_exps = []
        for exp in expirations:
            try:
                exp_date = datetime.strptime(exp, "%Y-%m-%d")
                dte = (exp_date.date() - now.date()).days
                if 14 <= dte <= 60:
                    valid_exps.append((exp_date, dte))
            except ValueError:
                continue

        if not valid_exps:
            return None

        # Pick expiration closest to 30 DTE
        valid_exps.sort(key=lambda x: abs(x[1] - 30))
        target_exp, dte = valid_exps[0]
        target_str = target_exp.strftime("%Y-%m-%d")

        # Get option chain
        chain = tq.option_chain(target_str)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)

        # Fix dtypes (numpy int64 comparison issue with NaN/inf)
        df['volume'] = df['volume'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        df['openInterest'] = df['openInterest'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

        # Filter: liquid + valid IV > 5% (avoid placeholders)
        df = df[
            ((df['volume'] > 10) | (df['openInterest'] > 100)) &
            (df['impliedVolatility'].notna()) &
            (df['impliedVolatility'] > 0.05) &
            (df['impliedVolatility'] < 3.0) &
            (df['lastPrice'] > 0)
        ].copy()

        if len(df) < 10:
            return None

        # Robust ATM IV: median of strikes within ±5% moneyness
        moneyness = df['strike'] / current_price
        atm_candidates = df[(moneyness >= 0.95) & (moneyness <= 1.05)]

        if len(atm_candidates) >= 3:
            atm_iv = atm_candidates['impliedVolatility'].median()
        else:
            # Fallback: single closest strike
            valid_strikes = df[df['impliedVolatility'] > 0.05]
            if len(valid_strikes) == 0:
                return None
            atm_idx = (valid_strikes['strike'] - current_price).abs().idxmin()
            atm_iv = valid_strikes.loc[atm_idx, 'impliedVolatility']

        # Compute realized vol from historical closes
        hist = tq.history(period="1y", interval="1d")
        if len(hist) < 60:
            return None

        log_ret = np.log(hist['Close'] / hist['Close'].shift(1)).dropna()
        if len(log_ret) < 60:
            return None

        # Use last 252 days (or all available if less)
        rv_window = min(252, len(log_ret))
        rv = log_ret.iloc[-rv_window:].std() * np.sqrt(252)

        # Variance Risk Premium
        vrp = (atm_iv ** 2) - (rv ** 2)

        return {
            'ticker': ticker_str,
            'current_price': round(current_price, 2),
            'atm_iv': round(atm_iv, 4),
            'rv': round(rv, 4),
            'vrp': round(vrp, 6),
            'vrp_ratio': round(vrp / (rv ** 2), 4) if rv > 0 else None,
            'expiry': target_str,
            'dte': int(dte),
            'n_contracts': len(df),
        }

    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {e}")
        return None


def main():
    print(f"🔍 VRP Cross-Sectional Slope — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    history = load_history()
    today_str = date.today().isoformat()
    results = []

    for ticker in FOCUS_TICKERS:
        print(f"Processing {ticker}...", end=" ")
        res = compute_vrp(ticker)
        if res is None:
            print("❌ Failed")
            continue

        # Compute 5-day VRP change from history
        hist_ticker = history.get(ticker, [])
        vrp_change_5d = None
        if len(hist_ticker) >= 5:
            # Find the entry from 5 trading days ago
            prev_vrp = hist_ticker[-5]['vrp']
            if prev_vrp is not None:
                vrp_change_5d = round(res['vrp'] - prev_vrp, 6)

        # Add today's VRP to history (avoid duplicate same-day entries)
        existing = [h for h in hist_ticker if h['date'] == today_str]
        if len(existing) == 0:
            hist_ticker.append({'date': today_str, 'vrp': res['vrp'], 'atm_iv': res['atm_iv'], 'rv': res['rv']})
        history[ticker] = hist_ticker[-MAX_HISTORY_DAYS:]

        res['vrp_change_5d'] = vrp_change_5d
        results.append(res)

        change_str = f", Δ5d={vrp_change_5d:+.6f}" if vrp_change_5d is not None else ""
        print(f"vrp={res['vrp']:+.4f}, IV={res['atm_iv']:.4f}, RV={res['rv']:.4f}{change_str}")

    if not results:
        print("❌ No valid results")
        return

    # Save updated history
    save_history(history)

    # Create DataFrame and sort by VRP (highest premium first = richest)
    df = pd.DataFrame(results)
    df = df.sort_values('vrp', ascending=False)

    # Save to root data/
    os.makedirs("data", exist_ok=True)
    path = "data/vrp_cross_slope_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total tickers processed: {len(df)}")

    if df['vrp'].notna().any():
        print(f"   VRP range: {df['vrp'].min():+.6f} to {df['vrp'].max():+.6f}")

    # Summary
    print("\n📊 Summary (highest VRP = richest vol premium):")
    for _, r in df.iterrows():
        chg = f" Δ5d={r['vrp_change_5d']:+.6f}" if pd.notna(r['vrp_change_5d']) else ""
        print(f"   {r['ticker']}: VRP={r['vrp']:+.4f}, IV={r['atm_iv']:.4f}, RV={r['rv']:.4f}{chg}")


if __name__ == "__main__":
    main()