#!/usr/bin/env python3
"""Compute VRP with Constant-Maturity IV (IV²_CM - RV²) for focus tickers.

VRP = ATM IV² (interpolated to exactly 30d constant maturity via total variance)
      − trailing 60-day annualized realized volatility²

This signal combines:
- Constant-maturity IV interpolation (same total-variance method as alpha_66)
- 60-day trailing RV window (same as alpha_65)

Distinct from:
- alpha_65: nearest-expiry ATM IV + 60d RV
- alpha_61/64: nearest-expiry ATM IV + 252d RV
- alpha_66: term structure slope (CM) without VRP

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ (6 cross-sectional signals).
Output: data/vrp69_cm_latest.csv
History: data/vrp69_cm_history.json (for future ΔVRP and pooled IC)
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
RV_WINDOW = 60
RISK_FREE_RATE = 0.045
OUT_PATH = "data/vrp69_cm_latest.csv"
HIST_PATH = "data/vrp69_cm_history.json"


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
    """Median ATM IV (±2% moneyness, IV>5%) for one expiration, with BS fallback at floor."""
    try:
        chain = tq.option_chain(exp_str)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)
    except Exception:
        return None
    # int64 dtype fix (same as alpha_01): volume/OI can be int64 with NaN/inf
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
    # yfinance frequently floors ATM IV at 0.0625; when at floor, re-derive via BS inversion
    if yf_iv <= 0.0626 and dte:
        T = dte / 365.0
        bs_ivs = []
        near = df[(moneyness >= 0.98) & (moneyness <= 1.02)]
        for _, row in near.iterrows():
            bid, ask = row.get("bid", 0), row.get("ask", 0)
            px = float((bid + ask) / 2.0) if (bid > 0 and ask > 0 and ask >= bid) else float(row.get("lastPrice", 0) or 0)
            if px <= 0:
                continue
            iv = _bs_implied_vol(price, float(row["strike"]), T, px, is_call=True)
            if "contractType" in row and str(row["contractType"]).lower() == "put":
                iv = _bs_implied_vol(price, float(row["strike"]), T, px, is_call=False)
            if iv is not None and not np.isnan(iv) and 0.03 < iv < 2.0:
                bs_ivs.append(iv)
        if len(bs_ivs) >= 2:
            return float(np.median(bs_ivs))
    return yf_iv


def interp_cm_iv(points, target_dte):
    """Interpolate IV at target DTE via total-variance linear interpolation."""
    pts = sorted(points)
    if len(pts) < 2:
        return None
    dtes = np.array([p[0] for p in pts], dtype=float)
    ivs = np.array([p[1] for p in pts], dtype=float)
    total_var = ivs**2 * (dtes / 365.0)
    target_t = target_dte / 365.0
    if target_dte < dtes.min() - 15 or target_dte > dtes.max() + 15:
        return None
    var_cm = float(np.interp(target_t, dtes / 365.0, total_var))
    if var_cm <= 0:
        return None
    return float(np.sqrt(var_cm / target_t))


def compute_rv_annualized(ticker_str):
    """Trailing RV_WINDOW-day annualized realized volatility."""
    try:
        tq = yf.Ticker(ticker_str)
        start = (datetime.now() - timedelta(days=730)).strftime("%Y-%m-%d")
        end = datetime.now().strftime("%Y-%m-%d")
        hist = tq.history(start=start, end=end, interval="1d", auto_adjust=True)
        close = hist["Close"].dropna()
        if len(close) < RV_WINDOW + 30:
            return None
        log_ret = np.log(close / close.shift(1)).dropna()
        if len(log_ret) < RV_WINDOW:
            return None
        rv = float(log_ret.iloc[-RV_WINDOW:].std() * np.sqrt(252))
        return rv
    except Exception as e:
        print(f"  [DEBUG] {ticker_str} RV ERROR: {e}")
        return None


def compute_vrp_cm(ticker_str):
    """Compute CM VRP = IV_CM(30d)² - RV² for a single ticker."""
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
        # Cap chain fetches: nearest 6 expiries that straddle 90d
        chosen = expirations[:6]
        far = [x for x in expirations if x[0] >= 90]
        if far and far[0] not in chosen:
            chosen.append(far[0])

        points = []
        used = []
        for dte, exp_str in chosen:
            iv = atm_iv_for_expiry(tq, exp_str, price, dte=dte)
            if iv is not None and iv > 0:
                points.append((dte, iv))
                used.append(dte)
        if len(points) < 2:
            return None
        iv_cm = interp_cm_iv(points, TARGET_DTE)
        if iv_cm is None or iv_cm <= 0:
            return None
        rv = compute_rv_annualized(ticker_str)
        if rv is None:
            return None
        vrp = iv_cm**2 - rv**2
        return {
            "ticker": ticker_str,
            "current_price": round(float(price), 2),
            "iv_cm_30d": round(iv_cm, 4),
            "rv": round(rv, 4),
            "vrp": round(vrp, 6),
            "vrp_ratio": round(vrp / rv**2, 4) if rv != 0 else np.nan,
            "n_expiries": len(points),
            "dtes_used": ";".join(str(d) for d in used),
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {e}")
        return None


def load_history():
    if os.path.exists(HIST_PATH):
        try:
            with open(HIST_PATH) as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def main():
    print(f"\n🔍 VRP (CM IV² - RV²) Alpha Signal — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    history = load_history()
    today = datetime.now().date().isoformat()

    results = []
    for t in FOCUS_TICKERS:
        r = compute_vrp_cm(t)
        if r:
            results.append(r)
            print(f"  {t}: IV_CM={r['iv_cm_30d']:.4f} RV={r['rv']:.4f} VRP={r['vrp']:+.6f} (DTEs {r['dtes_used']})")
        else:
            print(f"  ⚠️ {t}: failed")

    if not results:
        print("No data collected.")
        sys.exit(1)

    df = pd.DataFrame(results)
    # Cross-sectional rank: 1 = most extreme positive VRP (overpriced vol)
    df["vrp_rank"] = df["vrp"].rank(method="min", ascending=False).astype(int)
    df = df.sort_values("vrp", ascending=False).reset_index(drop=True)
    print("\n" + df.to_string(index=False))
    print("\n💡 VRP > 0 → IV overpriced vs RV (short-vol bias); VRP < 0 → IV underpriced (long-vol bias).")
    print("   vrp_rank = 1 is highest VRP (most overpriced vol).")

    # Persist history (dedupe by date, cap at 130 snapshots per ticker)
    for row in df.itertuples():
        series = [s for s in history.get(row.ticker, []) if s["date"] != today]
        series.append({
            "date": today,
            "vrp": float(row.vrp),
            "iv_cm_30d": float(row.iv_cm_30d),
            "rv": float(row.rv),
            "vrp_ratio": float(row.vrp_ratio) if not np.isnan(row.vrp_ratio) else None
        })
        history[row.ticker] = series[-130:]
    os.makedirs("data", exist_ok=True)
    with open(HIST_PATH, "w") as f:
        json.dump(history, f, indent=2)

    df.to_csv(OUT_PATH, index=False)
    print(f"\n✅ Saved to {OUT_PATH} and {HIST_PATH}")
    print(f"   Total tickers processed: {len(df)}")


if __name__ == "__main__":
    main()