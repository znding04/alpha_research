#!/usr/bin/env python3
"""Compute VRP CM 30d alpha signal for focus tickers.

VRP = ATM IV² (constant-maturity interpolated to exactly 30d via total variance)
      − trailing 30-trading-day realized volatility²

Distinct from existing VRP alphas:
- alpha_65: nearest-expiry ATM IV − 60d RV
- alpha_69: CM IV(30d) − 60d RV  (same IV, different RV window)
- alpha_64: nearest-expiry ATM IV − 252d RV
- alpha_59: nearest-expiry ATM IV − 20d RV

alpha_73 pairs CM IV(30d) with a 30-trading-day RV window so both legs share
a ~one-month horizon — testing whether same-horizon IV vs RV premium has
cross-sectional predictive power.

Output: data/vrp73_cm_30d_latest.csv
"""

import json
import math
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

TARGET_DTE = 30
RV_WINDOW = 30  # trading days
RISK_FREE_RATE = 0.045
OUT_PATH = "data/vrp73_cm_30d_latest.csv"
MAX_EXPIRIES = 8


def _norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _bs_implied_vol(S, K, T, mid_price, is_call=True):
    """Black-Scholes implied vol inversion for a single option."""
    if mid_price <= 0 or T <= 0:
        return np.nan
    lo, hi = 0.01, 3.0
    if _bs_price(hi, S, K, T, is_call) < mid_price:
        return np.nan
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if _bs_price(mid, S, K, T, is_call) < mid_price:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-6:
            break
    return float(0.5 * (lo + hi))


def _bs_price(vol, S, K, T, is_call=True):
    if vol <= 0 or T <= 0:
        return np.nan
    d1 = (math.log(S / K) + (RISK_FREE_RATE + 0.5 * vol**2) * T) / (vol * math.sqrt(T))
    d2 = d1 - vol * math.sqrt(T)
    if is_call:
        return S * _norm_cdf(d1) - K * math.exp(-RISK_FREE_RATE * T) * _norm_cdf(d2)
    return K * math.exp(-RISK_FREE_RATE * T) * _norm_cdf(-d1) - S * _norm_cdf(-d1)


def compute_atm_iv_for_expiry(tq, exp_str, price, dte):
    """Compute ATM IV for one expiration (median within ±2% moneyness, IV > 5%)."""
    try:
        chain = tq.option_chain(exp_str)
        calls = chain.calls.copy()
        puts = chain.puts.copy()
    except Exception:
        return None

    # int64 dtype fix: volume/OI can be int64 with NaN/inf.
    # fillna(0) + replace inf + astype(int) BEFORE any comparison.
    for df in (calls, puts):
        for col in ("volume", "openInterest"):
            if col in df.columns:
                df[col] = df[col].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

    def liquid_filter(df):
        return (
            ((df["volume"] > 10) | (df["openInterest"] > 100))
            & (df["impliedVolatility"].notna())
            & (df["impliedVolatility"] > 0.05)
            & (df["impliedVolatility"] < 3.0)
            & (df["lastPrice"] > 0)
        )

    calls = calls[liquid_filter(calls)].copy()
    puts = puts[liquid_filter(puts)].copy()

    if len(calls) < 5 or len(puts) < 5:
        return None

    atm_low, atm_high = 0.98, 1.02
    call_moneyness = calls["strike"] / price
    put_moneyness = puts["strike"] / price

    atm_calls = calls[(call_moneyness >= atm_low) & (call_moneyness <= atm_high)]
    atm_puts = puts[(put_moneyness >= atm_low) & (put_moneyness <= atm_high)]

    atm_all = pd.concat([atm_calls, atm_puts], ignore_index=True)

    if len(atm_all) < 3:
        all_liq = pd.concat([calls, puts], ignore_index=True)
        all_liq = all_liq[all_liq["impliedVolatility"] > 0.05]
        if len(all_liq) >= 3:
            idx = (all_liq["strike"] - price).abs().idxmin()
            closest = all_liq.loc[idx]
            atm_iv = float(closest["impliedVolatility"])
            closest_df = pd.DataFrame([closest])
            closest_df["_opt_type"] = "put" if closest["strike"] < price else "call"
            atm_all = closest_df
        else:
            return None

    if "_opt_type" not in atm_all.columns:
        atm_all["_opt_type"] = atm_all["strike"].apply(lambda k: "put" if k < price else "call")

    if len(atm_all) >= 3:
        atm_all["_opt_type"] = atm_all["strike"].apply(lambda k: "put" if k < price else "call")
        atm_iv = float(atm_all["impliedVolatility"].median())
    else:
        atm_iv = float(atm_all["impliedVolatility"].iloc[0])

    # BS-inversion fallback when yfinance floors IV at 0.0625
    if atm_iv <= 0.0626:
        T = dte / 365.0
        bs_ivs = []
        for _, row in atm_all.iterrows():
            bid, ask = row.get("bid", 0), row.get("ask", 0)
            px = float((bid + ask) / 2.0) if (bid > 0 and ask > 0 and ask >= bid) else float(row.get("lastPrice", 0) or 0)
            if px <= 0:
                continue
            is_put = row.get("_opt_type") == "put"
            iv = _bs_implied_vol(price, float(row["strike"]), T, px, is_call=not is_put)
            if iv is not None and not np.isnan(iv) and 0.03 < iv < 2.0:
                bs_ivs.append(iv)
        if len(bs_ivs) >= 2:
            atm_iv = float(np.median(bs_ivs))

    return atm_iv


def compute_rv_30d(ticker_str):
    """Trailing 30-trading-day close-to-close realized volatility annualized."""
    try:
        tq = yf.Ticker(ticker_str)
        # Need ~60 calendar days to get 30 trading days; request 90d for safety
        hist = tq.history(period="90d", interval="1d", auto_adjust=True)
        if hist is None or len(hist) < 40:
            return None
        closes = hist["Close"].dropna()
        if len(closes) < 40:
            return None
        log_rets = np.log(closes / closes.shift(1)).dropna()
        rv_daily = float(log_rets.tail(RV_WINDOW).std())
        rv_annual = rv_daily * math.sqrt(252)
        return rv_annual if rv_annual > 0 else None
    except Exception:
        return None


def interp_cm_variance(points, target_dte):
    """Interpolate total variance (IV² * T) at target DTE, return IV."""
    pts = sorted(points)
    if len(pts) < 2:
        return None
    dtes = np.array([p[0] for p in pts], dtype=float)
    vars_ = np.array([p[1] for p in pts], dtype=float)
    target_t = target_dte / 365.0
    # Allow extrapolation up to 30 days beyond bracketing expirations
    if target_dte < dtes.min() - 30 or target_dte > dtes.max() + 30:
        return None
    var_cm = float(np.interp(target_t, dtes / 365.0, vars_))
    if var_cm <= 0:
        return None
    return float(np.sqrt(var_cm / target_t))


def compute_vrp_cm_30d(ticker_str):
    """Compute VRP = IV_CM(30d)² − RV_30d² for a single ticker."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if price is None or price <= 0:
            return None

        rv = compute_rv_30d(ticker_str)
        if rv is None or rv <= 0:
            return None
        rv_sq = rv * rv

        now = datetime.now().date()
        expirations = []
        for e in list(tq.options):
            try:
                d = datetime.strptime(e, "%Y-%m-%d").date()
            except ValueError:
                continue
            dte = (d - now).days
            if 2 < dte <= 180:
                expirations.append((dte, e))
        expirations.sort()
        if len(expirations) < 3:
            return None

        # Choose expirations straddling each target tenor, cap at 8 chains
        chosen_set = set()
        for target in [TARGET_DTE]:
            below = [x for x in expirations if x[0] <= target]
            above = [x for x in expirations if x[0] >= target]
            if below:
                chosen_set.add(max(below, key=lambda x: x[0]))
            if above:
                chosen_set.add(min(above, key=lambda x: x[0]))
        for x in expirations[:3]:
            chosen_set.add(x)
        chosen = sorted(chosen_set)[:MAX_EXPIRIES]

        var_points = []
        n_contracts_total = 0

        for dte, exp_str in chosen:
            atm_iv = compute_atm_iv_for_expiry(tq, exp_str, price, dte)
            if atm_iv is not None and atm_iv > 0:
                total_var = atm_iv * atm_iv * (dte / 365.0)
                var_points.append((dte, total_var))
                n_contracts_total += 1

        if len(var_points) < 3:
            return None

        iv_cm = interp_cm_variance(var_points, TARGET_DTE)
        if iv_cm is None:
            return None

        vrp = iv_cm * iv_cm - rv_sq

        return {
            "ticker": ticker_str,
            "current_price": round(float(price), 2),
            "rv_30d": round(rv, 4),
            "rv_sq": round(rv_sq, 6),
            "iv_cm_30d": round(iv_cm, 4),
            "vrp": round(vrp, 6),
            "vrp_ratio": round(vrp / rv_sq, 4) if rv_sq > 0 else np.nan,
            "n_expirations": len(var_points),
        }
    except Exception as e:
        print(f"  [WARN] {ticker_str}: {e}")
        return None


if __name__ == "__main__":
    print(f"\nVRP CM 30d Alpha Signal — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    results = []
    for t in FOCUS_TICKERS:
        r = compute_vrp_cm_30d(t)
        if r:
            results.append(r)

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)

    # Cross-sectional rank on VRP (1 = most negative = cheapest vol premium)
    df["vrp_rank"] = df["vrp"].rank(ascending=True, method="min").astype(int)
    df = df.sort_values("vrp_rank").reset_index(drop=True)

    print(df.to_string(index=False))
    print("\nInterpretation:")
    print("   vrp > 0 → IV overstates RV (vol expensive, short vol premium)")
    print("   vrp < 0 → IV understates RV (vol cheap, long vol premium)")
    print("   vrp_ratio > 1 → IV² > RV² (implied variance exceeds realized)")
    print("   Rank 1 = most negative VRP (cheapest volatility relative to realized)")

    os.makedirs("data", exist_ok=True)
    df.to_csv(OUT_PATH, index=False)
    print(f"\nSaved to {OUT_PATH}")
    print(f"Cost: ~$0 (yfinance, free)\n")
