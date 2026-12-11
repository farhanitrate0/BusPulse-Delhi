"""Runtime travel-time model: per GTFS cluster pair × daytype × hour, with fallback chain.

RUN[pair, dt, h]  expected run seconds  (stop departure → next stop arrival)
DWELL[pair, dt, h] expected dwell at the *next* stop
LEVEL[pair, dt, h] 3 = GPS segment+hour (n ≥ 5), 2 = GPS segment (shrunk / hour-scaled),
                   1 = city speed at that hour × distance, 0 = timetable only
"""
from __future__ import annotations

import json
import sys
from array import array
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

LEVEL_NAMES = {3: "GPS (this stretch, this hour)", 2: "GPS (this stretch, other hours)",
               1: "city speed for this hour", 0: "timetable"}


def _fresh_cache(path: Path, sig: str, sources: list[Path]):
    """Arrays from a compiled runtime cache, if it exists, matches `sig` and no source is newer.

    Missing sources do not invalidate it (deploy bundles ship only the compiled cache).
    """
    if not path.exists():
        return None
    mt = path.stat().st_mtime
    if any(s.exists() and s.stat().st_mtime > mt for s in sources):
        return None
    try:
        with np.load(path, allow_pickle=False) as z:
            if str(z["_sig"]) != sig:
                return None
            return {k: z[k] for k in z.files if k != "_sig"}
    except Exception:  # noqa: BLE001  (corrupt / old format → rebuild)
        return None


def _save_cache(path: Path, sig: str, arrays: dict):
    try:
        tmp = path.with_suffix(".tmp.npz")
        np.savez_compressed(tmp, _sig=np.array(sig), **{k: np.asarray(v) for k, v in arrays.items()})
        tmp.replace(path)
    except OSError as e:                     # read-only deploy dir: just run without the cache
        print(f"[cache] could not write {path.name}: {e}")


class XgbMult:
    """U7 experiment (BUSPULSE_XGB=1, off by default): XGBoost multiplier on a ride's GPS stop-chain estimate.
    Model from explore/p1x/xgb/xgb2.py --final (path override BUSPULSE_XGB_MODEL). Only runtime features:
    hour, daytype, stops, distance, GPS estimate, timetable, hour-averaged GPS, city-speed estimate."""
    MAX_RECENT = 512

    AHEAD_K, AHEAD_AGE = 3, 1800.0                           # v2 buses ahead: last 3 finished rides, within 30 min

    def __init__(self, path: Path, te_path: Path | None = None):
        import xgboost as xgb
        self.bst = xgb.Booster()
        self.bst.load_model(str(path))
        self.feats = json.loads(self.bst.attr("features"))
        from collections import deque
        self.recent = deque(maxlen=self.MAX_RECENT)          # pairs passed to run(), for the planner's ride hook
        self.te = None                                       # v2 (BUSPULSE_XGB2=1): target-encoding tables
        if te_path is not None:
            import pandas as pd
            t = pd.read_parquet(te_path)
            self.te = {k: dict(zip(g.key.to_numpy(np.int64).tolist(), g.val.to_numpy(np.float64).tolist()))
                       for k, g in t.groupby("kind")}

    @classmethod
    def load(cls):
        import os
        if os.environ.get("BUSPULSE_XGB") != "1":
            return None
        root = Path(__file__).resolve().parents[1]
        shipped = root / "models" / "xgb"                    # tracked copy of the validated models
        here = root / "explore" / "p1x"                      # local experiment folder (not in git)
        v2 = os.environ.get("BUSPULSE_XGB2") == "1"

        def pick(name, sub):
            return shipped / name if (shipped / name).exists() else here / sub / name
        p = Path(os.environ.get("BUSPULSE_XGB_MODEL") or
                 (pick("xgb2_model.json", "xgb2") if v2 else pick("xgb_model.json", "xgb")))
        te = pick("te_tables.parquet", "xgb2") if v2 else None
        if not p.exists() or (te is not None and not te.exists()):
            print(f"[xgb] BUSPULSE_XGB=1 but {p} (or its tables) is missing: running without it")
            return None
        return cls(p, te)

    @staticmethod
    def plain(tt, pis, dt: int, t0: float, with_dwell: bool = False):
        """Plain GPS chain estimate with no live feed and no factors, same time rule as TravelTimeModel.run/dwell
        (= gps_model of the v2 training chains). with_dwell=True also returns the dwell part."""
        t, dw = t0, 0.0
        for k, pi in enumerate(pis):
            if tt.run30_l is not None:
                t += tt.run30_l[dt][int(t // 1800) % 48][pi]
            elif tt.interp_h:
                t += tt._interp(tt.run_l[dt], pi, t)
            else:
                t += tt.run_l[dt][int(t // 3600) % 24][pi]
            if k < len(pis) - 1:
                d = tt.dwell(pi, dt, t)
                t += d
                dw += d
        return (t - t0, dw) if with_dwell else t - t0

    @staticmethod
    def make_rides(route, end, lr) -> dict:
        """v2 buses ahead source: finished rides as (route, end time IST s of day, log(actual / plain GPS estimate)
        clipped like training). Returns route -> (sorted end times, cumulative sums of lr) for LiveFeed.rides."""
        route, end, lr = np.asarray(route, np.int64), np.asarray(end, np.float64), np.asarray(lr, np.float64)
        out = {}
        o = np.lexsort((end, route))
        route, end, lr = route[o], end[o], lr[o]
        cut = np.r_[0, np.nonzero(np.diff(route))[0] + 1, len(route)]
        for s, e in zip(cut[:-1], cut[1:]):
            if e > s:
                out[int(route[s])] = (end[s:e], np.r_[0.0, np.cumsum(lr[s:e])])
        return out

    def ahead(self, tt, route, t0: float, now: float | None):
        """Same as explore/p1x/boost/bench.py ahead(): rides of the same route that finished before departure
        (and before now), the last 3 within 30 min. NaN / 0 when none (as in training)."""
        rides = getattr(tt.live, "rides", None) if tt.live is not None else None
        if not rides or route is None or int(route) not in rides:
            return float("nan"), float("nan"), 0.0
        es, cs = rides[int(route)]
        cut = t0 if now is None else min(t0, now)
        i = int(np.searchsorted(es, cut, side="left"))
        n = 0
        for j in range(1, self.AHEAD_K + 1):
            if i - j >= 0 and t0 - es[i - j] <= self.AHEAD_AGE:
                n += 1
        if n == 0:
            return float("nan"), float("nan"), 0.0
        return float((cs[i] - cs[i - n]) / n), float(t0 - es[i - 1]), float(n)

    def mult(self, tt, pis, dt: int, t0: float, run_sum: float, route=None, now: float | None = None) -> float:
        """run_sum = the ride's stretch run times as the app used them (live-blended when a live feed is on)."""
        pis = [int(p) for p in pis]
        if not pis or min(pis) < 0 or not tt.has_gps:
            return 1.0
        if "live_r" in self.feats and tt.live is None:     # validated only with a live feed; no feed -> no change
            return 1.0
        t, runs, dw = t0, 0.0, 0.0                          # plain GPS chain estimate, as in validation (gps_model)
        if self.te is not None:                             # v2 was trained on chain_time's own time rule (T3 linear)
            g, dw = self.plain(tt, pis, dt, t0, with_dwell=True)
            t = t0 + g
        for k, pi in enumerate(pis if self.te is None else []):
            r = tt.run_l[dt][int(t // 3600) % 24][pi]
            t += r
            runs += r
            if k < len(pis) - 1:
                d = tt.dwell_l[dt][int(t // 3600) % 24][pi]
                t += d
                dw += d
        g = max(t - t0, 1.0)
        live_r = (run_sum + dw) / g
        pa = np.asarray(pis)
        dist_km = float(tt.dist[pa].sum() / 1000)
        nohour = float(tt.RUN[pa, dt].mean(axis=1).sum() + tt.DWELL[pa[:-1], dt].mean(axis=1).sum())
        f = {"hour": int(t0 // 3600) % 24, "dt": dt, "n_stops": len(pis), "dist_km": dist_km, "log_gps": np.log(g),
             "speed": dist_km / (g / 3600.0), "tt_r": float(tt.sched[pa].sum()) / g, "nohour_r": nohour / g,
             "const_r": float(tt.dist[pa].sum() / (np.nanmedian(tt.city_speed) / 3.6)) / g,
             "stop_len": dist_km / len(pis), "live_r": live_r}
        if self.te is not None:                             # v2: route / OD / first-stretch encodings + buses ahead
            pr = tt.g["pairs"]
            o, d, o2 = int(pr[pis[0], 0]), int(pr[pis[-1], 1]), int(pr[pis[0], 1])
            f["te_route"] = self.te["route"].get(int(route), 0.0) if route is not None else 0.0
            f["te_od"] = self.te["od"].get(o * 1_000_000 + d, 0.0)
            f["te_first"] = self.te["first"].get(o * 1_000_000 + o2, 0.0)
            f["ahead_r"], f["ahead_age"], f["ahead_n"] = self.ahead(tt, route, t0, now)
        x = np.array([[f[k] for k in self.feats]], dtype=np.float32)
        m = float(np.clip(self.bst.inplace_predict(x)[0], 0.5, 2.0))
        return m / live_r      # model target is actual / plain GPS estimate; the app scales the (live) ride it built


class GpsWaits:
    """GPS-observed waits keyed (route, cluster, daytype, hour) in sorted numpy arrays.

    A Python dict of 1.6 M tuples took ~1 GB of RAM; this takes ~25 MB. Only cells with
    n >= MIN_N_WAIT headways are kept (the planner ignores the rest).
    """
    MIN_N = 6

    def __init__(self, f: Path | None, ncl: int):
        self.ncl = ncl
        self.keys = np.zeros(0, dtype=np.int64)
        self.wait = np.zeros(0, dtype=np.float32)
        self.n = np.zeros(0, dtype=np.uint16)
        self.bunched = np.zeros(0, dtype=np.float32)
        if f is None or not f.exists():
            return
        w = pd.read_parquet(f, columns=["r", "ca", "dt", "h", "n", "wait_s", "bunched_share"])
        w = w[w.n >= self.MIN_N]
        k = self._key(w.r.to_numpy(np.int64), w.ca.to_numpy(np.int64), w.dt.to_numpy(np.int64),
                      w.h.to_numpy(np.int64))
        o = np.argsort(k, kind="stable")
        self.keys = k[o]
        self.wait = w.wait_s.to_numpy(np.float32)[o]
        self.n = np.minimum(w.n.to_numpy(), 65535).astype(np.uint16)[o]
        self.bunched = w.bunched_share.to_numpy(np.float32)[o]

    @classmethod
    def from_arrays(cls, ncl, keys, wait, n, bunched):
        o = cls(None, ncl)
        o.keys, o.wait, o.n, o.bunched = keys, wait, n, bunched
        return o

    def _key(self, r, ca, dt, h):
        return ((r * self.ncl + ca) * 3 + dt) * 24 + h

    def __len__(self):
        return len(self.keys)

    def get(self, key):
        if not len(self.keys):
            return None
        r, ca, dt, h = key
        k = self._key(int(r), int(ca), int(dt), int(h))
        i = int(np.searchsorted(self.keys, k))
        if i < len(self.keys) and self.keys[i] == k:
            return float(self.wait[i]), int(self.n[i]), float(self.bunched[i])
        return None


class TravelTimeModel:
    def __init__(self, g: dict, model_dir: Path = config.MODEL_DIR, stat: str = config.STAT):
        self.g = g
        P = len(g["pairs"])
        self.P = P
        ncl = len(g["cl_lat"])
        self.ncl = ncl
        keys = g["pairs"][:, 0].astype(np.int64) * ncl + g["pairs"][:, 1]
        self.pair_index = {int(k): i for i, k in enumerate(keys)}
        dist = g["pair_dist"].astype(np.float64)
        sched = np.maximum(g["pair_sched"].astype(np.float64), 1.0)
        self.sched = sched
        self.dist = dist
        self.meta = {}
        self.has_gps = False
        mf = model_dir / "model_meta.json"
        if mf.exists():
            self.meta = json.loads(mf.read_text())
        sig = f"{stat}|{config.SHRINK_K}|{config.MIN_N_HOUR}|{P}|{ncl}|{GpsWaits.MIN_N}"
        cache = model_dir / "tt_runtime.npz"
        z = _fresh_cache(cache, sig, [model_dir / f for f in
                                      ("seg_hour.parquet", "seg_all.parquet", "city_hour.parquet",
                                       "gps_wait.parquet")])
        if z is None:
            z = self._build(model_dir, stat, dist, sched)
            _save_cache(cache, sig, z)
        self.has_gps = bool(z["has_gps"])
        if self.has_gps:
            self.city_speed, self.city_factor, self.city_dwell = z["city_speed"], z["city_factor"], z["city_dwell"]
        self.gps_wait = GpsWaits.from_arrays(ncl, z["gw_keys"], z["gw_wait"], z["gw_n"], z["gw_bunched"])
        from app.calibration import load_calibration
        self.calib = load_calibration()
        from app.calibration import load_bias
        self.bias = load_bias()           # None unless BUSPULSE_BIAS_CALIB=1 and bias_calib.json exists
        from app.calibration import load_route_factor
        self.route_factor = load_route_factor(model_dir)   # None unless BUSPULSE_ROUTE_FACTOR=1
        from app.pairhist import PairHist
        self.pair_hist = PairHist.load(model_dir, ncl)      # None unless BUSPULSE_PAIR_HIST=1
        self.RUN = z["RUN"]
        self.DWELL = z["DWELL"]
        self.LEVEL = z["LEVEL"]
        self.N = z["N"]
        # compact typed arrays for fast scalar access in the planner: [dt][h] -> array over pairs
        # (array('f') indexes about as fast as a list but takes 4 bytes per value instead of 32)
        def arr(code, a):
            x = array(code)
            x.frombytes(np.ascontiguousarray(a).tobytes())
            return x
        self.run_l = [[arr("f", self.RUN[:, d, h]) for h in range(24)] for d in range(3)]
        self.dwell_l = [[arr("f", self.DWELL[:, d, h]) for h in range(24)] for d in range(3)]
        self.level_l = [[arr("b", self.LEVEL[:, d, h]) for h in range(24)] for d in range(3)]
        self.live = None   # set by app.live
        self.xgb = XgbMult.load()   # None unless BUSPULSE_XGB=1 (U7 experiment)
        # U4 experiment flags (BUSPULSE_SLOT30 / BUSPULSE_DOW / BUSPULSE_RAIN); None = off (shipped behaviour)
        from app import u4time
        self.run30_l = self.dwell30_l = None
        self.interp_h = config.U4_SLOT30 == "linear"      # hourly values linearly interpolated at the exact time
        if config.U4_SLOT30 and not self.interp_h:
            self.run30_l, self.dwell30_l = u4time.slot30_arrays(self, model_dir, config.U4_SLOT30, config.U4_SLOT30_K)
        self.u4 = u4time.load_u4(model_dir)
        self.u4_day = None     # 'YYYY-MM-DD' of the trip (needed by the weekday / rain factors)

    def _build(self, model_dir: Path, stat: str, dist, sched) -> dict:
        P, ncl = self.P, self.ncl
        out = {"has_gps": False}
        RUN = np.repeat(sched[:, None, None], 3, 1).repeat(24, 2)   # level 0: timetable
        DW = np.zeros((P, 3, 24))
        LV = np.zeros((P, 3, 24), dtype=np.int8)
        N = np.zeros((P, 3, 24), dtype=np.int32)
        f_hour = model_dir / "seg_hour.parquet"
        if f_hour.exists():
            out["has_gps"] = True
            col = "run_mean" if stat == "mean" else "run_med"
            dcol = "dwell_mean" if stat == "mean" else "dwell_med"
            city = pd.read_parquet(model_dir / "city_hour.parquet")
            fac = np.full((3, 24), np.nan)
            spd = np.full((3, 24), np.nan)
            cdw = np.full((3, 24), np.nan)
            fac[city.dt, city.h] = city.factor
            spd[city.dt, city.h] = city.speed_kmh
            cdw[city.dt, city.h] = city.dwell_med
            # fill hours without data (night) from nearest available hour / other daytypes
            for arr in (fac, spd, cdw):
                for dt in range(3):
                    row = arr[dt]
                    if np.isnan(row).all():
                        row[:] = np.nanmedian(arr)
                    ok = ~np.isnan(row)
                    hrs = np.arange(24)
                    row[~ok] = np.interp(hrs[~ok], np.r_[hrs[ok] - 24, hrs[ok], hrs[ok] + 24],
                                         np.r_[row[ok], row[ok], row[ok]])
            out.update(city_speed=spd, city_factor=fac, city_dwell=cdw)
            # level 1: distance / city speed (both straight-line, so consistent)
            RUN = dist[:, None, None] / (spd[None] / 3.6)
            DW = np.broadcast_to(cdw[None], (P, 3, 24)).copy()
            LV[:] = 1
            # level 2: segment all-hours × city hourly factor
            sa = pd.read_parquet(model_dir / "seg_all.parquet")
            sa["i"] = [self.pair_index.get(int(a) * ncl + int(b), -1) for a, b in zip(sa.ca, sa.cb)]
            sa = sa[sa.i >= 0]
            i = sa.i.to_numpy()
            # factor is relative to the segment's all-hours *median*
            base = sa.run_med.to_numpy()
            ratio = (sa[col] / sa.run_med).to_numpy()
            RUN[i] = base[:, None, None] * fac[None] * ratio[:, None, None]
            dwb = sa[dcol].fillna(np.nan).to_numpy()
            has_dw = ~np.isnan(dwb)
            DW[i[has_dw]] = dwb[has_dw, None, None] * (cdw[None] / np.nanmedian(cdw))
            LV[i] = 2
            # level 3: segment+hour, shrunk toward level 2 with weight n/(n+K)
            sh = pd.read_parquet(model_dir / "seg_hour.parquet")
            sh["i"] = [self.pair_index.get(int(a) * ncl + int(b), -1) for a, b in zip(sh.ca, sh.cb)]
            sh = sh[sh.i >= 0]
            i, d, h = sh.i.to_numpy(), sh.dt.to_numpy(), sh.h.to_numpy()
            n = sh.n.to_numpy().astype(float)
            w = n / (n + config.SHRINK_K)
            RUN[i, d, h] = w * sh[col].to_numpy() + (1 - w) * RUN[i, d, h]
            nd = sh.n_dwell.to_numpy().astype(float)
            wd = nd / (nd + config.SHRINK_K)
            dv = sh[dcol].to_numpy()
            okd = ~np.isnan(dv)
            DW[i[okd], d[okd], h[okd]] = wd[okd] * dv[okd] + (1 - wd[okd]) * DW[i[okd], d[okd], h[okd]]
            N[i, d, h] = n.astype(np.int32)
            LV[i, d, h] = np.where(n >= config.MIN_N_HOUR, 3, 2)
        # GPS-observed waits (route × stop cluster × daytype × hour), incl. bunching
        gw = GpsWaits(model_dir / "gps_wait.parquet", ncl)
        out.update(RUN=RUN.astype(np.float32), DWELL=np.nan_to_num(DW, nan=15.0).astype(np.float32),
                   LEVEL=LV, N=np.minimum(N, 65535).astype(np.uint16),
                   gw_keys=gw.keys, gw_wait=gw.wait, gw_n=gw.n, gw_bunched=gw.bunched)
        return out

    def pair(self, ca: int, cb: int) -> int:
        return self.pair_index.get(int(ca) * self.ncl + int(cb), -1)

    def run(self, pi: int, dt: int, t: float, now: float | None = None) -> float:
        if self.run30_l is not None:                       # U4 30-min slots
            base = self.run30_l[dt][int(t // 1800) % 48][pi]
        elif self.interp_h:                                # U4 linear interpolation between hour centres
            base = self._interp(self.run_l[dt], pi, t)
        else:
            base = self.run_l[dt][int(t // 3600) % 24][pi]
        if self.live is not None and now is not None:
            base = self.live.blend(pi, base, t, now)
        if self.xgb is not None:                           # U7: remember the ride's stretches for bias_factor
            self.xgb.recent.append((pi, base))
        return base

    def dwell(self, pi: int, dt: int, t: float) -> float:
        """Stop dwell after stretch pi at time t (same time-of-day rule as run())."""
        if self.dwell30_l is not None:
            return self.dwell30_l[dt][int(t // 1800) % 48][pi]
        if self.interp_h:
            return self._interp(self.dwell_l[dt], pi, t)
        return self.dwell_l[dt][int(t // 3600) % 24][pi]

    def chain_time(self, pis, dt: int, t0: float, stat_dwell: bool = True, now: float | None = None,
                   route: int | None = None) -> float:
        """Time from departing stop 0 to arriving at last stop along consecutive pairs."""
        t = t0
        for k, pi in enumerate(pis):
            if pi < 0:
                return float("nan")
            t += self.run(pi, dt, t, now)
            if stat_dwell and k < len(pis) - 1:
                t += self.dwell(pi, dt, t)
        f = self.bias_factor(dt, t0, len(pis), pis, route=route, now=now)
        if self.u4 is not None:                            # U4 weekday / rain factors
            from app.u4time import u4_factor
            f *= u4_factor(self.u4, self.u4_day, dt, t0)
        if route is not None and len(pis):
            f *= self.route_k(route, int(self.g["pairs"][pis[0], 0]), dt, t0)
        if config.DEC_DRIFT:                               # experiment flag: Oct -> Dec in-bus drift, off by default
            h = int(t0 // 3600) % 24
            f *= config.DEC_DRIFT[0] if 17 <= h <= 20 else config.DEC_DRIFT[1]
        if self.pair_hist is not None and route is not None and len(pis):     # U6 experiment flag
            return self.pair_hist.blend((t - t0) * f, route, int(self.g["pairs"][pis[0], 0]),
                                        int(self.g["pairs"][pis[-1], 1]), dt, t0)
        return (t - t0) * f

    @staticmethod
    def _interp(tab, pi: int, t: float) -> float:
        """Hourly table value linearly interpolated between hour centres (hour h's value sits at h:30)."""
        x = t / 3600.0 - 0.5
        h0 = int(x // 1)
        w = x - h0
        return (1.0 - w) * tab[h0 % 24][pi] + w * tab[(h0 + 1) % 24][pi]

    def route_k(self, route: int, board_cl: int, dt: int, t0: float) -> float:
        """U3 route x boarding stop x daytype x hour factor (1.0 when BUSPULSE_ROUTE_FACTOR is off)."""
        rf = self.route_factor
        if rf is None or route is None or route < 0:
            return 1.0
        from app.calibration import route_factor_key
        k = int(route_factor_key(int(route), int(board_cl), int(dt), int(t0 // 3600) % 24, self.ncl))
        i = int(np.searchsorted(rf[0], k))
        return float(np.exp(rf[1][i])) if i < len(rf[0]) and rf[0][i] == k else 1.0

    def bias_factor(self, dt: int, t0: float, n: int, pis=None, route=None, now: float | None = None) -> float:
        """Fitted actual/predicted correction for a chain of n stretches starting at t0 (1.0 when off).
        With BUSPULSE_XGB=1 also the U7 XGBoost multiplier (the planner's ride = its last n run() stretches)."""
        f = self._bias_factor(dt, t0, n)
        if self.xgb is not None and n > 0:
            rec = list(self.xgb.recent)[-n:]
            self.xgb.recent.clear()
            if len(rec) == n and (pis is None or [int(p) for p in pis] == [int(p) for p, _ in rec]):
                f *= self.xgb.mult(self, [p for p, _ in rec], dt, t0, sum(v for _, v in rec), route=route, now=now)
        return f

    def _bias_factor(self, dt: int, t0: float, n: int) -> float:
        b = self.bias
        if not b:
            return 1.0
        from app.calibration import bucket_of, n_bin
        f = b["by_n"][n_bin(n)]
        if config.BIAS_CALIB == "len":
            return f
        return f * b["by_dt_bucket"].get(f"{dt}_{bucket_of(int(t0 // 3600) % 24)}", 1.0)

    def traffic(self, dt: int, h: int, min_n: int = 1):
        """Per-pair speed and slowdown ratio vs the segment's own fastest hour (for the map)."""
        lv = self.LEVEL[:, dt, h]
        run = self.RUN[:, dt, h].astype(float)
        free = self.RUN[:, dt, :].min(axis=1).astype(float)
        sel = np.nonzero((lv >= 2) & (self.N[:, dt, :].sum(axis=1) >= min_n))[0]
        from app.gtfs import pair_paths
        pp = pair_paths()
        g = self.g
        out = []
        for i in sel:
            a, b = g["pairs"][i]
            out.append([round(float(g["cl_lat"][a]), 5), round(float(g["cl_lon"][a]), 5),
                        round(float(g["cl_lat"][b]), 5), round(float(g["cl_lon"][b]), 5),
                        round(float(self.dist[i] / run[i] * 3.6), 1),
                        round(float(run[i] / max(free[i], 1)), 2), int(lv[i]),
                        pp.get(int(i))])          # road path along the route's shape (None → straight)
        return out


class WholeRide:
    """P2x experiment (BUSPULSE_WHOLE=1, off by default): whole-ride XGBoost correction on top of the stretch sum.
    Trained on real rides of all lengths (5 stops up to a whole bus trip) from October GPS stop visits, target
    log(real / stretch sum with live). Final estimate = (1 - w) * stretch_sum + w * stretch_sum * exp(model), w = 0.5.
    Model from explore/p2x/whole/fit.py --save (path override BUSPULSE_WHOLE_MODEL = folder with whole_model.json
    and whole_te.json). Not wired into the planner yet."""
    W = 0.5

    def __init__(self, folder: Path):
        import xgboost as xgb
        self.bst = xgb.Booster()
        self.bst.load_model(str(folder / "whole_model.json"))
        meta = json.loads((folder / "whole_te.json").read_text())
        self.feats = meta["feats"]
        self.te_route = {int(k): float(v) for k, v in meta["te_route"].items()}

    @classmethod
    def load(cls):
        import os
        if os.environ.get("BUSPULSE_WHOLE") != "1":
            return None
        root = Path(__file__).resolve().parents[1]
        folder = Path(os.environ.get("BUSPULSE_WHOLE_MODEL") or
                      (root / "models" / "whole" if (root / "models" / "whole" / "whole_model.json").exists()
                       else root / "explore" / "p2x" / "whole"))
        if not (folder / "whole_model.json").exists() or not (folder / "whole_te.json").exists():
            print(f"[whole] BUSPULSE_WHOLE=1 but {folder} has no model: running without it")
            return None
        return cls(folder)

    def adjust(self, est_live: float, est_hist: float, timetable: float, dist_km: float, n_stops: int,
               t0: float, dt: int, route: int | None = None) -> float:
        """est_live: stretch sum with live (chain_time(..., now=...)); est_hist: same without live (now=None);
        timetable: sum of scheduled stretch times; t0: departure, seconds after local midnight."""
        import xgboost as xgb
        if not (est_live > 0 and est_hist > 0) or n_stops < 1:
            return est_live
        f = {"l_est": np.log(est_live), "dist_km": dist_km, "n_stops": n_stops, "hour_f": t0 / 3600.0, "dt": dt,
             "kmh": dist_km / (est_live / 3600.0), "live_r": np.log(est_live / est_hist),
             "tt_r": np.log(max(timetable, 30.0) / est_live),
             "te_route": self.te_route.get(int(route), 0.0) if route is not None else 0.0}
        x = np.array([[f[k] for k in self.feats]], dtype=np.float64)
        y = float(self.bst.predict(xgb.DMatrix(x))[0])
        return (1.0 - self.W) * est_live + self.W * est_live * float(np.exp(y))