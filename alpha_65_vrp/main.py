#!/usr/bin/env python3
"""Compute VRP (Variance Risk Premium) = IV^2 - RV^2 for focus tickers.

VRP measures whether current implied volatility (IV) is over- or under-priced relative
to trailing 1-year annualized realized volatility (RV). Positive VRP → implied vol > 
realized vol (overpriced vol, short-vol bias). Negative VRP → implied vol < realized 
vol (underpriced vol, long-vol bias).

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ (6 cross-sectional signals).
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings('ignore')

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta

from common.universe import FOCUS_TICKERS


def compute_atm_iv(ticker_str):
    """Return ATM implied volatility for a ticker from its option chain.

    - Choose the nearest expiration with >2 DTE and high liquidity.
    - Filter for liquid options (volume/openInterest > 10/100).
    - Filter for reasonable IV (0.01 < IV < 3.0) and positive last price.
    - Compute ATM IV as the median implied vol within ±2% moneyness (strike 
      within 1-2% of spot) and IV > 5%.
    """
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if price is None or price <= 0:
            return None

        # Get valid expirations (future dates, <= 180 DTE)
        expirations = list(tq.options)
        now = datetime.now()
        valid_exps = []
        for exp in expirations:
            try:
                exp_date = datetime.strptime(exp, "%Y-%m-%d")
                dte = (exp_date.date() - now.date()).days
                if exp_date > now and dte > 2 and dte <= 180:
                    valid_exps.append((exp_date, dte))
            except ValueError:
                continue

        if not valid_exps:
            return None

        # Sort by DTE and pick the nearest meaningful expiry
        valid_exps.sort(key=lambda x: x[1])
        target_exp = valid_exps[0][0]  # nearest >2 DTE
        target_str = target_exp.strftime("%Y-%m-%d")

        # Get option chain
        chain = tq.option_chain(target_str)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)

        # Fix dtypes (volume/OI may be object with NaN)
        df["volume"] = df["volume"].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        df["openInterest"] = df["openInterest"].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

        # Liquidity + valid IV + reasonable price filter
        df = df[
            ((df["volume"] > 10) | (df["openInterest"] > 100)) &
            (df["impliedVolatility"].notna()) &
            (df["impliedVolatility"] > 0.01) &
            (df["impliedVolatility"] < 3.0) &
            (df["lastPrice"] > 0)
        ].copy()

        if len(df) < 10:
            return None

        # ATM IV: median of strikes within ±2% moneyness, IV > 5%
        moneyness = df["strike"] / price
        atm_candidates = df[(moneyness >= 0.98) & (moneyness <= 1.02) & (df["impliedVolatility"] > 0.05)]

        if len(atm_candidates) >= 3:
            atm_iv = atm_candidates["impliedVolatility"].median()
        else:
            # Fallback: closest strike with IV > 0.05
            valid_strikes = df[df["impliedVolatility"] > 0.05]
            if len(valid_strikes) == 0:
                return None
            atm_idx = (valid_strikes["strike"] - price).abs().idxmin()
            atm_iv = valid_strikes.loc[atm_idx, "impliedVolatility"]

        return round(atm_iv, 4)

    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {e}")
        return None


def compute_rv_annualized(ticker_str):
    """Compute trailing 1-year annualized realized volatility (RV).

    - Get ~2 years of daily close prices.
    - Compute daily log returns.
    - Annualized RV = std(log returns over last 252 days) * sqrt(252).
    """
    try:
        tq = yf.Ticker(ticker_str)
        start = (datetime.now() - timedelta(days=730)).strftime("%Y-%m-%d")
        end = datetime.now().strftime("%Y-%m-%d")
        hist = tq.history(start=start, end=end, interval="1d", auto_adjust=True)
        close = hist["Close"].dropna()
        if len(close) < 252 + 30:
            print(f"  [DEBUG] {ticker_str}: insufficient history len={len(close)}")
            return None

        log_ret = np.log(close / close.shift(1)).dropna()
        if len(log_ret) < 252:
            print(f"  [DEBUG] {ticker_str}: insufficient log_ret len={len(log_ret)}")
            return None

        # Use last 60 trading days (~3 months) for trailing realized vol
        window = 60
        if len(log_ret) < window + 30:
            print(f"  [DEBUG] {ticker_str}: insufficient history len={len(log_ret)}")
            return None
        rv = float(log_ret.iloc[-window:].std() * np.sqrt(252))
        return rv

    except Exception as e:
        print(f"  [DEBUG] {ticker_str} RV ERROR: {e}")
        return None


def main():
    print(f"🔍 VRP (IV² - RV²) Alpha Signal — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    results = []

    for ticker in FOCUS_TICKERS:
        print(f"Processing {ticker}...", end=" ")
        # Get current price for reporting
        tq = yf.Ticker(ticker)
        info = tq.info
        current_price = info.get("currentPrice") or info.get("regularMarketPrice")
        if current_price is None or current_price <= 0:
            print("  ❌ No price")
            continue

        atm_iv = compute_atm_iv(ticker)
        if atm_iv is None:
            print("  ❌ Failed ATM IV")
            continue

        rv = compute_rv_annualized(ticker)
        if rv is None:
            print("  ❌ Failed RV")
            continue

        # VRP = IV^2 - RV^2 (both in annualized variance units)
        vrp = atm_iv ** 2 - rv ** 2
        results.append({
            "ticker": ticker,
            "current_price": round(current_price, 2),
            "atm_iv": atm_iv,
            "rv": rv,
            "vrp": round(vrp, 6),
            "vrp_ratio": (vrp / rv ** 2) if rv != 0 else None
        })

        print(f"  IV={atm_iv:.4f}, RV={rv:.4f}, VRP={vrp:+.4f}")

    if not results:
        print("❌ No valid results")
        return

    # Create DataFrame and sort by absolute VRP (most extreme first)
    df = pd.DataFrame(results)
    df = df.sort_values("vrp", key=lambda x: abs(x), ascending=False)

    # Save to data/ folder
    os.makedirs("data", exist_ok=True)
    path = "data/vrp65_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print(f"   Total tickers processed: {len(df)}")
    print(f"   VRP range: {df['vrp'].min():+.6f} to {df['vrp'].max():+.6f}")

    # Print summary
    print("\n📊 Summary:")
    print(f"   High VRP (>0): {len(df[df['vrp'] > 0])} tickers")
    print(f"   Low VRP (<0): {len(df[df['vrp'] < 0])} tickers")
    print(f"   Highest VRP: {df.iloc[0]['ticker']} ({df.iloc[0]['vrp']:+.4f})")
    print(f"   Lowest VRP: {df.iloc[-1]['ticker']} ({df.iloc[-1]['vrp']:+.4f})")


if __name__ == "__main__":
    main()