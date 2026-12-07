#!/usr/bin/env python3
"""Compute Variance Risk Premium (VRP) alpha signal for focus tickers.

Signal: VRP = ATM_IV^2 − RV^2 — the classic variance risk premium / equity
volatility premium. Positive VRP means options are "rich" (market overprices
future realized vol); negative means "cheap".

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ (common/FOCUS_TICKERS)
Output: data/vrp64_latest.csv
History: data/vrp64_history.json (accumulates daily VRP for ΔVRP tracking)

Computation per ticker:
1. ATM IV: median implied volatility within ±5% moneyness from the nearest
   liquid expiration (14-60 DTE, closest to 30 DTE). Liquidity filter:
   volume > 10 OR openInterest > 100; IV > 5% (avoid placeholder bids).
2. Realized Vol (RV): 252-day close-to-close annualized realized volatility
   from yfinance daily history, √252 scaling, min 60 trading days.
3. VRP: ATM_IV^2 − RV^2 (variance units); VRP_ratio = VRP / RV^2.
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

HISTORY_PATH = "data/vrp64_history.json"
MAX_HISTORY_DAYS = 120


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

    VRP = ATM_IV^2 − RV^2

    Returns dict with vrp, atm_iv, rv, vrp_ratio, current_price, expiry, dte, n_contracts.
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

        # Fix dtypes: yfinance returns volume/OI as numpy int64 (or float with
        # NaN/inf placeholders). fillna(0) first, then .astype(int) so integer
        # comparisons like volume > 10 / openInterest > 100 work reliably.
        df['volume'] = df['volume'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        df['openInterest'] = df['openInterest'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

        # Filter: liquid + valid IV > 5% (avoid placeholder bids)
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
            # Fallback: single closest strike with IV > 5%
            valid_strikes = df[df['impliedVolatility'] > 0.05]
            if len(valid_strikes) == 0:
                return None
            atm_idx = (valid_strikes['strike'] - current_price).abs().idxmin()
            atm_iv = valid_strikes.loc[atm_idx, 'impliedVolatility']

        # Realized vol from historical closes (yfinance daily history)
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
    print(f"🔍 VRP Cross-Sectional — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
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

        # Persist today's VRP to history (avoid duplicate same-day entries)
        hist_ticker = history.get(ticker, [])
        existing = [h for h in hist_ticker if h.get('date') == today_str]
        if len(existing) == 0:
            hist_ticker.append({
                'date': today_str,
                'vrp': res['vrp'],
                'atm_iv': res['atm_iv'],
                'rv': res['rv'],
            })
        history[ticker] = hist_ticker[-MAX_HISTORY_DAYS:]

        results.append(res)
        print(f"vrp={res['vrp']:+.6f}, IV={res['atm_iv']:.4f}, RV={res['rv']:.4f}")

    if not results:
        print("❌ No valid results")
        return

    # Save updated history
    save_history(history)

    # Sort by VRP descending (richest vol premium first)
    df = pd.DataFrame(results)
    df = df.sort_values('vrp', ascending=False)

    # Save to root data/
    os.makedirs("data", exist_ok=True)
    path = "data/vrp64_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total tickers processed: {len(df)}")

    if df['vrp'].notna().any():
        print(f"   VRP range: {df['vrp'].min():+.6f} to {df['vrp'].max():+.6f}")

    print("\n📊 Summary (highest VRP = richest vol premium):")
    for _, r in df.iterrows():
        print(f"   {r['ticker']}: VRP={r['vrp']:+.4f}, IV={r['atm_iv']:.4f}, RV={r['rv']:.4f}")

    print("\n   VRP > 0 → IV overstates RV (options rich) → short-vol / mean-reversion")
    print("   VRP < 0 → IV understates RV (options cheap) → long-vol / tail hedge")


if __name__ == "__main__":
    main()
