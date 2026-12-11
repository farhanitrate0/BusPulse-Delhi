"""U6 experiment (BUSPULSE_PAIR_HIST=1): whole-ride history per (route, board stop, alight stop, daytype, hour).

A ride from A to B on route r is predicted as  w * H + (1 - w) * model,  w = n / (n + K), where H is the typical
real door-to-door ride time (departure at A -> arrival at B) of that route's buses on training days in that
daytype x hour cell and n its ride count. H is the ride-count-weighted geometric mean of per-day medians, so days
merge in O(cells) memory. To stay within the server's memory only stop clusters served by >= BUSY_MIN patterns
(major stops: where people board and transfer) are kept as A / B, rides of at most LMAX visits, cells with >= MIN_N
rides. Stored as sorted int64 keys + uint16 seconds + uint8 counts (11 bytes per cell) in model/pair_hist.*.npy,
memory-mapped when served (optionally capped to the best-observed cells with BUSPULSE_PAIR_HIST_MAX_MB).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

import config

LMAX = 20          # max visits between board and alight (longer rides keep the model: no gain there)
BH = 2             # hours per time bucket


def busy_clusters(g: dict) -> np.ndarray:
    npat = np.zeros(len(g["cl_lat"]), dtype=np.int32)
    for p in g["patterns"]:
        npat[np.unique(np.asarray(p["cl"], dtype=np.int64))] += 1
    return npat >= config.PAIR_HIST_BUSY


def cell_key(r, a, b, dt, h, ncl):
    return (((np.asarray(r, np.int64) * ncl + a) * ncl + b) * 3 + dt) * 24 + h


def day_cells(day: int, busy: np.ndarray, ncl: int):
    """(keys, per-day median ride s, ride count) of one day's visits."""
    d = pd.read_parquet(config.SEG_DIR / f"visits_{config.day_name(day)}.parquet",
                        columns=["v", "r", "c", "arr", "dep", "gs", "ge", "dt"]).sort_values(["v", "arr"])
    v = pd.factorize(d.v)[0]
    r, c = d.r.to_numpy(np.int64), d.c.to_numpy(np.int64)
    arr, dep = d.arr.to_numpy(), d.dep.to_numpy()
    gs, ge = d["gs"].to_numpy(), d["ge"].to_numpy()
    dt = int(d.dt.iloc[0])
    h = ((dep + config.IST_OFFSET_S) % 86400 // (3600 * BH)).astype(np.int64)
    blk = np.cumsum(np.r_[True, (v[1:] != v[:-1]) | (r[1:] != r[:-1])])
    bz = busy[c]
    n = len(v)
    ks, ds = [], []
    for L in range(1, LMAX + 1):
        i = np.nonzero(bz[:n - L])[0]
        j = i + L
        ok = bz[c[j]] & (blk[j] == blk[i]) & (gs[j] == ge[i]) & (c[j] != c[i])
        i, j = i[ok], j[ok]
        du = arr[j] - dep[i]
        ok = (du > 30) & (du < 10800)
        i, j = i[ok], j[ok]
        ks.append(cell_key(r[i], c[i], c[j], dt, h[i], ncl))
        ds.append(du[ok].astype(np.float32))
    k, du = np.concatenate(ks), np.concatenate(ds)
    del ks, ds
    o = np.lexsort((du, k))
    k, du = k[o], du[o]
    st = np.r_[0, np.nonzero(k[1:] != k[:-1])[0] + 1]
    cnt = np.diff(np.r_[st, len(k)])
    med = 0.5 * (du[st + (cnt - 1) // 2] + du[st + cnt // 2])
    return k[st], med, cnt


def save(res: dict, d: Path):
    """Uncompressed .npy per array (memory-mappable), next to the other model tables."""
    for k, a in res.items():
        np.save(d / f"pair_hist.{k}.npy", a)


def cap_order(K, N):
    """Sorted index of the cells kept: all, or the best-observed ones that fit PAIR_HIST_MAX_MB (11 B / cell)."""
    keep = int(config.PAIR_HIST_MAX_MB * 1e6 / 11)
    idx = np.arange(len(K)) if keep <= 0 or len(K) <= keep else np.argsort(-N, kind="stable")[:keep]
    return idx[np.argsort(K[idx])]


def build(days, g: dict, out: Path | None = None, log=print) -> dict:
    ncl = len(g["cl_lat"])
    busy = busy_clusters(g)
    days = [d for d in days if (config.SEG_DIR / f"visits_{config.day_name(d)}.parquet").exists()]
    dts = {d: config.daytype_of(f"{config.YEAR}-{config.MONTH:02d}-{d:02d}") for d in days}
    parts = []
    for dt in sorted(set(dts.values())):           # daytype is part of the key: merge one daytype at a time
        K = np.zeros(0, np.int64)
        S = np.zeros(0, np.float32)
        N = np.zeros(0, np.float32)
        for day in [d for d in days if dts[d] == dt]:
            k, med, cnt = day_cells(day, busy, ncl)
            K, inv = np.unique(np.r_[K, k], return_inverse=True)
            S = np.bincount(inv, np.r_[S, np.log(med) * cnt], len(K)).astype(np.float32)
            N = np.bincount(inv, np.r_[N, cnt], len(K)).astype(np.float32)
            del k, med, cnt, inv
            log(f"  pair history day {day} (dt {dt}): {len(K):,} cells")
        log("  dt %d: cells with >= 3/5/10/20 rides: %s" % (dt, [int((N >= m).sum()) for m in (3, 5, 10, 20)]))
        keep = N >= config.PAIR_HIST_MIN_N
        parts.append((K[keep], S[keep] / N[keep], N[keep]))
        del K, S, N
    K = np.concatenate([p[0] for p in parts])
    N = np.concatenate([p[2] for p in parts])
    o = cap_order(K, N)
    res = {"keys": K[o], "sec": np.minimum(np.exp(np.concatenate([p[1] for p in parts])[o]), 65535).round()
           .astype(np.uint16), "n": np.minimum(N[o], 255).astype(np.uint8)}
    save(res, out or config.MODEL_DIR)
    mb = sum(a.nbytes for a in res.values()) / 1e6
    return {"cells": int(len(K)), "busy_clusters": int(busy.sum()), "mem_MB": round(mb, 1)}


class PairHist:
    def __init__(self, keys, sec, n, ncl: int):
        self.keys, self.sec, self.n, self.ncl = keys, sec, n, ncl

    @classmethod
    def load(cls, model_dir: Path, ncl: int):
        """None unless BUSPULSE_PAIR_HIST=1 and model/pair_hist.keys.npy exists. Memory-mapped: lookups touch a
        few pages (binary search), so even a several-hundred-MB table costs little resident memory."""
        f = model_dir / "pair_hist.keys.npy"
        if not config.PAIR_HIST or not f.exists():
            return None
        z = {k: np.load(model_dir / f"pair_hist.{k}.npy", mmap_mode="r") for k in ("keys", "sec", "n")}
        return cls(z["keys"], z["sec"], z["n"], ncl)

    def lookup(self, r: int, a: int, b: int, dt: int, t: float):
        """(typical ride s, n rides) or None."""
        if r is None or r < 0:
            return None
        k = int(cell_key(int(r), int(a), int(b), int(dt), int(t // 3600) % 24 // BH, self.ncl))
        i = int(np.searchsorted(self.keys, k))
        if i < len(self.keys) and self.keys[i] == k:
            return float(self.sec[i]), float(self.n[i])
        return None

    def blend(self, model_s: float, r: int, a: int, b: int, dt: int, t: float) -> float:
        x = self.lookup(r, a, b, dt, t)
        if x is None:
            return model_s
        w = x[1] / (x[1] + config.PAIR_HIST_K)
        return w * x[0] + (1 - w) * model_s


