"""Trip chains from observed segments + reliability calibration.

A *chain* = consecutive observed segments of one bus (it left stop A and next reached stop B,
then left B ...). Chains of 5–30 stops are real bus trips with known actual times.

Calibration (training days only): ratio = actual / predicted ride time. Its quantiles by time
of day turn a point estimate into a range ("usually 52–67 min; on 9 of 10 days ≤ 67 min").
The held-out validation then checks the coverage honestly.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

BUCKETS = [(0, 6, "night"), (6, 10, "am_peak"), (10, 16, "midday"), (16, 20, "pm_peak"), (20, 24, "evening")]
QS = [0.1, 0.25, 0.5, 0.75, 0.85, 0.9]


def bucket_of(hour: int) -> str:
    for a, b, n in BUCKETS:
        if a <= hour < b:
            return n
    return "night"


def build_chains(seg: pd.DataFrame, max_samples: int, rng=None):
    rng = rng or np.random.default_rng(42)
    seg = seg.sort_values(["v", "dep_a"]).reset_index(drop=True)
    v = seg.v.to_numpy()
    link = np.r_[False, (v[1:] == v[:-1]) & (seg.ca.to_numpy()[1:] == seg.cb.to_numpy()[:-1])
                 & (np.abs(seg.dep_a.to_numpy()[1:] - seg.dep_b.to_numpy()[:-1]) < 1)]
    bounds = np.r_[np.nonzero(~link)[0], len(seg)]
    windows = []
    for s, e in zip(bounds[:-1], bounds[1:]):
        k = s
        while e - k >= 5:
            L = min(int(rng.integers(5, 31)), e - k)
            windows.append((k, k + L))
            k += L
    if len(windows) > max_samples:
        idx = rng.choice(len(windows), max_samples, replace=False)
        windows = [windows[i] for i in sorted(idx)]
    return seg, windows


RF_LENGTHS = (5, 10, 15, 20, 25, 30)     # ride lengths (stops) sampled from every boarding position


def route_factor_key(r, a, dt, h, ncl):
    return ((np.asarray(r, np.int64) * ncl + a) * 3 + dt) * 24 + h


def fit_route_factor(tt, days, out: Path | None = None) -> dict:
    """U3 experiment (BUSPULSE_ROUTE_FACTOR): route x boarding stop x daytype x hour correction.

    From every observed position of every training-day bus run, rides of RF_LENGTHS stops on one route are
    cut; log(real / stretch-sum) is clipped and averaged per (route, boarding stop, daytype, hour) and shrunk
    to 0 with n/(n+K). Vectorised: each stretch is predicted at its own observed hour (no clock advance).
    """
    ncl = tt.ncl
    pk = tt.g["pairs"][:, 0].astype(np.int64) * ncl + tt.g["pairs"][:, 1]
    po = np.argsort(pk)
    pks = pk[po]
    acc = []
    for day in days:
        f = config.SEG_DIR / f"seg_{config.day_name(day)}.parquet"
        if not f.exists():
            continue
        seg = pd.read_parquet(f, columns=["v", "r", "ca", "cb", "dep_a", "arr_b", "dep_b", "dt", "h"])
        seg = seg.sort_values(["v", "dep_a"]).reset_index(drop=True)
        v, r = seg.v.to_numpy(), seg.r.to_numpy(np.int64)
        ca, cb = seg.ca.to_numpy(np.int64), seg.cb.to_numpy(np.int64)
        link = np.r_[False, (v[1:] == v[:-1]) & (ca[1:] == cb[:-1])
                     & (np.abs(seg.dep_a.to_numpy()[1:] - seg.dep_b.to_numpy()[:-1]) < 1) & (r[1:] == r[:-1])]
        blk = np.cumsum(~link)
        k = ca * ncl + cb
        j = np.clip(np.searchsorted(pks, k), 0, len(pks) - 1)
        pi = np.where(pks[j] == k, po[j], -1)
        dt = int(seg.dt.iloc[0])
        h = seg.h.to_numpy(np.int64) % 24
        ok = pi >= 0
        run = np.where(ok, tt.RUN[np.maximum(pi, 0), dt, h], 0.0)
        dw = np.where(ok, tt.DWELL[np.maximum(pi, 0), dt, h], 0.0)
        C = np.r_[0.0, np.cumsum(run + dw)]
        B = np.r_[0, np.cumsum(~ok)]
        dep_a, arr_b = seg.dep_a.to_numpy(), seg.arr_b.to_numpy()
        n = len(seg)
        dk, dl = [], []
        for L in RF_LENGTHS:
            s = np.arange(n - L + 1)
            e = s + L - 1
            good = (blk[e] == blk[s]) & (B[e + 1] == B[s])
            s, e = s[good], e[good]
            act = arr_b[e] - dep_a[s]
            pred = C[e + 1] - C[s] - dw[e]
            m = (act > 60) & (pred > 0) & (act < 2.5 * pred)
            s, lr = s[m], np.clip(np.log(act[m] / pred[m]), -0.7, 0.9)
            dk.append(route_factor_key(r[s], ca[s], dt, h[s], ncl))
            dl.append(lr)
        u, inv = np.unique(np.concatenate(dk), return_inverse=True)
        acc.append((u, np.bincount(inv, np.concatenate(dl)), np.bincount(inv).astype(float)))
    keys, inv = np.unique(np.concatenate([x[0] for x in acc]), return_inverse=True)
    s = np.bincount(inv, np.concatenate([x[1] for x in acc]))
    c = np.bincount(inv, np.concatenate([x[2] for x in acc]))
    keep = c >= 3
    keys, s, c = keys[keep], s[keep], c[keep]
    lf = (s / c) * c / (c + config.ROUTE_FACTOR_K)          # shrunk mean log ratio
    o = np.argsort(keys)
    res = {"keys": keys[o], "lf": lf[o].astype(np.float32)}
    np.savez_compressed(out or (config.MODEL_DIR / "route_factor.npz"), **res)
    return {"cells": int(len(keys)), "obs": int(c.sum()), "mean_factor": float(np.exp(res["lf"]).mean())}


def load_route_factor(model_dir: Path | None = None):
    """(keys, log factors) sorted arrays, or None when BUSPULSE_ROUTE_FACTOR is off / the table is missing."""
    f = (model_dir or config.MODEL_DIR) / "route_factor.npz"
    if not config.ROUTE_FACTOR or not f.exists():
        return None
    with np.load(f) as z:
        return z["keys"], z["lf"]


def chain_predictions(tt, days, max_per_day=4000):
    """Yield dicts with actual and model-predicted time for chains on the given days."""
    rows = []
    for day in days:
        f = config.SEG_DIR / f"seg_{config.day_name(day)}.parquet"
        if not f.exists():
            continue
        seg, wins = build_chains(pd.read_parquet(f), max_per_day)
        pis = np.array([tt.pair(a, b) for a, b in zip(seg.ca.to_numpy(), seg.cb.to_numpy())])
        dep_a, arr_b = seg.dep_a.to_numpy(), seg.arr_b.to_numpy()
        dt = int(seg.dt.iloc[0])
        for s, e in wins:
            p = pis[s:e]
            if (p < 0).any():
                continue
            t0 = (dep_a[s] + config.IST_OFFSET_S) % 86400
            rows.append({"day": day, "dt": dt, "hour": int(t0 // 3600), "s": s, "e": e,
                         "actual": float(arr_b[e - 1] - dep_a[s]), "pred": tt.chain_time(p, dt, t0)})
    return pd.DataFrame(rows)


def calibrate(tt, days) -> dict:
    df = chain_predictions(tt, days, 3000)
    df = df[(df.actual > 60) & (df.pred > 0)]
    df["ratio"] = df.actual / df.pred
    df["b"] = df.hour.map(bucket_of)
    out = {"days": list(days), "n": int(len(df)), "quantiles": QS, "by_bucket": {}}
    allq = df.ratio.quantile(QS).round(3).tolist() if len(df) else [0.8, 0.9, 1, 1.1, 1.2, 1.3]
    out["all"] = allq
    for _, _, name in BUCKETS:
        x = df[df.b == name].ratio
        out["by_bucket"][name] = x.quantile(QS).round(3).tolist() if len(x) >= 50 else allq
    with open(config.MODEL_DIR / "calibration.json", "w") as f:
        json.dump(out, f, indent=1)
    return out


N_BINS = [5, 6, 7, 8, 10, 13, 17]          # lower edges of chain-length bins (stretches); last is open


def n_bin(n: int) -> int:
    return max(0, int(np.searchsorted(N_BINS, n, side="right")) - 1)


def fit_bias(tt, days, max_per_day=30000) -> dict:
    """Multiplicative correction actual/predicted, fitted for lowest MAPE on training-day chains:
    first per chain-length bin, then per (day type, time-of-day bucket) on what is left, shrunk to 1."""
    was, tt.bias = getattr(tt, "bias", None), None
    df = chain_predictions(tt, days, max_per_day)
    tt.bias = was
    df = df[(df.actual > 60) & (df.pred > 0)].copy()
    df["nb"] = (df.e - df.s).map(n_bin)
    df["b"] = df.hour.map(bucket_of)
    cs = np.arange(0.90, 1.15, 0.0025)

    def best(a, p):
        r = a / p
        return float(cs[int(np.argmin([np.abs(c / r - 1).mean() for c in cs]))])

    out = {"days": list(days), "n": int(len(df)), "n_bins": N_BINS, "by_n": [], "by_dt_bucket": {}}
    for k in range(len(N_BINS)):
        x = df[df.nb == k]
        out["by_n"].append(round(best(x.actual.to_numpy(), x.pred.to_numpy()), 4) if len(x) >= 200 else 1.0)
    df["p2"] = df.pred * df.nb.map(lambda k: out["by_n"][k])
    for (dt, b), x in df.groupby(["dt", "b"]):
        w = len(x) / (len(x) + 2000)
        out["by_dt_bucket"][f"{dt}_{b}"] = round(w * best(x.actual.to_numpy(), x.p2.to_numpy()) + (1 - w), 4)
    with open(config.MODEL_DIR / "bias_calib.json", "w") as f:
        json.dump(out, f, indent=1)
    return out


def load_bias() -> dict | None:
    f = config.MODEL_DIR / "bias_calib.json"
    return json.loads(f.read_text()) if config.BIAS_CALIB and f.exists() else None


def load_calibration() -> dict | None:
    f = config.MODEL_DIR / "calibration.json"
    return json.loads(f.read_text()) if f.exists() else None
