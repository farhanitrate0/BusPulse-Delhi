"""T1 December final test: score the October model on December buses it never saw.

  python scripts/20_december_test.py extract [--dates 2026-12-06 ...]   live_rec -> data/segments_dec/
  python scripts/20_december_test.py build-all                           all-October model in explore/ps1/dec/data_all
  python scripts/20_december_test.py score --label v5                    chains -> explore/ps1/dec/chains_<label>.csv

Model and flags come from the environment, as everywhere else: BUSPULSE_DATA (model folder parent),
BUSPULSE_SLOT30, BUSPULSE_ROUTE_FACTOR. Stop visits and runs use app/gpsproc.process_vehicles, the same code
as October (scripts/01_gps_extract.py) and the live connector (app/gtfsrt.py).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

REC = ROOT / "data" / "live_rec"
SEG_DEC = ROOT / "data" / "segments_dec"
OUT = ROOT / "explore" / "ps1" / "dec"
STALE_MIN_SHARE = 0.25      # hour stale if its unique fixes < 25% of the day's median hour (07-22 h)
STALE_MAX_INTERVAL_S = 120  # or if the median per-bus fix interval that hour is above 2 min


def metrics(df, col):
    err = df[col] - df.actual
    ape = err.abs() / df.actual
    return {"n": len(df), "MAE_min": err.abs().mean() / 60, "bias_min": err.mean() / 60, "MAPE_%": 100 * ape.mean(),
            "medAPE_%": 100 * ape.median(), "within20_%": 100 * (ape <= 0.2).mean()}


# ----------------------------------------------------------------------------- extract
def extract(dates):
    from app import gtfs as gtfs_mod
    from app.geo import to_xy
    from app.gpsproc import network_index, process_vehicles
    g = gtfs_mod.load()
    tree, pair_set, pair_dist, ncl = network_index(g)
    gtfs_rids = set(pd.to_numeric(g["routes"].route_id, errors="coerce").dropna().astype(np.int64))
    SEG_DEC.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    dates = dates or sorted(p.name for p in REC.iterdir() if p.is_dir())
    allstats = json.loads((OUT / "extract_stats.json").read_text()) if (OUT / "extract_stats.json").exists() else {}
    for date in dates:
        files = sorted((REC / date).glob("*.parquet"))
        if not files:
            continue
        df = pd.concat([pd.read_parquet(f, columns=["vehicle_id", "route_id", "lat", "lon", "ts"]) for f in files])
        n_raw = len(df)
        df = df.dropna(subset=["vehicle_id", "lat", "lon", "ts"])
        lat0, lat1, lon0, lon1 = config.BBOX
        df = df[df.lat.between(lat0, lat1) & df.lon.between(lon0, lon1)]
        df["ts"] = df.ts.astype(np.int64)
        df = df.drop_duplicates(["vehicle_id", "ts"])          # feeds repeat a fix until the bus moves on
        df["r"] = pd.to_numeric(df.route_id, errors="coerce").fillna(-1).astype(np.int64)
        vc, names = pd.factorize(df.vehicle_id.astype(str))
        df["vc"] = vc
        df = df.sort_values(["vc", "ts"])
        st = {"date": date, "hours_recorded": len(files), "rows_raw": n_raw, "fixes_unique": len(df),
              "vehicles": len(names)}
        ur = df.r[df.r >= 0].unique()
        st["route_ids_in_gtfs_pct"] = round(100 * float(np.isin(ur, list(gtfs_rids)).mean()), 1) if len(ur) else 0
        # hour quality (stale-feed check)
        hr = ((df.ts + config.IST_OFFSET_S) // 3600 % 24).astype(int)
        dtv = df.groupby("vc").ts.diff()
        hq = pd.DataFrame({"fixes": df.groupby(hr).size(), "buses": df.groupby(hr).vc.nunique(),
                           "med_interval_s": dtv.groupby(hr).median()})
        ref = hq.fixes[(hq.index >= 7) & (hq.index <= 22)].median()
        hq["stale"] = (hq.fixes < STALE_MIN_SHARE * ref) | (hq.med_interval_s > STALE_MAX_INTERVAL_S)
        st["hours"] = {int(h): {k: (round(float(v), 1) if k != "stale" else bool(v)) for k, v in row.items()}
                       for h, row in hq.iterrows()}
        # same code path as October
        v, ts, r = df.vc.to_numpy(np.int64), df.ts.to_numpy(np.int64), df.r.to_numpy(np.int64)
        x, y = to_xy(df.lat.to_numpy(), df.lon.to_numpy())
        del df
        stats, segs, viss = {}, [], []
        bounds = np.searchsorted(v, np.linspace(0, v.max() + 1, 9).astype(np.int64))
        for s, e in zip(bounds[:-1], bounds[1:]):
            if e - s < 2:
                continue
            res = process_vehicles(v[s:e], ts[s:e], x[s:e], y[s:e], r[s:e], tree, pair_set, pair_dist, ncl, stats)
            if res is not None:
                segs.append(res[0])
                viss.append(res[1])
        seg = pd.concat(segs, ignore_index=True)
        seg["v"] = np.asarray(names)[seg.v.to_numpy(np.int64)]
        seg["day"] = np.int8(int(date[-2:]))
        seg["dt"] = np.int8(config.daytype_of(date))
        seg["h"] = (((seg.dep_a.astype(np.int64) + config.IST_OFFSET_S) // 3600) % 24).astype(np.int8)
        seg.to_parquet(SEG_DEC / f"seg_{date.replace('-', '_')}.parquet", index=False)
        vis = pd.concat(viss, ignore_index=True)           # stop visits: real rides and waits (scripts/21)
        vis["v"] = np.asarray(names)[vis.v.to_numpy(np.int64)]
        vis["dt"] = np.int8(config.daytype_of(date))
        vis.to_parquet(SEG_DEC / f"visits_{date.replace('-', '_')}.parquet", index=False)
        dts = stats.pop("_dt_samples", [])
        st["median_fix_interval_s"] = float(np.median(dts)) if dts else None
        st.update({k: int(val) for k, val in stats.items()})
        cand = max(st.get("seg_candidates", 0), 1)
        st["not_adjacent_drop_pct"] = round(100 * st.get("seg_drop_not_adjacent", 0) / cand, 1)
        st["seg_kept_pct"] = round(100 * st.get("seg_kept", 0) / cand, 1)
        st["daytype"] = int(config.daytype_of(date))
        allstats[date] = st
        stale = [h for h, q in st["hours"].items() if q["stale"]]
        print(f"{date}: {st['hours_recorded']} h, {st['fixes_unique']:,} fixes, {st['vehicles']} buses, "
              f"interval {st['median_fix_interval_s']} s, visits {st.get('visits', 0):,}, runs kept "
              f"{st.get('seg_kept', 0):,} ({st['seg_kept_pct']}%), not-adjacent drop {st['not_adjacent_drop_pct']}%, "
              f"route ids in GTFS {st['route_ids_in_gtfs_pct']}%, stale hours {stale}", flush=True)
    (OUT / "extract_stats.json").write_text(json.dumps(allstats, indent=1))


# ----------------------------------------------------------------------------- all-October model
def build_all():
    d = OUT / "data_all"
    (d / "model").mkdir(parents=True, exist_ok=True)
    for sub in ("segments", "gtfs", "tickets"):
        link = d / sub
        if not link.exists():
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(ROOT / "data" / sub)],
                           check=True, capture_output=True)
    if not (d / "model" / "gtfs.pkl").exists():
        shutil.copy2(ROOT / "data" / "model" / "gtfs.pkl", d / "model" / "gtfs.pkl")
    # SLOT30=linear is applied at scoring time only; setting it here would build the unused half-hour table,
    # which filled 56 GB of duckdb temp space on 48 M rows (7 Dec)
    env = {k: v for k, v in os.environ.items() if k != "BUSPULSE_SLOT30"}
    env.update({"BUSPULSE_DATA": str(d), "PYTHONUNBUFFERED": "1", "BUSPULSE_ROUTE_FACTOR": "1"})
    with open(d / "build.log", "a", encoding="utf-8") as log:
        subprocess.run([sys.executable, "scripts/02_build_traveltime.py", "--days", *map(str, range(1, 32))],
                       cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    print("built", d / "model")


# ----------------------------------------------------------------------------- score
def score(label, max_per_day, timetable):
    from app import gtfs as gtfs_mod
    from app.calibration import build_chains
    from app.traveltime import TravelTimeModel
    g = gtfs_mod.load()
    tt = TravelTimeModel(g)
    if not tt.has_gps:
        sys.exit(f"no model tables in {config.MODEL_DIR}")
    xs = json.loads((OUT / "extract_stats.json").read_text())
    rows = []
    for f in sorted(SEG_DEC.glob("seg_*.parquet")):
        date = f.stem[4:].replace("_", "-")
        stale = {int(h) for h, q in xs.get(date, {}).get("hours", {}).items() if q["stale"]}
        seg = pd.read_parquet(f)
        seg, wins = build_chains(seg, max_per_day)
        pis = np.array([tt.pair(a, b) for a, b in zip(seg.ca.to_numpy(), seg.cb.to_numpy())])
        dep_a, arr_b, rr = seg.dep_a.to_numpy(), seg.arr_b.to_numpy(), seg.r.to_numpy()
        dt = int(seg.dt.iloc[0])
        tt.u4_day = date
        use_route = tt.route_factor is not None or tt.pair_hist is not None
        for s, e in wins:
            p = pis[s:e]
            if (p < 0).any():
                continue
            t0 = (dep_a[s] + config.IST_OFFSET_S) % 86400
            t1 = (arr_b[e - 1] + config.IST_OFFSET_S) % 86400
            r = {"date": date, "dt": dt, "hour": int(t0 // 3600), "n_stops": e - s,
                 "actual": float(arr_b[e - 1] - dep_a[s]), "dist_km": float(tt.dist[p].sum() / 1000),
                 "stale": int(t0 // 3600) in stale or int(t1 // 3600) in stale}
            r["pred"] = tt.chain_time(p, dt, t0, route=int(rr[s]) if use_route else None)
            if timetable:
                r["timetable"] = float(tt.sched[p].sum())
            rows.append(r)
        print(f"{date}: {len(wins)} chains", flush=True)
    df = pd.DataFrame(rows)
    df = df[df.actual > 60]
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"chains_{label}.csv", index=False)
    ok = df[~df.stale]
    print(f"\n[{label}] {len(df):,} chains, {int(df.stale.sum()):,} in stale hours excluded")
    cols = ["pred"] + (["timetable"] if timetable else [])
    print(pd.DataFrame({c: metrics(ok, c) for c in cols}).T.round(1).to_string())
    print("\nby date:\n" + ok.groupby("date").apply(lambda x: pd.Series(metrics(x, "pred"))).round(1)
          [["n", "MAPE_%", "medAPE_%", "bias_min", "within20_%"]].to_string())
    print("\nMAPE by hour: " + "  ".join(f"{h}:{v:.0f}" for h, v in ok.groupby("hour").apply(
        lambda x: metrics(x, "pred")["MAPE_%"]).items()))
    summ = {c: metrics(ok, c) for c in cols}
    (OUT / f"summary_{label}.json").write_text(json.dumps(summ, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["extract", "build-all", "score"])
    ap.add_argument("--dates", nargs="*")
    ap.add_argument("--label", default="v5")
    ap.add_argument("--max-per-day", type=int, default=20000)
    ap.add_argument("--timetable", action="store_true")
    a = ap.parse_args()
    if a.cmd == "extract":
        extract(a.dates)
    elif a.cmd == "build-all":
        build_all()
    else:
        score(a.label, a.max_per_day, a.timetable)


if __name__ == "__main__":
    main()
