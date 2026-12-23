#!/usr/bin/env python3
"""Compute VRP (Variance Risk Premium) with GJR-GARCH(1,1) volatility forecast.

VRP = ATM_IV² − GJR_RV², where GJR_RV is the 30-day-ahead average variance
forecast from a GJR-GARCH(1,1) model fit to ~2 years of daily close-to-close
log returns per ticker.

GJR-GARCH(1,1): σ²_{t+1} = ω + α·ε_t² + γ·ε_t²·I[ε_t < 0] + β·σ²_t

The indicator term I[ε_t < 0] captures the leverage effect: negative shocks
increase future volatility more than positive shocks of the same magnitude.
This is the canonical asymmetry documented in equity markets (Black 1976,
Glosten-Jagannathan-Runkle 1993). Persistence = α + γ/2 + β (under symmetry).

Multi-step forecast:
E[σ²_{t+h}] = ω·(1−p^h)/(1−p) + p^h·σ²_t, p = α + γ/2 + β

Distinct from alpha_78 (symmetric GARCH(1,1)): GJR adds the γ asymmetric
response term, so the forecast responds more sharply after selloffs.

Persists daily history (data/vrp_gjr_garch_history.json, max 120 days) for
future ΔVRP IC work.

Focus tickers: AAPL, MSFT, GOOGL, AMZN, SPY, QQQ (cross-sectional).
Output → data/vrp_gjr_garch_latest.csv
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import warnings
warnings.filterwarnings("ignore")

import json
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from scipy.optimize import minimize

from common.universe import FOCUS_TICKERS

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Parameters
ATM_IV_DTE_MIN = 14
ATM_IV_DTE_MAX = 60
ATM_IV_DTE_TARGET = 30
IV_MONEYNESS_LOW = 0.98
IV_MONEYNESS_HIGH = 1.02
MIN_IV_ATM = 0.05
MIN_IV_RAW = 0.01
MAX_VOL = 3.0
HISTORY_DAYS = 730          # ~2 calendar years of daily prices
MIN_RETURNS = 400           # Minimum log returns needed for a stable GJR fit
HORIZON = 30                # Forecast horizon (trading days), avg variance
RV_ANNUALIZATION = 252


def compute_atm_iv(ticker_str):
    """ATM implied volatility from option chain, nearest expiry in 14-60 DTE."""
    try:
        tq = yf.Ticker(ticker_str)
        info = tq.info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if price is None or price <= 0:
            return None

        expirations = list(tq.options)
        now = datetime.now()
        valid_exps = []
        for e in expirations:
            try:
                d = datetime.strptime(e, "%Y-%m-%d").date()
                dte = (d - now.date()).days
                if ATM_IV_DTE_MIN <= dte <= ATM_IV_DTE_MAX:
                    valid_exps.append((d, dte))
            except ValueError:
                continue
        if not valid_exps:
            return None
        valid_exps.sort(key=lambda x: abs(x[1] - ATM_IV_DTE_TARGET))
        target_str = valid_exps[0][0].strftime("%Y-%m-%d")

        chain = tq.option_chain(target_str)
        df = pd.concat([chain.calls, chain.puts], ignore_index=True)
        # volume/OI arrive as numpy int64 with NaN; fillna+astype(int) for safe compare
        df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0).astype(int)
        df["openInterest"] = pd.to_numeric(df["openInterest"], errors="coerce").fillna(0).astype(int)

        df = df[
            ((df["volume"] > 10) | (df["openInterest"] > 100))
            & (df["impliedVolatility"].notna())
            & (df["impliedVolatility"] > MIN_IV_RAW)
            & (df["impliedVolatility"] < MAX_VOL)
            & (df["lastPrice"] > 0)
        ].copy()
        if len(df) < 10:
            return None

        moneyness = df["strike"] / price
        atm_candidates = df[
            (moneyness >= IV_MONEYNESS_LOW)
            & (moneyness <= IV_MONEYNESS_HIGH)
            & (df["impliedVolatility"] > MIN_IV_ATM)
        ]
        if len(atm_candidates) >= 3:
            atm_iv = float(atm_candidates["impliedVolatility"].median())
        else:
            valid_strikes = df[df["impliedVolatility"] > MIN_IV_ATM]
            if len(valid_strikes) == 0:
                return None
            atm_idx = (valid_strikes["strike"] - price).abs().idxmin()
            atm_iv = float(valid_strikes.loc[atm_idx, "impliedVolatility"])

        return {
            "ticker": ticker_str,
            "current_price": round(float(price), 2),
            "atm_iv": round(atm_iv, 4),
            "expiration": target_str,
        }
    except Exception as e:
        print(f"  ⚠️ {ticker_str}: {e}")
        return None


def fit_gjr_garch11(log_returns):
    """Fit GJR-GARCH(1,1) with constant mean via Gaussian MLE (Nelder-Mead)."""
    r = np.asarray(log_returns.values, dtype=float)
    n = len(r)
    if n < MIN_RETURNS:
        return None
    mu = float(r.mean())
    eps = r - mu
    e2 = eps ** 2
    neg = (eps < 0).astype(float)  # leverage indicator
    var0 = float(e2.mean())
    if var0 <= 0:
        return None

    def nll(params):
        omega, alpha, gamma, beta = params
        if omega <= 1e-12 or alpha < 0 or gamma < 0 or beta < 0:
            return 1e12
        pers = alpha + gamma / 2.0 + beta
        if pers >= 0.999:
            return 1e12
        sig2 = np.empty(n)
        sig2[0] = omega / (1.0 - pers)
        for t in range(1, n):
            sig2[t] = omega + alpha * e2[t - 1] + gamma * e2[t - 1] * neg[t - 1] + beta * sig2[t - 1]
        if np.any(sig2 <= 0):
            return 1e12
        return float(0.5 * np.sum(np.log(2 * np.pi * sig2) + e2 / sig2))

    x0 = [max(var0 * 0.02, 1e-10), 0.05, 0.05, 0.85]
    res = minimize(nll, x0, method="Nelder-Mead",
                   options={"maxiter": 5000, "xatol": 1e-8, "fatol": 1e-10})
    omega, alpha, gamma, beta = res.x
    pers = alpha + gamma / 2.0 + beta
    if omega <= 0 or alpha < 0 or gamma < 0 or beta < 0 or pers >= 0.999:
        return None
    sig2 = np.empty(n)
    sig2[0] = omega / (1.0 - pers)
    for t in range(1, n):
        sig2[t] = omega + alpha * e2[t - 1] + gamma * e2[t - 1] * neg[t - 1] + beta * sig2[t - 1]
    return {
        "omega": float(omega),
        "alpha": float(alpha),
        "gamma": float(gamma),
        "beta": float(beta),
        "persistence": float(pers),
        "sig2_last": float(sig2[-1]),
        "n_obs": int(n),
    }


def gjr_forecast_vol(fit, horizon=HORIZON):
    """30-trading-day average variance forecast → annualized vol."""
    pers = fit["persistence"]
    omega = fit["omega"]
    sig2_last = fit["sig2_last"]
    h = np.arange(1, horizon + 1, dtype=float)
    fut_var = omega * (1.0 - pers ** h) / (1.0 - pers) + (pers ** h) * sig2_last
    avg_daily_var = float(fut_var.mean())
    return float(np.sqrt(avg_daily_var * RV_ANNUALIZATION))


if __name__ == "__main__":
    print(f"\n🔍 VRP (IV² − GJR-GARCH_RV²) Alpha Signal — alpha_79_vrp_gjr_garch — "
          f"{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)
    print("Method: ATM IV (nearest 14-60 DTE expiry) vs 30-day GJR-GARCH(1,1) "
          "forecasted realized vol (leverage-effect asymmetric); cross-sectional "
          "over focus tickers.\n")

    results = []
    for t in FOCUS_TICKERS:
        print(f"Processing {t}...", end=" ")
        iv_res = compute_atm_iv(t)
        if iv_res is None:
            print("❌ ATM IV failed")
            continue

        try:
            tq = yf.Ticker(t)
            start = (datetime.now() - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%d")
            end = datetime.now().strftime("%Y-%m-%d")
            close = tq.history(start=start, end=end, auto_adjust=True)["Close"].dropna()
            if len(close) < MIN_RETURNS + 5:
                print(f"❌ insufficient history ({len(close)} rows)")
                continue
            log_ret = np.log(close / close.shift(1)).dropna()
        except Exception as e:
            print(f"❌ history fetch failed: {e}")
            continue

        fit = fit_gjr_garch11(log_ret)
        if fit is None:
            print("❌ GJR-GARCH fit failed")
            continue

        gjr_rv = gjr_forecast_vol(fit)
        iv = iv_res["atm_iv"]
        vrp = iv ** 2 - gjr_rv ** 2
        vrp_ratio = vrp / (gjr_rv ** 2)

        results.append({
            "ticker": t,
            "current_price": iv_res["current_price"],
            "atm_iv": iv,
            "expiration": iv_res["expiration"],
            "gjr_omega": round(fit["omega"], 10),
            "gjr_alpha": round(fit["alpha"], 4),
            "gjr_gamma": round(fit["gamma"], 4),
            "gjr_beta": round(fit["beta"], 4),
            "gjr_persistence": round(fit["persistence"], 4),
            "gjr_n_obs": fit["n_obs"],
            "gjr_rv_forecast": round(gjr_rv, 4),
            "vrp": round(vrp, 6),
            "vrp_ratio": round(vrp_ratio, 6),
        })
        print(f"✓ IV={iv:.4f}, GJR_RV={gjr_rv:.4f}, VRP={vrp:+.6f}, "
              f"(γ={fit['gamma']:.4f}, α+γ/2+β={fit['persistence']:.4f})")

    if not results:
        print("No data collected.")
        sys.exit(1)

    df = pd.DataFrame(results)
    df["vrp_rank"] = df["vrp"].rank(ascending=True, method="min").astype(int)
    df = df.sort_values("vrp_rank")

    os.makedirs(os.path.join(REPO_ROOT, "data"), exist_ok=True)
    path = os.path.join(REPO_ROOT, "data", "vrp_gjr_garch_latest.csv")
    df.to_csv(path, index=False)
    print(f"\n✅ Saved to {path} ({len(df)} tickers)")

    # Persist daily history for ΔVRP work (max 120 days)
    hist_path = os.path.join(REPO_ROOT, "data", "vrp_gjr_garch_history.json")
    today = datetime.now().strftime("%Y-%m-%d")
    history = {}
    if os.path.exists(hist_path):
        try:
            with open(hist_path) as f:
                history = json.load(f)
        except Exception:
            history = {}
    history[today] = {
        row["ticker"]: {
            "atm_iv": row["atm_iv"],
            "gjr_rv_forecast": row["gjr_rv_forecast"],
            "vrp": row["vrp"],
            "vrp_ratio": row["vrp_ratio"],
            "vrp_rank": int(row["vrp_rank"]),
        } for _, row in df.iterrows()
    }
    if len(history) > 120:
        history = dict(sorted(history.items())[-120:])
    with open(hist_path, "w") as f:
        json.dump(history, f, indent=2)

    print("\n📊 Summary (rank 1 = lowest VRP = cheapest vol vs GJR forecast):")
    print(f"   Highest VRP: {df.iloc[-1]['ticker']} ({df.iloc[-1]['vrp']:+.6f})")
    print(f"   Lowest VRP:  {df.iloc[0]['ticker']} ({df.iloc[0]['vrp']:+.6f})")
    print("\n   VRP > 0 → IV rich vs GJR forecast (short-vol bias)")
    print("   VRP < 0 → IV cheap vs GJR forecast (long-vol bias)")
    print("   γ > 0 → leverage effect present (negative shocks → more future vol)\n")
