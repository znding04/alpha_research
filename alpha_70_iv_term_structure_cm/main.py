#!/usr/bin/env python3
"""Compute IV Term Structure Slope (Constant Maturity 7/30/90d) for focus tickers.

Signal: slope = (IV_90d_CM - IV_7d_CM) / IV_30d_CM

Hypothesis: Steeply backwardated term structure (negative slope: short-dated IV
>> long-dated IV) signals near-term stress/fear that tends to mean-revert.
Cross-sectionally, tickers with the most backwardated slopes should underperform
over the next 5 trading days.

Methodology:
- For each ticker, extract ATM IV at multiple expirations from yfinance chains
- Interpolate IV to constant maturities (7d, 30d, 90d) via total variance:
  total_var = IV^2 * T, linear interpolation in total variance space
- Compute normalized slope: (IV_90 - IV_7) / IV_30
- Also compute front slope (IV_30 - IV_7)/IV_30 and back slope (IV_90 - IV_30)/IV_30

Distinct from:
- alpha_66: 30d/90d slope only (log ratio), no 7d anchor
- alpha_48/56/58: nearest-expiry discrete picks, no CM interpolation
- alpha_27: ~7d/~49d discrete expiries without CM interpolation

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ (6 cross-sectional signals).
Output: data/iv_term_slope70_latest.csv
History: data/iv_term_slope70_history.json (for future change signals)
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
OUT_PATH = "data/iv_term_slope70_latest.csv"
HIST_PATH = "data/iv_term_slope70_history.json"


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


def atm_iv_for_expiry(tq, exp_str, price, dte=None):
    """Median ATM IV (within +/-2% moneyness, IV>5%) for one expiration.

    Returns yfinance IV, or BS-inverted IV when yfinance floors at 0.0625.
    """
    try:
        chain = tq.option_chain(exp_str)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)
    except Exception:
        return None

    # int64 dtype fix (alpha_01 pattern): volume/OI can be int64 with NaN/inf.
    # fillna(0) + replace inf + astype(int) BEFORE any comparison.
    for col in ("volume", "openInterest"):
        if col in df.columns:
            df[col] = df[col].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

    df = df[
        ((df["volume"] > 10) | (df["openInterest"] > 100))
        & (df["impliedVolatility"].notna())
        & (df["impliedVolatility"] > 0.01)
        & (df["impliedVolatility"] < 3.0)
        & (df["lastPrice"] > 0)
    ].copy()
    if len(df) < 5:
        return None

    moneyness = df["strike"] / price
    atm = df[(moneyness >= 0.98) & (moneyness <= 1.02) & (df["impliedVolatility"] > 0.05)]
    if len(atm) >= 3:
        yf_iv = float(atm["impliedVolatility"].median())
    else:
        valid = df[df["impliedVolatility"] > 0.05]
        if valid.empty:
            return None
        idx = (valid["strike"] - price).abs().idxmin()
        yf_iv = float(valid.loc[idx, "impliedVolatility"])

    # yfinance frequently floors ATM IV at 0.0625; re-derive via BS inversion.
    if yf_iv <= 0.0626 and dte:
        T = dte / 365.0
        bs_ivs = []
        near = df[(moneyness >= 0.98) & (moneyness <= 1.02)]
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
            return float(np.median(bs_ivs))
    return yf_iv


def interp_cm_iv(points, target_dte):
    """Interpolate IV at target DTE via total-variance linear interpolation.

    points: list of (dte, iv) tuples sorted by dte.
    Returns None if target is too far outside the available range (>20 days).
    """
    pts = sorted(points)
    if len(pts) < 2:
        return None
    dtes = np.array([p[0] for p in pts], dtype=float)
    ivs = np.array([p[1] for p in pts], dtype=float)
    total_var = ivs**2 * (dtes / 365.0)
    target_t = target_dte / 365.0
    # Allow extrapolation up to 20 days beyond the bracketing expirations.
    if target_dte < dtes.min() - 20 or target_dte > dtes.max() + 20:
        return None
    var_cm = float(np.interp(target_t, dtes / 365.0, total_var))
    if var_cm <= 0:
        return None
    return float(np.sqrt(var_cm / target_t))


def compute_term_slope(ticker_str):
    """Compute CM IV term structure slope for a single ticker."""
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
        if len(expirations) < 2:
            return None

        # Fetch chains: nearest expiries straddling each target tenor, capped at 8.
        chosen_set = set()
        for target in TARGET_DTES:
            near = min(expirations, key=lambda x: abs(x[0] - target))
            chosen_set.add(near)
            # Also include the bracketing pair when available.
            below = [x for x in expirations if x[0] <= target]
            above = [x for x in expirations if x[0] >= target]
            if below:
                chosen_set.add(max(below, key=lambda x: x[0]))
            if above:
                chosen_set.add(min(above, key=lambda x: x[0]))
        # Always include the nearest few expiries for the front end.
        for x in expirations[:3]:
            chosen_set.add(x)
        chosen = sorted(chosen_set)[:8]

        points = []
        n_contracts_total = 0
        for dte, exp_str in chosen:
            iv = atm_iv_for_expiry(tq, exp_str, price, dte=dte)
            if iv is not None and iv > 0:
                points.append((dte, iv))

        if len(points) < 2:
            return None

        # Constant-maturity IVs at 7d / 30d / 90d.
        iv_cm = {}
        for t in TARGET_DTES:
            v = interp_cm_iv(points, t)
            iv_cm[t] = v

        iv7, iv30, iv90 = iv_cm[7], iv_cm[30], iv_cm[90]
        if iv7 is None or iv30 is None or iv90 is None or iv30 <= 0:
            return None

        slope_7_90 = (iv90 - iv7) / iv30
        slope_7_30 = (iv30 - iv7) / iv30
        slope_30_90 = (iv90 - iv30) / iv30

        return {
            "ticker": ticker_str,
            "current_price": round(float(price), 2),
            "iv_7d": round(iv7, 4),
            "iv_30d": round(iv30, 4),
            "iv_90d": round(iv90, 4),
            "slope_7_90": round(slope_7_90, 4),
            "slope_7_30": round(slope_7_30, 4),
            "slope_30_90": round(slope_30_90, 4),
            "n_expirations": len(points),
            "n_contracts": n_contracts_total,
        }
    except Exception as e:
        print(f"  [WARN] {ticker_str}: {e}")
        return None


def append_history(row, hist_path=HIST_PATH, max_days=120):
    """Append today's slope to the JSON history (one entry per ticker per day)."""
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
    entries.append({"date": today, "slope_7_90": row["slope_7_90"]})
    entries = entries[-max_days:]
    hist[row["ticker"]] = entries
    os.makedirs(os.path.dirname(hist_path) or ".", exist_ok=True)
    with open(hist_path, "w") as f:
        json.dump(hist, f, indent=1)


if __name__ == "__main__":
    print(f"\nIV Term Structure Slope (CM 7/30/90d) -- {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    results = []
    for t in FOCUS_TICKERS:
        r = compute_term_slope(t)
        if r:
            results.append(r)

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)
    # Cross-sectional rank on the main slope signal (1 = most backwardated).
    df["slope_rank"] = df["slope_7_90"].rank(ascending=True, method="min").astype(int)
    df = df.sort_values("slope_7_90").reset_index(drop=True)
    print(df.to_string(index=False))
    print("\nInterpretation:")
    print("   slope_7_90 < 0 -> backwardation (short IV >> long IV): near-term stress")
    print("   slope_7_90 > 0 -> contango (long IV > short IV): calm / complacent")
    print("   Rank 1 = most backwardated (predicted underperformer under hypothesis)")

    os.makedirs("data", exist_ok=True)
    df.to_csv(OUT_PATH, index=False)
    print(f"\nSaved to {OUT_PATH}")

    for _, row in df.iterrows():
        append_history(row.to_dict())
    print(f"History appended -> {HIST_PATH}")
