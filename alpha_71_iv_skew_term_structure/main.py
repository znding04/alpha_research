#!/usr/bin/env python3
"""Compute IV Skew Term Structure signal for focus tickers.

Signal: skew_slope = (skew_90d_CM - skew_7d_CM) / IV_30d_CM

Where skew_T = put IV (95% moneyness) - call IV (105% moneyness) at maturity T,
interpolated to constant maturities (7d, 30d, 90d) via total variance interpolation.

Hypothesis: When short-dated skew is much steeper than long-dated skew
(negative skew slope), near-term downside fear is elevated relative to
longer-term fear. This temporary stress tends to mean-revert, so tickers
with the most negative skew slopes should underperform over the next 5 days.
Conversely, when long-dated skew exceeds short-dated skew (positive slope),
markets price persistent structural risk, which may signal continued
underperformance (or outperformance if fear is overblown long-term).

Cross-sectional prediction: IC(skew_slope, 5d forward return) > 0 
(higher slope / steeper long-end skew -> higher returns).

Methodology:
- For each ticker, extract option chains at multiple expirations
- Compute skew at each expiry: median put IV (90-95% moneyness) - median call IV (105-110% moneyness)
- Interpolate skew to constant maturities (7d, 30d, 90d) via total variance
- Compute normalized skew slope: (skew_90 - skew_7) / ATM_IV_30
- Also compute front skew slope (skew_30 - skew_7) and back slope (skew_90 - skew_30)

Distinct from:
- alpha_68/67/62: Single-maturity (~30d) skew level/change, no term structure of skew
- alpha_70/66: ATM IV term structure slope, not skew term structure
- alpha_02/26/28: Discrete expiry skew without CM interpolation

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ (6 cross-sectional signals).
Output: data/iv_skew_term71_latest.csv
History: data/iv_skew_term71_history.json (for future change signals)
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
from datetime import datetime

from common.universe import FOCUS_TICKERS

TARGET_DTES = [7, 30, 90]
RISK_FREE_RATE = 0.045
OUT_PATH = "data/iv_skew_term71_latest.csv"
HIST_PATH = "data/iv_skew_term71_history.json"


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


def compute_skew_for_expiry(tq, exp_str, price, dte=None):
    """Compute skew metrics for one expiration.

    Returns dict with skew, skew_25d, atm_iv or None if insufficient data.
    Skew = median put IV (90-95% moneyness) - median call IV (105-110% moneyness)
    """
    try:
        chain = tq.option_chain(exp_str)
        calls = chain.calls.copy()
        puts = chain.puts.copy()
    except Exception:
        return None

    # int64 dtype fix (alpha_01 pattern): volume/OI can be int64 with NaN/inf.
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
            & (df["impliedVolatility"] > 0.01)
            & (df["impliedVolatility"] < 3.0)
            & (df["lastPrice"] > 0)
        )

    calls = calls[liquid_filter(calls)].copy()
    puts = puts[liquid_filter(puts)].copy()

    if len(calls) < 5 or len(puts) < 5:
        return None

    # Moneyness bands for skew calculation (widened for robustness on longer tenors)
    # OTM puts: 85-95% moneyness (downside)
    # OTM calls: 105-115% moneyness (upside)
    # ATM: 98-102% moneyness
    call_moneyness = calls["strike"] / price
    put_moneyness = puts["strike"] / price

    otm_puts = puts[(put_moneyness >= 0.85) & (put_moneyness <= 0.95) & (puts["impliedVolatility"] > 0.05)]
    otm_calls = calls[(call_moneyness >= 1.05) & (call_moneyness <= 1.15) & (calls["impliedVolatility"] > 0.05)]
    atm_all = pd.concat([
        calls[(call_moneyness >= 0.98) & (call_moneyness <= 1.02) & (calls["impliedVolatility"] > 0.05)],
        puts[(put_moneyness >= 0.98) & (put_moneyness <= 1.02) & (puts["impliedVolatility"] > 0.05)]
    ], ignore_index=True)

    if len(otm_puts) < 1 or len(otm_calls) < 1:
        return None

    put_iv_otm = float(otm_puts["impliedVolatility"].median())
    call_iv_otm = float(otm_calls["impliedVolatility"].median())
    skew = put_iv_otm - call_iv_otm

    # ATM IV for normalization
    if len(atm_all) >= 3:
        atm_iv = float(atm_all["impliedVolatility"].median())
    else:
        # Fallback: closest strike
        all_valid = pd.concat([calls, puts], ignore_index=True)
        valid = all_valid[all_valid["impliedVolatility"] > 0.05]
        if valid.empty:
            return None
        idx = (valid["strike"] - price).abs().idxmin()
        atm_iv = float(valid.loc[idx, "impliedVolatility"])

    # BS-inversion fallback when yfinance floors IV at 0.0625
    if atm_iv <= 0.0626 and dte:
        T = dte / 365.0
        bs_ivs = []
        near = atm_all.copy()
        for _, row in near.iterrows():
            bid, ask = row.get("bid", 0), row.get("ask", 0)
            px = float((bid + ask) / 2.0) if (bid > 0 and ask > 0 and ask >= bid) else float(row.get("lastPrice", 0) or 0)
            if px <= 0:
                continue
            is_put = "contractType" in row and str(row["contractType"]).lower() == "put"
            iv = _bs_implied_vol(price, float(row["strike"]), T, px, is_call=not is_put)
            if iv is not None and not np.isnan(iv) and 0.03 < iv < 2.0:
                bs_ivs.append(iv)
        if len(bs_ivs) >= 2:
            atm_iv = float(np.median(bs_ivs))

    return {
        "skew": skew,
        "put_iv_otm": put_iv_otm,
        "call_iv_otm": call_iv_otm,
        "atm_iv": atm_iv,
        "n_otm_puts": len(otm_puts),
        "n_otm_calls": len(otm_calls),
    }


def interp_cm_value(points, target_dte, values_are_skew=False):
    """Interpolate value at target DTE.

    For IV: interpolate total variance w = IV^2 * T, then IV = sqrt(w/T).
    For skew: linear interpolation in skew space (skew is already a difference).

    points: list of (dte, value) tuples sorted by dte.
    Returns None if target is too far outside available range (>40 days).
    """
    pts = sorted(points)
    if len(pts) < 2:
        return None
    dtes = np.array([p[0] for p in pts], dtype=float)
    vals = np.array([p[1] for p in pts], dtype=float)

    target_t = target_dte / 365.0
    # Allow extrapolation up to 40 days beyond bracketing expirations
    if target_dte < dtes.min() - 40 or target_dte > dtes.max() + 40:
        return None

    if values_are_skew:
        # Linear interpolation for skew
        return float(np.interp(target_t, dtes / 365.0, vals))
    else:
        # Total variance interpolation for IV
        total_var = vals**2 * (dtes / 365.0)
        var_cm = float(np.interp(target_t, dtes / 365.0, total_var))
        if var_cm <= 0:
            return None
        return float(np.sqrt(var_cm / target_t))


def compute_skew_term_structure(ticker_str):
    """Compute CM skew term structure for a single ticker."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if price is None or price <= 0:
            return None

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

        # Fetch chains: nearest expiries straddling each target tenor, capped at 8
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

        skew_points = []
        atm_points = []
        n_contracts_total = 0

        for dte, exp_str in chosen:
            result = compute_skew_for_expiry(tq, exp_str, price, dte=dte)
            if result is not None:
                skew_points.append((dte, result["skew"]))
                atm_points.append((dte, result["atm_iv"]))
                n_contracts_total += result["n_otm_puts"] + result["n_otm_calls"]

        if len(skew_points) < 3:
            return None

        # Constant-maturity skews at 7d / 30d / 90d
        skew_cm = {}
        atm_cm = {}
        for t in TARGET_DTES:
            skew_cm[t] = interp_cm_value(skew_points, t, values_are_skew=True)
            atm_cm[t] = interp_cm_value(atm_points, t, values_are_skew=False)

        skew7, skew30, skew90 = skew_cm[7], skew_cm[30], skew_cm[90]
        iv30 = atm_cm[30]

        if skew7 is None or skew30 is None or skew90 is None or iv30 is None or iv30 <= 0:
            return None

        # Skew term structure slopes (normalized by ATM IV 30d)
        slope_7_90 = (skew90 - skew7) / iv30
        slope_7_30 = (skew30 - skew7) / iv30
        slope_30_90 = (skew90 - skew30) / iv30

        return {
            "ticker": ticker_str,
            "current_price": round(float(price), 2),
            "skew_7d": round(skew7, 4),
            "skew_30d": round(skew30, 4),
            "skew_90d": round(skew90, 4),
            "iv_30d": round(iv30, 4),
            "skew_slope_7_90": round(slope_7_90, 4),
            "skew_slope_7_30": round(slope_7_30, 4),
            "skew_slope_30_90": round(slope_30_90, 4),
            "n_expirations": len(skew_points),
            "n_contracts": n_contracts_total,
        }
    except Exception as e:
        print(f"  [WARN] {ticker_str}: {e}")
        return None


def append_history(row, hist_path=HIST_PATH, max_days=120):
    """Append today's skew slope to JSON history (one entry per ticker per day)."""
    today = datetime.now().strftime("%Y-%m-%d")
    hist = {}
    if os.path.exists(hist_path):
        try:
            with open(hist_path) as f:
                hist = json.load(f)
        except Exception:
            hist = {}
    entries = hist.get(row["ticker"], [])
    entries = [e for e in entries if e.get("date") != today]
    entries.append({"date": today, "skew_slope_7_90": row["skew_slope_7_90"]})
    entries = entries[-max_days:]
    hist[row["ticker"]] = entries
    os.makedirs(os.path.dirname(hist_path) or ".", exist_ok=True)
    with open(hist_path, "w") as f:
        json.dump(hist, f, indent=1)


if __name__ == "__main__":
    print(f"\nIV Skew Term Structure (CM 7/30/90d) -- {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    results = []
    for t in FOCUS_TICKERS:
        r = compute_skew_term_structure(t)
        if r:
            results.append(r)

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)
    # Cross-sectional rank on main signal (1 = most negative slope = steep front skew)
    df["slope_rank"] = df["skew_slope_7_90"].rank(ascending=True, method="min").astype(int)
    df = df.sort_values("skew_slope_7_90").reset_index(drop=True)
    print(df.to_string(index=False))
    print("\nInterpretation:")
    print("   skew_slope_7_90 < 0 -> front skew >> back skew: near-term fear premium")
    print("   skew_slope_7_90 > 0 -> back skew >> front skew: persistent structural fear")
    print("   Rank 1 = most negative slope (predicted underperformer under hypothesis)")

    os.makedirs("data", exist_ok=True)
    df.to_csv(OUT_PATH, index=False)
    print(f"\nSaved to {OUT_PATH}")

    for _, row in df.iterrows():
        append_history(row.to_dict())
    print(f"History appended -> {HIST_PATH}")
