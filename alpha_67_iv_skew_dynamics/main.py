#!/usr/bin/env python3
"""Compute IV Skew Dynamics for the 6 focus tickers.

Signal = 5-day change in constant-maturity put-call skew.

For each ticker we estimate, at a fixed ~30-day constant maturity, the
fixed-moneyness put-call skew

    skew_30 = IV_put(0.95*S) - IV_call(1.05*S)

Wing IVs are interpolated across strikes in log-moneyness at each expiry,
converted to total variance, interpolated to exactly 30 DTE, and converted
back (same constant-maturity discipline as alpha_66). The headline signal
is the *dynamics*: delta_skew_5d = skew today minus skew 5 snapshots ago
from persisted daily history, cross-sectionally ranked over the 6 focus
tickers (AAPL, MSFT, GOOGL, AMZN, SPY, QQQ).

Hypothesis (fear-unwind / skew mean-reversion): put skew spikes when hedge
demand surges. If that fear is transient, skew *falls* over the following
days as the stress premium unwinds, and names with the fastest-falling skew
outperform over the next 5 trading days. Expected sign: IC(delta_skew_5d,
5d fwd return) < 0. The skew level is reported alongside (high level =
acute hedge demand) but the change is the primary signal.

Distinct from alpha_54 (nearest-expiry fixed-moneyness skew level + 5d
change, no CM interpolation, no BS fallback), alpha_56 (near/far 25-delta
skew change), and alpha_62 (OLS smile-slope change): here the tenor is
fixed at exactly 30d CM for every name, wings come from smile interpolation
rather than nearest-strike picks, and floored yfinance IVs are replaced by
Black-Scholes inversion of traded mids (alpha_66/alpha_39 pattern), which
matters on overnight runs where yfinance pins IV at 0.0625.

Output:  data/iv_skew_dyn67_latest.csv
History: data/iv_skew_dyn67_history.json (for delta_skew_1d/5d)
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

TARGET_DTE = 30
PUT_MONEYNESS = 0.95
CALL_MONEYNESS = 1.05
OUT_PATH = "data/iv_skew_dyn67_latest.csv"
HIST_PATH = "data/iv_skew_dyn67_history.json"
RISK_FREE_RATE = 0.045
IV_FLOOR = 0.0626  # yfinance pins overnight IVs at 0.0625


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
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _bs_price(mid, S, K, T, is_call) < mid_price:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-6:
            break
    return float(0.5 * (lo + hi))


def _side_frame(chain_side, price, T, is_put):
    """Effective-IV frame for one side (calls or puts) of one expiry.

    Returns DataFrame with strike / eff_iv for liquid contracts. yfinance IV
    is used when it is off its 0.0625 floor; otherwise IV is re-derived by
    BS inversion of (bid+ask)/2 mids, falling back to lastPrice overnight.
    """
    df = chain_side.copy()
    # int64 fix (same as alpha_01): volume/OI can be int64 with NaN/inf
    for col in ("volume", "openInterest"):
        if col in df.columns:
            df[col] = df[col].fillna(0).replace([np.inf, -np.inf], 0).astype(int)
    df = df[
        ((df["volume"] > 10) | (df["openInterest"] > 100))
        & (df["strike"] > 0)
        & (df["strike"] / price >= 0.75)
        & (df["strike"] / price <= 1.30)
    ].copy()
    if df.empty:
        return df

    eff = []
    for _, row in df.iterrows():
        yv = row.get("impliedVolatility")
        yv = float(yv) if yv is not None and pd.notna(yv) else np.nan
        if pd.notna(yv) and IV_FLOOR < yv < 3.0:
            eff.append(yv)
            continue
        bid = float(row.get("bid", 0) or 0)
        ask = float(row.get("ask", 0) or 0)
        if bid > 0 and ask > 0 and ask >= bid:
            px = (bid + ask) / 2.0
        else:
            px = float(row.get("lastPrice", 0) or 0)
        iv = np.nan
        if px > 0:
            got = _bs_implied_vol(price, float(row["strike"]), T, px, is_call=not is_put)
            if got is not None and pd.notna(got) and 0.01 < got < 3.0:
                iv = got
        eff.append(iv if pd.notna(iv) else yv)
    df["eff_iv"] = eff
    df = df[df["eff_iv"].notna() & (df["eff_iv"] > 0.01) & (df["eff_iv"] < 3.0)]
    return df


def _wing_iv(side_df, price, target_moneyness):
    """Interpolate IV at target moneyness in log-moneyness space."""
    if side_df is None or len(side_df) < 4:
        return None
    lm = np.log(side_df["strike"].to_numpy(dtype=float) / price)
    ivs = side_df["eff_iv"].to_numpy(dtype=float)
    order = np.argsort(lm)
    lm, ivs = lm[order], ivs[order]
    # Collapse duplicate strikes (median IV), keep arrays sorted/unique.
    uniq, inv = np.unique(lm, return_inverse=True)
    if len(uniq) < 4:
        return None
    med = pd.Series(ivs).groupby(inv).median().to_numpy()
    tgt = math.log(target_moneyness)
    if tgt < uniq.min() - 0.02 or tgt > uniq.max() + 0.02:
        return None
    return float(np.interp(tgt, uniq, med))


def _cm_iv(points, target_dte):
    """Constant-maturity IV via total-variance interpolation (alpha_66)."""
    pts = sorted(points)
    if len(pts) < 2:
        return None
    dtes = np.array([p[0] for p in pts], dtype=float)
    ivs = np.array([p[1] for p in pts], dtype=float)
    if target_dte < dtes.min() - 15 or target_dte > dtes.max() + 15:
        return None
    total_var = ivs**2 * (dtes / 365.0)
    target_t = target_dte / 365.0
    var_cm = float(np.interp(target_t, dtes / 365.0, total_var))
    if var_cm <= 0:
        return None
    return float(np.sqrt(var_cm / target_t))


def _expiry_wings(tq, exp_str, price, dte):
    """(put_iv@95%, call_iv@105%) for one expiry, or (None, None)."""
    try:
        chain = tq.option_chain(exp_str)
    except Exception:
        return None, None
    T = max(dte, 1) / 365.0
    puts = _side_frame(chain.puts, price, T, is_put=True)
    calls = _side_frame(chain.calls, price, T, is_put=False)
    put_iv = _wing_iv(puts, price, PUT_MONEYNESS)
    call_iv = _wing_iv(calls, price, CALL_MONEYNESS)
    return put_iv, call_iv


def compute_skew_dynamics(ticker_str):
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
        # Nearest 6 expiries, plus the first expiry >= TARGET_DTE to bracket 30d.
        chosen = expirations[:6]
        far = [x for x in expirations if x[0] >= TARGET_DTE]
        if far and far[0] not in chosen:
            chosen.append(far[0])

        put_points, call_points = [], []
        nearest = None  # (abs(dte-30), put_iv, call_iv, dte)
        for dte, exp_str in chosen:
            put_iv, call_iv = _expiry_wings(tq, exp_str, price, dte)
            if put_iv is not None and call_iv is not None:
                put_points.append((dte, put_iv))
                call_points.append((dte, call_iv))
                dist = abs(dte - TARGET_DTE)
                if nearest is None or dist < nearest[0]:
                    nearest = (dist, put_iv, call_iv, dte)
        if nearest is None:
            return None

        put_cm = _cm_iv(put_points, TARGET_DTE)
        call_cm = _cm_iv(call_points, TARGET_DTE)
        if put_cm is not None and call_cm is not None:
            method = "cm30"
        else:
            put_cm, call_cm = nearest[1], nearest[2]
            method = f"nearest_dte{nearest[3]}"
        skew = float(put_cm - call_cm)
        return {
            "ticker": ticker_str,
            "current_price": round(float(price), 2),
            "put_iv_cm": round(float(put_cm), 4),
            "call_iv_cm": round(float(call_cm), 4),
            "skew_30d_cm": round(skew, 4),
            "n_expiries": len(put_points),
            "method": method,
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {type(e).__name__}: {e}")
        return None


def load_history():
    if os.path.exists(HIST_PATH):
        try:
            with open(HIST_PATH) as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def skew_change(history, ticker, current_skew, steps_ago):
    """Change vs the snapshot `steps_ago` entries back (daily snapshots)."""
    series = history.get(ticker, [])
    if len(series) >= steps_ago and steps_ago >= 1:
        return round(current_skew - float(series[-steps_ago]["skew"]), 4)
    return np.nan


def main():
    print(f"\n🔍 IV Skew Dynamics (CM 30d, Δskew 5d) — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    history = load_history()
    today = datetime.now().date().isoformat()

    results = []
    for t in FOCUS_TICKERS:
        r = compute_skew_dynamics(t)
        if r:
            results.append(r)
            print(f"  {t}: skew={r['skew_30d_cm']:+.4f} "
                  f"(put {r['put_iv_cm']:.4f} - call {r['call_iv_cm']:.4f}, "
                  f"{r['method']}, n_exp={r['n_expiries']})")
        else:
            print(f"  ⚠️ {t}: no usable wings")

    if not results:
        print("No data collected.")
        sys.exit(1)

    df = pd.DataFrame(results)
    df["delta_skew_1d"] = [skew_change(history, row.ticker, row.skew_30d_cm, 1) for row in df.itertuples()]
    df["delta_skew_5d"] = [skew_change(history, row.ticker, row.skew_30d_cm, 5) for row in df.itertuples()]
    df["skew_level_rank"] = df["skew_30d_cm"].rank(method="min").astype(int)
    df["delta_skew_5d_rank"] = df["delta_skew_5d"].rank(method="min")  # float: NaN until history exists
    df = df.sort_values("delta_skew_5d").reset_index(drop=True)
    print("\n" + df.to_string(index=False))
    print("\n💡 skew > 0 → put premium (fear). Δskew_5d < 0 → fear falling (unwind).")

    # Persist history (dedupe by date, cap at 130 snapshots per ticker)
    for row in df.itertuples():
        series = [s for s in history.get(row.ticker, []) if s["date"] != today]
        series.append({"date": today, "skew": float(row.skew_30d_cm),
                       "put_iv_cm": float(row.put_iv_cm), "call_iv_cm": float(row.call_iv_cm)})
        history[row.ticker] = series[-130:]
    os.makedirs("data", exist_ok=True)
    with open(HIST_PATH, "w") as f:
        json.dump(history, f, indent=2)

    df.to_csv(OUT_PATH, index=False)
    print(f"\n✅ Saved to {OUT_PATH} and {HIST_PATH}")


if __name__ == "__main__":
    main()
