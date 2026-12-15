#!/usr/bin/env python3
"""Compute VRP Term Dynamics alpha signal for focus tickers.

VRP = ATM IV² (constant-maturity interpolated to 7d/30d/90d via total variance)
      − trailing 60-day annualized realized volatility²

Signal:
- VRP slope = (VRP_90d_CM − VRP_7d_CM) / RV²_60d  (normalized in variance space)
- Front slope = (VRP_30d_CM − VRP_7d_CM) / RV²_60d
- Back slope  = (VRP_90d_CM − VRP_30d_CM) / RV²_60d
- ΔVRP_slope_5d = 5-day change in VRP slope from persisted history (mean-reversion dynamics)

Hypothesis:
- Positive VRP slope (long-dated VRP > short-dated VRP) → persistent risk premium priced
  into long-dated options relative to short-dated → cross-sectional outperformance
- Negative VRP slope (short-dated VRP > long-dated VRP) → near-term stress/hedging demand
  spikes short-dated IV² above realized variance → temporary overpricing → mean reversion
  → underperformance over next 5 days
- ΔVRP_slope captures shifts in term structure shape: steepening (Δ>0) = rising long-dated
  fear vs short-dated, flattening (Δ<0) = near-term stress abating

Cross-sectional prediction: IC(VRP_slope, 5d forward return) > 0
(higher slope / steeper long-end VRP -> higher returns)

Distinct from:
- alpha_69: single-tenor (30d CM) VRP level, no term structure
- alpha_70: ATM IV term slope only (no RV, no VRP)
- alpha_06: discrete-expiry VRP slope, no CM interpolation, no RV normalization
- alpha_63: cross-sectional VRP slope at single tenor, no term structure

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ (6 cross-sectional signals).
Output: data/vrp72_term_dyn_latest.csv
History: data/vrp72_term_dyn_history.json (for ΔVRP_slope dynamics and pooled IC)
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

TARGET_DTES = [7, 30, 90]
RV_WINDOW = 60
RISK_FREE_RATE = 0.045
OUT_PATH = "data/vrp72_term_dyn_latest.csv"
HIST_PATH = "data/vrp72_term_dyn_history.json"
MAX_HISTORY_DAYS = 120


def _norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _bs_price(vol, S, K, T, is_call=True):
    if vol <= 0 or T <= 0:
        return np.nan
    d1 = (math.log(S / K) + (RISK_FREE_RATE + 0.5 * vol**2) * T) / (vol * math.sqrt(T))
    d2 = d1 - vol * math.sqrt(T)
    if is_call:
        return S * _norm_cdf(d1) - K * math.exp(-RISK_FREE_RATE * T) * _norm_cdf(d2)
    return K * math.exp(-RISK_FREE_RATE * T) * _norm_cdf(-d2) - S * _norm_cdf(-d1)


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

    # Filter liquid options with valid IV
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

    # Moneyness filter: ATM band widens with DTE (±5% short, ±8% medium, ±12% long)
    if dte <= 14:
        atm_low, atm_high = 0.95, 1.05
    elif dte <= 45:
        atm_low, atm_high = 0.92, 1.08
    else:
        atm_low, atm_high = 0.88, 1.12

    call_moneyness = calls["strike"] / price
    put_moneyness = puts["strike"] / price

    atm_calls = calls[(call_moneyness >= atm_low) & (call_moneyness <= atm_high)]
    atm_puts = puts[(put_moneyness >= atm_low) & (put_moneyness <= atm_high)]

    atm_all = pd.concat([atm_calls, atm_puts], ignore_index=True)

    # Fallback: closest liquid strike if band too narrow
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

    # Ensure _opt_type column exists
    if "_opt_type" not in atm_all.columns:
        atm_all["_opt_type"] = atm_all["strike"].apply(lambda k: "put" if k < price else "call")

    if len(atm_all) >= 3:
        # Tag rows with option type for correct BS inversion
        atm_calls = atm_all[atm_all["_opt_type"] == "call"].copy()
        atm_puts = atm_all[atm_all["_opt_type"] == "put"].copy()
        atm_calls["_opt_type"] = "call"
        atm_puts["_opt_type"] = "put"
        atm_all = pd.concat([atm_calls, atm_puts], ignore_index=True)
        atm_iv = float(atm_all["impliedVolatility"].median())
    else:
        atm_iv = float(atm_all["impliedVolatility"].iloc[0])

    # BS-inversion fallback when yfinance floors IV at 0.0625
    if atm_iv <= 0.0626 and dte:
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


def compute_rv_60d(ticker_str):
    """Trailing 60-day annualized realized volatility (close-to-close log returns)."""
    try:
        tq = yf.Ticker(ticker_str)
        # Need ~90 calendar days to get 60 trading days
        hist = tq.history(period="90d", interval="1d", auto_adjust=True)
        if hist is None or len(hist) < 70:
            return None
        closes = hist["Close"].dropna()
        if len(closes) < 70:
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
    # Allow extrapolation up to 40 days beyond bracketing expirations
    if target_dte < dtes.min() - 40 or target_dte > dtes.max() + 40:
        return None

    var_cm = float(np.interp(target_t, dtes / 365.0, vars_))
    if var_cm <= 0:
        return None
    return float(np.sqrt(var_cm / target_t))


def compute_vrp_term_dynamics(ticker_str):
    """Compute VRP term structure with CM interpolation for a single ticker."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if price is None or price <= 0:
            return None

        # Realized variance (60d trailing)
        rv = compute_rv_60d(ticker_str)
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

        # Select expirations straddling each target tenor, cap at 8 chains
        chosen_set = set()
        for target in TARGET_DTES:
            near = min(expirations, key=lambda x: abs(x[0] - target))
            chosen_set.add(near)
            below = [x for x in expirations if x[0] <= target]
            above = [x for x in expirations if x[0] >= target]
            if below:
                chosen_set.add(max(below, key=lambda x: x[0]))
            if above:
                chosen_set.add(min(above, key=lambda x: x[0]))
        for x in expirations[:3]:
            chosen_set.add(x)
        chosen = sorted(chosen_set)[:8]

        # Collect (dte, total_variance) points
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

        # Constant-maturity IV at 7d / 30d / 90d
        iv_cm = {}
        for t in TARGET_DTES:
            iv_cm[t] = interp_cm_variance(var_points, t)

        iv7, iv30, iv90 = iv_cm[7], iv_cm[30], iv_cm[90]
        if iv7 is None or iv30 is None or iv90 is None:
            return None

        # VRP at each tenor (IV² - RV²) in annualized variance units
        vrp7 = iv7 * iv7 - rv_sq
        vrp30 = iv30 * iv30 - rv_sq
        vrp90 = iv90 * iv90 - rv_sq

        # VRP slope normalized by RV² (dimensionless)
        vrp_slope_7_90 = (vrp90 - vrp7) / rv_sq if rv_sq > 0 else 0.0
        vrp_slope_7_30 = (vrp30 - vrp7) / rv_sq if rv_sq > 0 else 0.0
        vrp_slope_30_90 = (vrp90 - vrp30) / rv_sq if rv_sq > 0 else 0.0

        return {
            "ticker": ticker_str,
            "current_price": round(float(price), 2),
            "rv_60d": round(rv, 4),
            "rv_sq": round(rv_sq, 6),
            "iv_7d_cm": round(iv7, 4),
            "iv_30d_cm": round(iv30, 4),
            "iv_90d_cm": round(iv90, 4),
            "vrp_7d": round(vrp7, 6),
            "vrp_30d": round(vrp30, 6),
            "vrp_90d": round(vrp90, 6),
            "vrp_slope_7_90": round(vrp_slope_7_90, 4),
            "vrp_slope_7_30": round(vrp_slope_7_30, 4),
            "vrp_slope_30_90": round(vrp_slope_30_90, 4),
            "n_expirations": len(var_points),
        }
    except Exception as e:
        print(f"  [WARN] {ticker_str}: {e}")
        return None


def load_history():
    hist = {}
    if os.path.exists(HIST_PATH):
        try:
            with open(HIST_PATH) as f:
                hist = json.load(f)
        except Exception:
            hist = {}
    return hist


def append_history(row, hist):
    """Append today's VRP slope to JSON history (one entry per ticker per day)."""
    today = datetime.now().strftime("%Y-%m-%d")
    ticker = row["ticker"]
    entries = hist.get(ticker, [])
    # Avoid duplicate same-day entries
    entries = [e for e in entries if e.get("date") != today]
    entries.append({
        "date": today,
        "vrp_slope_7_90": row["vrp_slope_7_90"],
    })
    entries = entries[-MAX_HISTORY_DAYS:]
    hist[ticker] = entries


def compute_slope_change(ticker, hist):
    """5-day change in VRP slope from history."""
    entries = hist.get(ticker, [])
    if len(entries) < 2:
        return None
    # Need entries at least 5 trading days apart; approximate with len >= 6
    if len(entries) >= 6:
        return entries[-1]["vrp_slope_7_90"] - entries[-6]["vrp_slope_7_90"]
    return None


if __name__ == "__main__":
    print(f"\nVRP Term Dynamics (CM 7/30/90d) -- {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    # Load existing history BEFORE computing today's signals
    hist = load_history()

    results = []
    for t in FOCUS_TICKERS:
        r = compute_vrp_term_dynamics(t)
        if r:
            results.append(r)

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)

    # Add 5-day slope change from history
    df["vrp_slope_delta_5d"] = df["ticker"].apply(lambda t: compute_slope_change(t, hist))
    df["vrp_slope_delta_5d"] = pd.to_numeric(df["vrp_slope_delta_5d"], errors="coerce").round(4)

    # Cross-sectional rank on main signal (1 = most negative slope = near-term stress)
    df["vrp_slope_rank"] = df["vrp_slope_7_90"].rank(ascending=True, method="min").astype(int)
    df = df.sort_values("vrp_slope_7_90").reset_index(drop=True)

    print(df.to_string(index=False))
    print("\nInterpretation:")
    print("   vrp_slope_7_90 > 0 -> long-dated VRP > short-dated VRP (persistent premium)")
    print("   vrp_slope_7_90 < 0 -> short-dated VRP > long-dated VRP (near-term stress)")
    print("   vrp_slope_delta_5d > 0 -> steepening (long-dated fear rising)")
    print("   vrp_slope_delta_5d < 0 -> flattening (near-term stress abating)")
    print("   Rank 1 = most negative slope (predicted underperformer under hypothesis)")

    os.makedirs("data", exist_ok=True)
    df.to_csv(OUT_PATH, index=False)
    print(f"\nSaved to {OUT_PATH}")

    # Append today's data to history
    for _, row in df.iterrows():
        append_history(row.to_dict(), hist)
    os.makedirs(os.path.dirname(HIST_PATH) or ".", exist_ok=True)
    with open(HIST_PATH, "w") as f:
        json.dump(hist, f, indent=1)
    print(f"History appended -> {HIST_PATH}")