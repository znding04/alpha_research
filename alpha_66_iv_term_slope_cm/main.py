#!/usr/bin/env python3
"""Compute IV Term Structure Slope (constant-maturity) for focus tickers.

Signal = ATM IV term-structure slope interpolated to constant maturities.

For each ticker we collect ATM IV at several expiries, convert each point
to total variance (IV^2 * T, T in years), linearly interpolate total
variance to 30d and 90d constant maturities, convert back:

    IV_cm(H) = sqrt( Var_interp(H) / H_years )

    slope = ln( IV_90d / IV_30d )          # dimensionless, cross-name comparable
    slope_rank = cross-sectional rank of slope (1 = steepest backwardation)

Distinct from nearest-expiry slope alphas (alpha_48/56/58/27): those pick
two discrete expiries, so the tenor gap varies by ticker/day and the slope
is not comparable across names. Constant-maturity variance interpolation
fixes the horizons at exactly 30d/90d for every name.

Hypothesis (mean-reversion / stress): a sharply downward-sloping curve
(short IV >> long IV, negative slope) marks acute near-term stress that
tends to mean-revert; a steep upward slope (contango) marks complacency.
Cross-sectionally, the most backwardated names should outperform over the
next 5 trading days if the stress premium unwinds.

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ.
Output: data/iv_term_slope_cm_latest.csv
History: data/iv_term_slope_cm_history.json (for delta_slope_5d)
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

NEAR_DTE = 30
FAR_DTE = 90
OUT_PATH = "data/iv_term_slope_cm_latest.csv"
HIST_PATH = "data/iv_term_slope_cm_history.json"
RISK_FREE_RATE = 0.045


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


def atm_iv_for_expiry(tq, exp_str, price, dte=None):
    """Median ATM IV (±2% moneyness, IV>5%) for one expiration, or None."""
    try:
        chain = tq.option_chain(exp_str)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)
    except Exception:
        return None
    # int64 fix (same as alpha_01): volume/OI can be int64 with NaN/inf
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
    # yfinance frequently floors ATM IV at 0.0625 for every expiry, which
    # would flatten the whole curve to slope=0. When the yfinance value sits
    # at that floor, re-derive IV by Black-Scholes inversion of (bid+ask)/2
    # mids near ATM (same fallback as alpha_39); fall back to yfinance IV
    # when usable mids are absent (e.g. deep overnight quotes).
    if yf_iv <= 0.0626 and dte:
        T = dte / 365.0
        bs_ivs = []
        near = df[(moneyness >= 0.98) & (moneyness <= 1.02)]
        for _, row in near.iterrows():
            bid, ask = row.get("bid", 0), row.get("ask", 0)
            # Overnight bid/ask are often 0; fall back to lastPrice (alpha_39 pattern)
            px = float((bid + ask) / 2.0) if (bid > 0 and ask > 0 and ask >= bid) else float(row.get("lastPrice", 0) or 0)
            if px <= 0:
                continue
            iv = _bs_implied_vol(price, float(row["strike"]), T, px, is_call=True)
            # df above concatenates calls+puts without a type flag; use the
            # per-row contractType column yfinance provides when present.
            if "contractType" in row and str(row["contractType"]).lower() == "put":
                iv = _bs_implied_vol(price, float(row["strike"]), T, px, is_call=False)
            if iv is not None and not np.isnan(iv) and 0.03 < iv < 2.0:
                bs_ivs.append(iv)
        if len(bs_ivs) >= 2:
            return float(np.median(bs_ivs))
    return yf_iv


def interp_cm_iv(points, target_dte):
    """Interpolate IV at target DTE via total-variance linear interpolation.

    points: list of (dte, atm_iv). Returns IV at target_dte or None if the
    curve does not bracket (or nearly bracket) the target.
    """
    pts = sorted(points)
    if len(pts) < 2:
        return None
    dtes = np.array([p[0] for p in pts], dtype=float)
    ivs = np.array([p[1] for p in pts], dtype=float)
    total_var = ivs**2 * (dtes / 365.0)
    target_t = target_dte / 365.0
    # Require bracketing within a small tolerance; otherwise extrapolate
    # from the nearest segment only when target is within 15d of an endpoint.
    if target_dte < dtes.min() - 15 or target_dte > dtes.max() + 15:
        return None
    var_cm = float(np.interp(target_t, dtes / 365.0, total_var))
    if var_cm <= 0:
        return None
    return float(np.sqrt(var_cm / target_t))


def compute_term_slope(ticker_str):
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
        far = [x for x in expirations if x[0] >= FAR_DTE]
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
        iv30 = interp_cm_iv(points, NEAR_DTE)
        iv90 = interp_cm_iv(points, FAR_DTE)
        if iv30 is None or iv90 is None or iv30 <= 0 or iv90 <= 0:
            return None
        slope = float(np.log(iv90 / iv30))
        return {
            "ticker": ticker_str,
            "current_price": round(float(price), 2),
            "iv_30d_cm": round(iv30, 4),
            "iv_90d_cm": round(iv90, 4),
            "slope": round(slope, 4),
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


def delta_5d(history, ticker, current_slope):
    """Change vs the snapshot 5 entries ago (daily snapshots), if available."""
    series = history.get(ticker, [])
    if len(series) >= 5:
        return round(current_slope - float(series[-5]["slope"]), 4)
    return np.nan


def main():
    print(f"\n🔍 IV Term Slope (CM 30d/90d) — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    history = load_history()
    today = datetime.now().date().isoformat()

    results = []
    for t in FOCUS_TICKERS:
        r = compute_term_slope(t)
        if r:
            results.append(r)
            print(f"  {t}: IV30={r['iv_30d_cm']:.4f} IV90={r['iv_90d_cm']:.4f} "
                  f"slope={r['slope']:+.4f} (DTEs {r['dtes_used']})")
        else:
            print(f"  ⚠️ {t}: no usable curve")

    if not results:
        print("No data collected.")
        sys.exit(1)

    df = pd.DataFrame(results)
    # Cross-sectional rank: 1 = most backwardated (lowest slope)
    df["slope_rank"] = df["slope"].rank(method="min").astype(int)
    df["delta_slope_5d"] = [
        delta_5d(history, row.ticker, row.slope) for row in df.itertuples()
    ]
    df = df.sort_values("slope").reset_index(drop=True)
    print("\n" + df.to_string(index=False))
    print("\n💡 slope < 0 → backwardation (near-term stress); slope > 0 → contango.")

    # Persist history (dedupe by date, cap at 130 snapshots per ticker)
    for row in df.itertuples():
        series = [s for s in history.get(row.ticker, []) if s["date"] != today]
        series.append({"date": today, "slope": float(row.slope),
                       "iv_30d_cm": float(row.iv_30d_cm), "iv_90d_cm": float(row.iv_90d_cm)})
        history[row.ticker] = series[-130:]
    os.makedirs("data", exist_ok=True)
    with open(HIST_PATH, "w") as f:
        json.dump(history, f, indent=2)

    df.to_csv(OUT_PATH, index=False)
    print(f"\n✅ Saved to {OUT_PATH} and {HIST_PATH}")


if __name__ == "__main__":
    main()
