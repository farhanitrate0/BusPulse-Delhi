"""U4 experiments (all behind env flags, default off): 30-min slots, weekday x hour factor, rain factor.

  slot30_arrays   RUN/DWELL per stretch x daytype x half-hour (BUSPULSE_SLOT30): the hourly table interpolated at
                  the slot centre (0.75 own hour + 0.25 neighbouring hour), optionally blended with the stretch's own
                  half-hour winsorised mean (model/seg_half.parquet) with weight n/(n+K)
  fit_u4          from training-day chains: mean log(real / model) per (day, hour); weekday x hour factor relative to
                  all weekdays (dry hours only), rain-bin x time-of-day factor relative to dry hours of the same
                  daytype x hour; written to model/u4_factors.json
  rain_bin        0 dry / 1 light / 2 heavy from the Open-Meteo hourly file (observed weather for past days; the
                  live system would use the current-hour observation / nowcast)
"""
from __future__ import annotations

import datetime as _dt
import json
import sys
from array import array
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

RAIN_LIGHT, RAIN_HEAVY = 0.2, 2.5          # mm in the current hour
PREV_LIGHT, PREV_HEAVY = 1.0, 7.5          # mm in the previous 3 hours
_W: dict | None = None
_BIN: dict = {}


def _weather() -> dict:
    global _W
    if _W is None:
        _W = {}
        if config.WEATHER_JSON.exists():
            h = json.loads(config.WEATHER_JSON.read_text())["hourly"]
            _W = {t: float(p or 0.0) for t, p in zip(h["time"], h["precipitation"])}
    return _W


def rain_bin(date: str, hour: int) -> int:
    k = (date, hour)
    if k in _BIN:
        return _BIN[k]
    w = _weather()
    t = _dt.datetime.fromisoformat(f"{date}T{hour:02d}:00")
    cur = w.get(t.strftime("%Y-%m-%dT%H:00"), 0.0)
    prev = sum(w.get((t - _dt.timedelta(hours=j)).strftime("%Y-%m-%dT%H:00"), 0.0) for j in (1, 2, 3))
    b = 2 if (cur >= RAIN_HEAVY or prev >= PREV_HEAVY) else 1 if (cur >= RAIN_LIGHT or prev >= PREV_LIGHT) else 0
    _BIN[k] = b
    return b


def date_of(day: int) -> str:
    return f"{config.YEAR:04d}-{config.MONTH:02d}-{int(day):02d}"


def _typed(code, a):
    x = array(code)
    x.frombytes(np.ascontiguousarray(a).tobytes())
    return x


def slot30_arrays(tt, model_dir: Path, mode: str, k: float):
    """(run_l, dwell_l): [dt][slot] -> array over pairs, 48 half-hour slots."""
    out = []
    for A, col, ncol in ((tt.RUN, "run_mean", "n"), (tt.DWELL, "dwell_mean", "n_dwell")):
        A = A.astype(np.float32)
        S = np.empty(A.shape[:2] + (48,), np.float32)
        S[:, :, 0::2] = 0.75 * A + 0.25 * np.roll(A, 1, axis=2)
        S[:, :, 1::2] = 0.75 * A + 0.25 * np.roll(A, -1, axis=2)
        f = model_dir / "seg_half.parquet"
        if mode != "interp" and f.exists():
            sh = pd.read_parquet(f, columns=["ca", "cb", "dt", "q", ncol, col])
            sh = sh[sh[col].notna()]
            i = np.array([tt.pair(a, b) for a, b in zip(sh.ca.to_numpy(), sh.cb.to_numpy())])
            ok = i >= 0
            i, d, q = i[ok], sh.dt.to_numpy()[ok], sh.q.to_numpy()[ok]
            n = sh[ncol].to_numpy(float)[ok]
            w = (n / (n + k)).astype(np.float32)
            S[i, d, q] = w * sh[col].to_numpy(np.float32)[ok] + (1 - w) * S[i, d, q]
        out.append([[_typed("f", S[:, d, s]) for s in range(48)] for d in range(3)])
    return out[0], out[1]


def fit_u4(tt, days, out: Path | None = None) -> dict:
    """Mean log(real/model) of training-day chains (5..30 stops, each stretch at its observed hour) per (day, hour)."""
    from app.calibration import RF_LENGTHS, bucket_of
    ncl = tt.ncl
    pk = tt.g["pairs"][:, 0].astype(np.int64) * ncl + tt.g["pairs"][:, 1]
    po = np.argsort(pk)
    pks = pk[po]
    cells = []                                   # day, dt, weekday, hour, sum lr, n
    for day in days:
        f = config.SEG_DIR / f"seg_{config.day_name(day)}.parquet"
        if not f.exists():
            continue
        seg = pd.read_parquet(f, columns=["v", "ca", "cb", "dep_a", "arr_b", "dep_b", "dt", "h"])
        seg = seg.sort_values(["v", "dep_a"]).reset_index(drop=True)
        v = seg.v.to_numpy()
        ca, cb = seg.ca.to_numpy(np.int64), seg.cb.to_numpy(np.int64)
        link = np.r_[False, (v[1:] == v[:-1]) & (ca[1:] == cb[:-1])
                     & (np.abs(seg.dep_a.to_numpy()[1:] - seg.dep_b.to_numpy()[:-1]) < 1)]
        blk = np.cumsum(~link)
        key = ca * ncl + cb
        j = np.clip(np.searchsorted(pks, key), 0, len(pks) - 1)
        pi = np.where(pks[j] == key, po[j], -1)
        dt = int(seg.dt.iloc[0])
        h = seg.h.to_numpy(np.int64) % 24
        ok = pi >= 0
        run = np.where(ok, tt.RUN[np.maximum(pi, 0), dt, h], 0.0)
        dw = np.where(ok, tt.DWELL[np.maximum(pi, 0), dt, h], 0.0)
        C = np.r_[0.0, np.cumsum(run + dw)]
        B = np.r_[0, np.cumsum(~ok)]
        dep_a, arr_b = seg.dep_a.to_numpy(), seg.arr_b.to_numpy()
        hs, ls = [], []
        for L in RF_LENGTHS:
            s = np.arange(len(seg) - L + 1)
            e = s + L - 1
            good = (blk[e] == blk[s]) & (B[e + 1] == B[s])
            s, e = s[good], e[good]
            act = arr_b[e] - dep_a[s]
            pred = C[e + 1] - C[s] - dw[e]
            m = (act > 60) & (pred > 0) & (act < 2.5 * pred)
            hs.append(h[s[m]])
            ls.append(np.clip(np.log(act[m] / pred[m]), -0.7, 0.9))
        hh, ll = np.concatenate(hs), np.concatenate(ls)
        date = date_of(day)
        wd = _dt.date.fromisoformat(date).weekday()
        sl, cn = np.bincount(hh, ll, 24), np.bincount(hh, minlength=24)
        for x in range(24):
            if cn[x] >= 30:
                cells.append((day, dt, wd, x, float(sl[x]), int(cn[x]), rain_bin(date, x),
                              date in config.HOLIDAYS))
    c = pd.DataFrame(cells, columns=["day", "dt", "wd", "h", "s", "n", "rb", "hol"])
    c["m"] = c.s / c.n
    dry = c[c.rb == 0]
    m0 = dry.groupby(["dt", "h"]).apply(lambda x: x.s.sum() / x.n.sum())
    c["r"] = c.m - [m0.get((a, b), np.nan) for a, b in zip(c.dt, c.h)]
    # weekday x hour (dry weekday hours, holidays excluded): mean over days, shrunk n_days/(n_days+1), then
    # smoothed over neighbouring hours
    wk = c[(c.dt == 0) & (c.rb == 0) & ~c.hol & c.r.notna()]
    dow = np.zeros((5, 24))
    for (wd, x), g in wk.groupby(["wd", "h"]):
        if wd < 5:
            dow[wd, x] = g.r.mean() * len(g) / (len(g) + 1.0)
    dow = 0.25 * np.roll(dow, 1, 1) + 0.5 * dow + 0.25 * np.roll(dow, -1, 1)
    # rain bin x time-of-day bucket: mean over rainy (day, hour) cells, shrunk n/(n+3); bucket without
    # cells -> the bin's all-bucket value
    rain = {}
    rc = c[(c.rb > 0) & c.r.notna()].copy()
    rc["b"] = rc.h.map(bucket_of)
    for rb in (1, 2):
        x = rc[rc.rb == rb]
        allv = float(x.r.mean() * len(x) / (len(x) + 3.0)) if len(x) else 0.0
        rain[str(rb)] = {"_all": allv, "_n": int(len(x))}
        for b, g in x.groupby("b"):
            rain[str(rb)][b] = float(g.r.mean() * len(g) / (len(g) + 3.0))
    res = {"days": [int(d) for d in days], "dow_lf": np.round(dow, 4).tolist(), "rain_lf": rain,
           "thresholds": {"cur_mm": [RAIN_LIGHT, RAIN_HEAVY], "prev3_mm": [PREV_LIGHT, PREV_HEAVY]}}
    (out or (config.MODEL_DIR / "u4_factors.json")).write_text(json.dumps(res, indent=1))
    return {"cells": int(len(c)), "rain_cells": {k: v["_n"] for k, v in rain.items()},
            "rain_factor": {k: {b: round(float(np.exp(v)), 3) for b, v in d.items() if not b.startswith("_n")}
                            for k, d in rain.items()},
            "dow_factor_range": [round(float(np.exp(dow.min())), 3), round(float(np.exp(dow.max())), 3)]}


def load_u4(model_dir: Path | None = None) -> dict | None:
    f = (model_dir or config.MODEL_DIR) / "u4_factors.json"
    if not (config.U4_DOW or config.U4_RAIN) or not f.exists():
        return None
    z = json.loads(f.read_text())
    return {"dow": np.exp(np.array(z["dow_lf"])) if config.U4_DOW else None,
            "rain": {int(k): {b: float(np.exp(v)) for b, v in d.items() if b != "_n"} for k, d in z["rain_lf"].items()}
            if config.U4_RAIN else None}


def u4_factor(u4: dict | None, date: str | None, dt: int, t0: float) -> float:
    if u4 is None or date is None:
        return 1.0
    h = int(t0 // 3600) % 24
    f = 1.0
    if u4.get("dow") is not None and dt == 0 and date not in config.HOLIDAYS:
        wd = _dt.date.fromisoformat(date).weekday()
        if wd < 5:
            f *= float(u4["dow"][wd, h])
    if u4.get("rain") is not None:
        rb = rain_bin(date, h)
        if rb:
            from app.calibration import bucket_of
            d = u4["rain"].get(rb, {})
            f *= d.get(bucket_of(h), d.get("_all", 1.0))
    return f
