#!/usr/bin/env python3
"""Compute IV Smile-Slope Skew Dynamics alpha signal for focus tickers.

Signal: Slope of IV vs log-moneyness across liquid OTM strikes at ~30 DTE.
- Steeper negative slope = richer downside skew (put wing > call wing)
- Uses ALL liquid OTM strikes (not a single delta point) for robustness.
- Cross-sectional rank over 6 focus tickers + 5-day slope change from persisted history.

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ
Output: data/iv_skew_slope_latest.csv
History: data/iv_skew_slope_history.json (for 5-day Δslope)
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
from datetime import datetime, date, timedelta

from common.universe import FOCUS_TICKERS


HISTORY_PATH = "data/iv_skew_slope_history.json"
MAX_HISTORY_DAYS = 60


def load_history():
    """Load persisted slope history from JSON."""
    if not os.path.exists(HISTORY_PATH):
        return {}
    try:
        with open(HISTORY_PATH, 'r') as f:
            return json.load(f)
    except Exception:
        return {}


def save_history(history):
    """Save slope history to JSON."""
    os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
    with open(HISTORY_PATH, 'w') as f:
        json.dump(history, f)


def compute_smile_slope(ticker_str):
    """Compute IV smile slope via linear regression on log-moneyness.
    
    Returns:
        dict with: slope (per unit log-moneyness), intercept, n_points, r_squared,
                   put_wing_iv (avg IV for moneyness < 0.95), 
                   call_wing_iv (avg IV for moneyness > 1.05),
                   atm_iv (median IV at moneyness 0.98-1.02),
                   current_price, expiry, dte
    """
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get('currentPrice') or info.get('regularMarketPrice')
        if price is None or price <= 0:
            return None

        # Get valid expirations (target ~30 DTE, accept 14-60 DTE)
        expirations = list(tq.options)
        now = datetime.now()
        valid_exps = []
        for exp in expirations:
            try:
                exp_date = datetime.strptime(exp, "%Y-%m-%d")
                dte = (exp_date.date() - now.date()).days
                if exp_date > now and 14 <= dte <= 60:
                    valid_exps.append((exp_date, dte))
            except ValueError:
                continue

        if not valid_exps:
            return None

        # Pick expiry closest to 30 DTE
        valid_exps.sort(key=lambda x: abs(x[1] - 30))
        target_exp, dte = valid_exps[0]
        target_str = target_exp.strftime("%Y-%m-%d")

        # Get option chain
        chain = tq.option_chain(target_str)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)

        # Fix dtypes
        df['volume'] = df['volume'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        df['openInterest'] = df['openInterest'].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

        # Liquidity + valid IV filter
        df = df[
            ((df['volume'] > 10) | (df['openInterest'] > 100)) &
            (df['impliedVolatility'].notna()) &
            (df['impliedVolatility'] > 0.05) &  # IV > 5% to avoid placeholders
            (df['impliedVolatility'] < 3.0) &
            (df['lastPrice'] > 0)
        ].copy()

        if len(df) < 6:
            return None

        # Compute moneyness and log-moneyness
        df['moneyness'] = df['strike'] / price
        df['log_moneyness'] = np.log(df['moneyness'])

        # Separate OTM puts (moneyness < 0.95) and OTM calls (moneyness > 1.05)
        otm_puts = df[df['moneyness'] < 0.95].copy()
        otm_calls = df[df['moneyness'] > 1.05].copy()

        # Require minimum points on each wing
        if len(otm_puts) < 2 or len(otm_calls) < 2:
            return None

        # Combine all OTM points for regression
        otm_all = pd.concat([otm_puts, otm_calls])
        if len(otm_all) < 4:
            return None

        x = otm_all['log_moneyness'].values
        y = otm_all['impliedVolatility'].values

        # OLS: slope = cov(x,y) / var(x)
        x_mean = x.mean()
        y_mean = y.mean()
        cov = np.sum((x - x_mean) * (y - y_mean))
        var = np.sum((x - x_mean) ** 2)

        if var == 0:
            return None

        slope = cov / var
        intercept = y_mean - slope * x_mean

        # R-squared
        y_pred = slope * x + intercept
        ss_res = np.sum((y - y_pred) ** 2)
        ss_tot = np.sum((y - y_mean) ** 2)
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0

        # Wing IV averages
        put_wing_iv = otm_puts['impliedVolatility'].mean() if len(otm_puts) > 0 else np.nan
        call_wing_iv = otm_calls['impliedVolatility'].mean() if len(otm_calls) > 0 else np.nan

        # ATM IV for reference (median within ±2%)
        atm_mask = (df['moneyness'] >= 0.98) & (df['moneyness'] <= 1.02)
        atm_iv = df[atm_mask]['impliedVolatility'].median() if atm_mask.any() else np.nan

        return {
            'slope': round(slope, 6),
            'intercept': round(intercept, 4),
            'n_points': int(len(otm_all)),
            'r_squared': round(r2, 4),
            'put_wing_iv': round(put_wing_iv, 4) if not np.isnan(put_wing_iv) else None,
            'call_wing_iv': round(call_wing_iv, 4) if not np.isnan(call_wing_iv) else None,
            'atm_iv': round(atm_iv, 4) if not np.isnan(atm_iv) else None,
            'current_price': round(price, 2),
            'expiry': target_str,
            'dte': int(dte),
        }

    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {e}")
        return None


def main():
    print(f"🔍 IV Smile-Slope Skew Dynamics — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    history = load_history()
    today_str = date.today().isoformat()
    results = []

    for ticker in FOCUS_TICKERS:
        print(f"Processing {ticker}...", end=" ")
        res = compute_smile_slope(ticker)
        if res is None:
            print("❌ Failed")
            continue

        # Compute 5-day slope change from history
        hist_ticker = history.get(ticker, [])
        slope_change_5d = None
        if len(hist_ticker) >= 5:
            # Find the entry from 5 trading days ago (approx 5 entries back)
            # History stores daily entries; use 5th from end
            prev_slope = hist_ticker[-5]['slope']
            if prev_slope is not None:
                slope_change_5d = round(res['slope'] - prev_slope, 6)

        # Add today's slope to history (avoid duplicate same-day entries)
        existing = [h for h in hist_ticker if h['date'] == today_str]
        if len(existing) == 0:
            hist_ticker.append({'date': today_str, 'slope': res['slope']})
        history[ticker] = hist_ticker[-MAX_HISTORY_DAYS:]

        res['slope_change_5d'] = slope_change_5d
        res['ticker'] = ticker
        results.append(res)

        change_str = f", Δ5d={slope_change_5d:+.4f}" if slope_change_5d is not None else ""
        print(f"slope={res['slope']:+.4f}, R²={res['r_squared']:.2f}, n={res['n_points']}, dte={res['dte']}{change_str}")

    if not results:
        print("❌ No valid results")
        return

    # Save updated history
    save_history(history)

    # Create DataFrame and sort by slope (most negative = steepest downside skew first)
    df = pd.DataFrame(results)
    df = df.sort_values('slope', ascending=True)

    # Save to data/
    os.makedirs("data", exist_ok=True)
    path = "data/iv_skew_slope_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total tickers processed: {len(df)}")
    print(f"   Slope range: {df['slope'].min():+.6f} to {df['slope'].max():+.6f}")

    # Summary
    print("\n📊 Summary (most negative = steepest put skew):")
    for _, r in df.iterrows():
        chg = f" Δ5d={r['slope_change_5d']:+.4f}" if pd.notna(r['slope_change_5d']) else ""
        print(f"   {r['ticker']}: slope={r['slope']:+.6f}, R²={r['r_squared']:.2f}, n={r['n_points']}, dte={r['dte']}, put_wing={r['put_wing_iv']:.4f}, call_wing={r['call_wing_iv']:.4f}{chg}")


if __name__ == "__main__":
    main()