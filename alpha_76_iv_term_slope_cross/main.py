#!/usr/bin/env python3
"""IV Term Structure Slope — Cross-Sectional ATM IV Curve Slope (CM 14/30/60d).

Signal: slope = (IV_60d_CM − IV_14d_CM) / IV_30d_CM
        where IV_Xd_CM is ATM IV interpolated to constant maturity X days
        via total-variance linear interpolation across available expirations.

Hypothesis: Steep backwardation (IV_14d >> IV_60d, negative slope) signals
near-term stress that mean-reverts → predicted underperformance next 5 days.
Positive slope (contango) signals complacency or structural fear → predicted outperformance.

Cross-sectionally ranked over the 6 focus tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ).
Output saved to data/iv_term_slope_cross_latest.csv.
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


FOCUS_TICKERS = ["AAPL", "MSFT", "GOOGL", "AMZN", "SPY", "QQQ"]
TARGET_DTES = [14, 30, 60]
RISK_FREE_RATE = 0.045
OUT_PATH = "data/iv_term_slope_cross_latest.csv"
HIST_PATH = "data/iv_term_slope_cross_history.json"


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


def get_atm_iv_for_expiry(tq, exp_str, price, dte):
    """Compute ATM IV for one expiration chain."""
    try:
        chain = tq.option_chain(exp_str)
        calls = chain.calls.copy()
        puts = chain.puts.copy()
    except Exception:
        return None

    # int64 dtype fix (alpha_01 pattern): volume/OI can be int64 with NaN/inf.
    for df in (calls, puts):
        for col in ("volume", "openInterest"):
            if col in df.columns:
                df[col] = df[col].fillna(0).replace([np.inf, -np.inf], 0).astype(int)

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

    call_moneyness = calls["strike"] / price
    put_moneyness = puts["strike"] / price

    atm_all = pd.concat([
        calls[(call_moneyness >= 0.98) & (call_moneyness <= 1.02) & (calls["impliedVolatility"] > 0.05)],
        puts[(put_moneyness >= 0.98) & (put_moneyness <= 1.02) & (puts["impliedVolatility"] > 0.05)],
    ], ignore_index=True)

    if len(atm_all) >= 3:
        atm_iv = float(atm_all["impliedVolatility"].median())
    else:
        all_valid = pd.concat([calls, puts], ignore_index=True)
        valid = all_valid[all_valid["impliedVolatility"] > 0.05]
        if valid.empty:
            return None
        idx = (valid["strike"] - price).abs().idxmin()
        atm_iv = float(valid.loc[idx, "impliedVolatility"])

    # BS-inversion fallback when yfinance floors ATM IV at 0.0625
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

    return atm_iv


def interp_cm_value(points, target_dte):
    """Interpolate total variance to target DTE, then convert back to IV.

    points: list of (dte, IV) tuples sorted by dte.
    Returns IV at target_dte via linear interpolation of total variance w = IV^2 * T.
    """
    pts = sorted(points)
    if len(pts) < 2:
        return None
    dtes = np.array([p[0] for p in pts], dtype=float)
    vals = np.array([p[1] for p in pts], dtype=float)

    target_t = target_dte / 365.0
    if target_dte < dtes.min() - 40 or target_dte > dtes.max() + 40:
        return None

    total_var = vals**2 * (dtes / 365.0)
    var_cm = float(np.interp(target_t, dtes / 365.0, total_var))
    if var_cm <= 0:
        return None
    return float(np.sqrt(var_cm / target_t))


def compute_term_structure(ticker_str):
    """Compute constant-maturity ATM IV term structure for a single ticker."""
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
                dte = (d - now).days
                if 2 < dte <= 180:
                    expirations.append((dte, e))
            except ValueError:
                continue
        expirations.sort()

        if len(expirations) < 3:
            return None

        # Choose expirations straddling target tenors (up to 8)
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

        atm_points = []
        n_contracts_total = 0

        for dte, exp_str in chosen:
            iv = get_atm_iv_for_expiry(tq, exp_str, price, dte=dte)
            if iv is not None and 0.03 < iv < 3.0:
                atm_points.append((dte, iv))
                n_contracts_total += 1

        if len(atm_points) < 3:
            return None

        # Constant-maturity ATM IVs
        iv_cm = {}
        for t in TARGET_DTES:
            iv_cm[t] = interp_cm_value(atm_points, t)

        iv14, iv30, iv60 = iv_cm[14], iv_cm[30], iv_cm[60]

        if iv14 is None or iv30 is None or iv60 is None or iv30 <= 0:
            return None

        # Normalized slopes
        slope_14_60 = (iv60 - iv14) / iv30
        slope_14_30 = (iv30 - iv14) / iv30
        slope_30_60 = (iv60 - iv30) / iv30

        return {
            "ticker": ticker_str,
            "current_price": round(float(price), 2),
            "iv_14d": round(iv14, 4),
            "iv_30d": round(iv30, 4),
            "iv_60d": round(iv60, 4),
            "slope_14_60": round(slope_14_60, 4),
            "slope_14_30": round(slope_14_30, 4),
            "slope_30_60": round(slope_30_60, 4),
            "n_expirations": len(atm_points),
            "n_contracts": n_contracts_total,
        }
    except Exception as e:
        print(f"  [WARN] {ticker_str}: {e}")
        return None


def append_history(row):
    """Append today's slope to JSON history (max 120 days)."""
    today = datetime.now().strftime("%Y-%m-%d")
    hist = {}
    if os.path.exists(HIST_PATH):
        try:
            with open(HIST_PATH) as f:
                hist = json.load(f)
        except Exception:
            hist = {}
    entries = hist.get(row["ticker"], [])
    entries = [e for e in entries if e.get("date") != today]
    entries.append({"date": today, "slope_14_60": row["slope_14_60"]})
    entries = entries[-120:]
    hist[row["ticker"]] = entries
    os.makedirs(os.path.dirname(HIST_PATH) or ".", exist_ok=True)
    with open(HIST_PATH, "w") as f:
        json.dump(hist, f, indent=1)


if __name__ == "__main__":
    print(f"\n📈 IV Term Structure Slope (CM 14/30/60d) — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    results = []
    for t in FOCUS_TICKERS:
        r = compute_term_structure(t)
        if r:
            results.append(r)

    if not results:
        print("No data collected.")
        exit(1)

    df = pd.DataFrame(results)
    # Cross-sectional rank: 1 = most negative slope (steepest backwardation = stress)
    df["slope_rank"] = df["slope_14_60"].rank(ascending=True, method="min").astype(int)
    df = df.sort_values("slope_14_60").reset_index(drop=True)
    print(df.to_string(index=False))
    print("\nInterpretation:")
    print("   slope_14_60 < 0 -> backwardation (IV_14d > IV_60d): near-term stress, predicted underperformance")
    print("   slope_14_60 > 0 -> contango (IV_60d > IV_14d): complacency or structural fear, predicted outperformance")
    print("   Rank 1 = most negative slope (steepest backwardation, predicted underperformer)")

    os.makedirs("data", exist_ok=True)
    df.to_csv(OUT_PATH, index=False)
    print(f"\n✅ Saved to {OUT_PATH}")

    for _, row in df.iterrows():
        append_history(row.to_dict())
    print(f"History appended -> {HIST_PATH}")