"""Door-to-door check on the real timed trips (share/benchmark_294_trip_days_real.csv, rows with a real time) with the
Phase 1 flags, replaying the December evening of each trip-day as the live feed.

Needs data/segments_dec/seg_<date>.parquet for every trip date (4, 7, 8 Dec). If one is missing, make it from the
recordings first:  python scripts/20_december_test.py extract --dates 2026-12-07 2026-12-08

Run one variant per call (flags are read at start-up):
  python scripts/22_combo97.py base                                  # no flags, no live (as the benchmark)
  $env:BUSPULSE_WAIT2="1"; python scripts/22_combo97.py wait2
  $env:BUSPULSE_WAIT2="1"; python scripts/22_combo97.py wait2_live --live
  $env:BUSPULSE_WAIT2="1"; $env:BUSPULSE_XGB="1"; $env:BUSPULSE_XGB2="1"; python scripts/22_combo97.py all --live
Writes share/combo97_<tag>.csv and prints mean / median / within 20 % / bias, on all trip-days and on the trip-days
whose bus routes are the same as in the benchmark plan.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("BUSPULSE_GTFSRT_URL", None)            # never poll the real feed from this script
import config  # noqa: E402
from app import handlers as H  # noqa: E402
from app.calibration import build_chains  # noqa: E402
from app.live import LiveFeed  # noqa: E402
from app.traveltime import XgbMult  # noqa: E402

WD = {"sunday": 25, "monday": 26, "tuesday": 27, "wednesday": 28, "thursday": 29, "friday": 30, "saturday": 31}
SEG = ROOT / "data" / "segments_dec"


def rides_of_day(tt, full, dt):
    """Finished rides of the day for the XGBoost v2 'buses ahead' feature (same as the December test)."""
    seg, wins = build_chains(full.copy(), 10 ** 12)
    pis = np.array([tt.pair(x, y) for x, y in zip(seg.ca.to_numpy(), seg.cb.to_numpy())])
    dep_a, arr_b, rr = seg.dep_a.to_numpy(), seg.arr_b.to_numpy(), seg.r.to_numpy()
    R, E, L = [], [], []
    for s, e in wins:
        p = pis[s:e]
        if (p < 0).any():
            continue
        t0 = (dep_a[s] + config.IST_OFFSET_S) % 86400
        act = float(arr_b[e - 1] - dep_a[s])
        g = XgbMult.plain(tt, p, dt, t0)
        if act > 0 and g > 0:
            R.append(int(rr[s])); E.append(t0 + act); L.append(np.log(np.clip(act / g, 0.2, 5.0)))
    return XgbMult.make_rides(R, E, L)


def norm(s):
    return "".join(str(s).split()).replace("+", "|") if isinstance(s, str) else ""


def stats(x, col):
    e = x[col] - x.real_door_to_door_min
    ape = e.abs() / x.real_door_to_door_min * 100
    return f"n {len(x):3d}  mean {ape.mean():5.2f}  median {ape.median():5.2f}  within20 {(ape <= 20).mean() * 100:5.1f}  bias {e.mean():+5.1f} min"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tag")
    ap.add_argument("--live", action="store_true", help="replay the trip's December day as the live feed")
    a = ap.parse_args()
    st = H.state()
    pl = st["planner"]
    tt = pl.tt
    q = pd.concat([pd.read_csv(ROOT / "docs/google_manual" / f) for f in
                   ["google_benchmark_manual_clean.csv", "google_benchmark_manual_batch2_clean.csv"]], ignore_index=True)
    trips = pd.read_csv(ROOT / "share/benchmark_294_trips.csv").reset_index().rename(columns={"index": "q"})
    real = pd.read_csv(ROOT / "share/benchmark_294_trip_days_real.csv").dropna(subset=["real_door_to_door_min"])
    real = real.merge(trips[["q", "origin", "dest", "time", "ours_routes"]], on=["origin", "dest", "time"], how="left")
    feeds = {}
    if a.live:
        for date in sorted(real.day.unique()):
            f = SEG / f"seg_{date.replace('-', '_')}.parquet"
            if not f.exists():
                print(f"SKIPPING {date}: missing {f.name}; make it with  "
                      f"python scripts/20_december_test.py extract --dates {date}", flush=True)
                real = real[real.day != date]
                continue
            full = pd.read_parquet(f)
            dt = config.daytype_of(date)
            fd = LiveFeed(tt, full, label=f"dec {date}")
            fd.dt = dt
            if tt.xgb is not None and os.environ.get("BUSPULSE_XGB2") == "1":
                fd.rides = rides_of_day(tt, full, dt)
            feeds[date] = fd
            print(f"live feed {date}: {len(full):,} observations", flush=True)
    rows = []
    for r in real.itertuples():
        qr = q.iloc[int(r.q)]
        day = WD.get(str(qr.weekday).strip().lower(), 27)
        dep = f"{config.YEAR}-{config.MONTH:02d}-{day:02d}T{str(qr.depart_time).strip()[:5]}"
        tt.live = feeds.get(r.day) if a.live else None
        res = pl.plan(f"{qr.origin_lat},{qr.origin_lon}", f"{qr.dest_lat},{qr.dest_lon}", dep, "fastest", 3,
                      live=a.live)
        o = res["options"][0] if res["options"] else None
        routes = " + ".join(str(l.get("route", l.get("pattern"))) for l in o["legs"] if l["type"] == "bus") if o else ""
        rows.append({"origin": r.origin, "dest": r.dest, "time": r.time, "day": r.day,
                     "real_door_to_door_min": r.real_door_to_door_min, "bench_min": r.ours_min,
                     "new_min": o and o["total_min"], "routes": routes, "bench_routes": r.ours_routes,
                     "live_used": res.get("live", {}).get("used")})
    tt.live = None
    d = pd.DataFrame(rows)
    d["same_route"] = [norm(x) == norm(y) for x, y in zip(d.routes, d.bench_routes)]
    out = ROOT / "share" / f"combo97_{a.tag}.csv"
    d.to_csv(out, index=False)
    ok = d[d.new_min.notna()]
    print(f"\n[{a.tag}] live={a.live}  saved {out.name}")
    print("benchmark (all)  ", stats(ok, "bench_min"))
    print("new       (all)  ", stats(ok, "new_min"))
    s = ok[ok.same_route]
    print("benchmark (same route)", stats(s, "bench_min"))
    print("new       (same route)", stats(s, "new_min"))
    for day, x in ok.groupby("day"):
        print(f"   {day}: bench {stats(x, 'bench_min')}\n          new   {stats(x, 'new_min')}")


if __name__ == "__main__":
    main()
