#!/usr/bin/env python3
"""Compute VRP (Variance Risk Premium) with HAR-RV realized vol forecast.

VRP = IV² − HAR_RV², where HAR_RV is the Heterogeneous Autoregressive
realized-volatility forecast (Corsi 2009) using daily, weekly, monthly
realized components instead of a simple trailing RV.

The HAR model on daily close-to-close returns:
E[RV_{t+1}] = β₀ + β_d · RV_d + β_w · RV_w + β_m · RV_m

where RV_d = squared return of last day (daily component),
      RV_w = mean squared return over last 5 trading days (weekly),
      RV_m = mean squared return over last 22 trading days (monthly).

Coefficients β≈(0.3, 0.3, 0.3) follow Corsi (2009)'s empirical long-memory
structure without requiring an in-sample fit per ticker.

The forecast variance is annualized (×252) and sqrt'ed to produce an annualized
realized-volatility forecast; VRP = ATM_IV² − HAR_RV_forecast².
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings

warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta

from common.universe import FOCUS_TICKERS

# Parameters
ATM_IV_DTE = 30               # Nearest liquid expiration DTE target (±5 days)
HISTORY_DAYS = 90             # Calendar days of price history to fetch
RV_ANNUALIZATION = 252        # Trading days per year
IV_MONEYNESS_LOW = 0.95       # ATM strike band lower bound
IV_MONEYNESS_HIGH = 1.05      # ATM strike band upper bound
MIN_VOL = 0.03                # Minimum annualized IV threshold (3%)
MAX_VOL = 3.0                 # Maximum annualized IV threshold (300%)
WEEK_DAYS = 5                 # Weekly realized-vol window (trading days)
MONTH_DAYS = 22               # Monthly realized-vol window (trading days)
MIN_TRADING_DAYS = MONTH_DAYS + 5  # Minimum trading days needed for HAR components

# HAR coefficients (Corsi 2009 typical; not fit per-ticker)
HAR_BETA_0 = 0.0
HAR_BETA_D = 0.3
HAR_BETA_W = 0.3
HAR_BETA_M = 0.3


def compute_atm_iv(ticker_str, dte_target=None):
    """Compute ATM implied volatility for a ticker from option chain."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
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

        # Fix dtypes: volume/OI are numpy int64 with NaN; .astype(int) fails otherwise
        df["volume"] = df["volume"].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        df["openInterest"] = (
            df["openInterest"].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
        )

        # Liquidity + valid IV + reasonable price filter
        df = df[
            ((df["volume"] > 10) | (df["openInterest"] > 100))
            & (df["impliedVolatility"].notna())
            & (df["impliedVolatility"] > MIN_VOL)
            & (df["impliedVolatility"] < MAX_VOL)
            & (df["lastPrice"] > 0)
        ].copy()

        if len(df) < 10:
            return None

        # ATM IV: median of strikes within ±5% moneyness
        moneyness = df["strike"] / price
        atm_candidates = df[
            (moneyness >= IV_MONEYNESS_LOW)
            & (moneyness <= IV_MONEYNESS_HIGH)
            & (df["impliedVolatility"] > 0)
        ]

        if len(atm_candidates) >= 3:
            atm_iv = atm_candidates["impliedVolatility"].median()
        else:
            valid_strikes = df[df["impliedVolatility"] > 0.01]
            if len(valid_strikes) == 0:
                return None
            atm_idx = (valid_strikes["strike"] - price).abs().idxmin()
            atm_iv = valid_strikes.loc[atm_idx, "impliedVolatility"]

        return {
            "ticker": ticker_str,
            "current_price": round(price, 2),
            "atm_iv": round(atm_iv, 4),
            "expiration": target_exp,
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {e}")
        return None


def compute_har_rv(ticker_str):
    """Compute HAR-RV realized volatility forecast from a single yfinance fetch.

    Returns dict with rv_d, rv_w, rv_m (annualized vol components) and
    har_rv_forecast (annualized forecasted realized vol).
    """
    try:
        tq = yf.Ticker(ticker_str)
        start = (datetime.now() - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%d")
        end = datetime.now().strftime("%Y-%m-%d")
        close = tq.history(start=start, end=end, auto_adjust=True)["Close"].dropna()
        if len(close) < MIN_TRADING_DAYS + 2:
            print(
                f"  [DEBUG] {ticker_str}: insufficient history "
                f"len={len(close)} need ≥{MIN_TRADING_DAYS + 2}"
            )
            return None

        # Daily log returns (close-to-close), most recent last
        log_ret = np.log(close / close.shift(1)).dropna()
        if len(log_ret) < MIN_TRADING_DAYS:
            print(
                f"  [DEBUG] {ticker_str}: insufficient log_ret "
                f"len={len(log_ret)} need ≥{MIN_TRADING_DAYS}"
            )
            return None

        # Squared daily returns (daily variance measure)
        sq_ret = log_ret ** 2

        # Components (annualized variance units):
        rv_d_var = sq_ret.iloc[-1]          # yesterday's squared return
        rv_w_var = sq_ret.iloc[-WEEK_DAYS:].mean()   # weekly average squared return
        rv_m_var = sq_ret.iloc[-MONTH_DAYS:].mean()  # monthly average squared return

        if pd.isna(rv_d_var) or pd.isna(rv_w_var) or pd.isna(rv_m_var):
            print(f"  [DEBUG] {ticker_str}: NaN in HAR variance components")
            return None

        # HAR forecast variance (annualized), then sqrt → annualized vol
        har_var_forecast = (
            HAR_BETA_0 + HAR_BETA_D * rv_d_var
            + HAR_BETA_W * rv_w_var + HAR_BETA_M * rv_m_var
        ) * RV_ANNUALIZATION
        har_rv_forecast = max(np.sqrt(har_var_forecast), 0.01)

        return {
            "rv_d": float(np.sqrt(rv_d_var * RV_ANNUALIZATION)),
            "rv_w": float(np.sqrt(rv_w_var * RV_ANNUALIZATION)),
            "rv_m": float(np.sqrt(rv_m_var * RV_ANNUALIZATION)),
            "har_rv_forecast": float(har_rv_forecast),
        }
    except Exception as e:
        print(f"  [DEBUG] {ticker_str} HAR-RV ERROR: {type(e).__name__}: {e}")
        return None


if __name__ == "__main__":
    print(
        f"🔍 VRP (HAR-RV) Alpha Signal — alpha_60_vrp_har — "
        f"{datetime.now().strftime('%Y-%m-%d %H:%M')}"
    )
    print("=" * 70)
    results = []

    for t in FOCUS_TICKERS:
        iv_res = compute_atm_iv(t)
        if iv_res is None:
            print(f"  {t}: Failed ATM IV computation")
            continue

        har = compute_har_rv(t)
        if har is None:
            print(f"  {t}: Failed HAR-RV computation, skipping")
            continue

        # VRP = IV² − HAR_RV_forecast² (both in annualized variance units)
        # Positive VRP → IV > HAR forecast → overpriced volatility (short vol premium)
        # Negative VRP → IV < HAR forecast → underpriced volatility
        vrp = (iv_res["atm_iv"] ** 2) - (har["har_rv_forecast"] ** 2)
        vrp_ratio = vrp / (har["har_rv_forecast"] ** 2) if har["har_rv_forecast"] != 0 else None

        results.append(
            {
                "ticker": t,
                "current_price": iv_res["current_price"],
                "atm_iv": iv_res["atm_iv"],
                "har_rv_d": round(har["rv_d"], 4),
                "har_rv_w": round(har["rv_w"], 4),
                "har_rv_m": round(har["rv_m"], 4),
                "har_rv_forecast": round(har["har_rv_forecast"], 4),
                "vrp": round(vrp, 4),
                "vrp_ratio": round(vrp_ratio, 4) if vrp_ratio is not None else None,
                "expiration": iv_res["expiration"],
            }
        )
        print(
            f"  {t}: IV={iv_res['atm_iv']:.4f}, "
            f"HAR_RV(d/w/m)={har['rv_d']:.4f}/{har['rv_w']:.4f}/{har['rv_m']:.4f}, "
            f"HAR_fc={har['har_rv_forecast']:.4f}, VRP={vrp:+.4f}"
        )

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)
    # Sort by absolute VRP (most extreme first)
    df = df.reindex(df["vrp"].abs().sort_index(ascending=False).index)

    print(
        f"\n{'Ticker':<8} {'Price':>8} {'ATM IV':>8} {'HAR fc':>8} {'VRP':>8} {'VRP%':>8}"
    )
    print("-" * 60)
    for _, r in df.iterrows():
        vrp_ratio_str = f"{r['vrp_ratio']:+.2%}" if pd.notna(r["vrp_ratio"]) else ""
        print(
            f"{r['ticker']:<8} {r['current_price']:>8.2f} {r['atm_iv']:>8.4f} "
            f"{r['har_rv_forecast']:>8.4f} {r['vrp']:>+8.4f} {vrp_ratio_str:>8}"
        )

    print("\n💡 Interpretation:")
    print("   VRP > 0 → Implied vol > HAR-RV forecast → overpriced vol (short vol premium)")
    print("   VRP < 0 → Implied vol < HAR-RV forecast → underpriced vol (cheap vol)")
    print("   HAR-RV uses daily/weekly/monthly realized components (Corsi 2009)")
    print("   Distinct from simple trailing-RV VRPs (04/21/23/33/38/41/52/53/59)")

    os.makedirs("data", exist_ok=True)
    path = "data/vrp60_har_latest.csv"
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path}")
    print("   Total cost: ~$0.10-0.25 per run")
