"""Aggregate per-day segment observations (train days only) into model tables.

Outputs in data/model/:
  seg_hour.parquet   (ca, cb, dt, h) → n, run/dwell median, winsorized mean, p25/p75/p85
  seg_all.parquet    (ca, cb)        → n, run median/mean, dwell median/mean (all hours/days)
  city_hour.parquet  (dt, h)         → factor (obs run / segment median), speed_kmh, dwell
  daily_profile.csv  per-day median speed by hour (holiday check)
  model_meta.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from app import gtfs as gtfs_mod  # noqa: E402


def seg_files(days):
    fs = [config.SEG_DIR / f"seg_{config.day_name(d)}.parquet" for d in days]
    return [f for f in fs if f.exists()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, nargs="*", default=config.TRAIN_DAYS)
    a = ap.parse_args()
    config.ensure_dirs()
    g = gtfs_mod.load()
    if config.U4_HOLIDAY == "exclude":     # U4 experiment flag BUSPULSE_HOLIDAY=exclude (off = shipped behaviour)
        a.days = [d for d in a.days if f"{config.YEAR}-{config.MONTH:02d}-{d:02d}" not in config.HOLIDAYS]
    files = seg_files(a.days)
    if not files:
        sys.exit(f"no segment files for days {a.days} in {config.SEG_DIR}")
    used = sorted(int(f.stem[-2:]) for f in files)
    print(f"training on {len(files)} days: {used}")
    con = duckdb.connect()
    con.execute(f"SET temp_directory='{(config.TMP_DIR / 'duck').as_posix()}'")
    flist = "[" + ",".join(f"'{f.as_posix()}'" for f in files) + "]"
    pairs = pd.DataFrame({"ca": g["pairs"][:, 0], "cb": g["pairs"][:, 1], "dist": g["pair_dist"]})
    con.register("pairs", pairs)
    con.execute(f"CREATE TABLE s AS SELECT ca, cb, dt, h, day, run, dwell, v, r, dep_a FROM read_parquet({flist})")
    n_obs = con.execute("SELECT count(*) FROM s").fetchone()[0]
    print(f"{n_obs:,} segment observations")

    # robust per-segment trimming: drop obs > 4x the segment's all-days median (bus out of service / detour)
    con.execute("""CREATE TABLE segmed AS SELECT ca, cb, median(run) AS m FROM s GROUP BY ca, cb""")
    out_n = con.execute("SELECT count(*) FROM s JOIN segmed USING (ca, cb) WHERE run > 4*m + 60").fetchone()[0]
    con.execute("DELETE FROM s WHERE EXISTS (SELECT 1 FROM segmed m WHERE m.ca=s.ca AND m.cb=s.cb AND s.run > 4*m.m + 60)")
    print(f"dropped {out_n:,} outliers (> 4× segment median)")

    lo, hi = config.WINSOR_LO, config.WINSOR_HI
    q = """
    WITH b AS (SELECT {keys}, quantile_cont(run, %s) AS r05, quantile_cont(run, %s) AS r95,
                      quantile_cont(dwell, %s) AS d05, quantile_cont(dwell, %s) AS d95
               FROM s GROUP BY {keys})""" % (lo, hi, lo, hi) + """
    SELECT {keys}, count(*) AS n, count(DISTINCT s.day) AS ndays,
           median(run) AS run_med, avg(least(greatest(run, r05), r95)) AS run_mean,
           quantile_cont(run, 0.25) AS run_p25, quantile_cont(run, 0.75) AS run_p75,
           quantile_cont(run, 0.85) AS run_p85,
           median(dwell) AS dwell_med, avg(least(greatest(dwell, d05), d95)) AS dwell_mean,
           count(dwell) AS n_dwell
    FROM s JOIN b USING ({keys}) GROUP BY {keys}"""
    seg_hour = con.execute(q.format(keys="ca, cb, dt, h")).fetch_df()
    seg_all = con.execute(q.format(keys="ca, cb")).fetch_df()
    if config.U4_SLOT30 and config.U4_SLOT30 != "linear":   # BUSPULSE_SLOT30 slot modes: half-hour table
        con.execute("ALTER TABLE s ADD COLUMN q INTEGER")
        con.execute(f"UPDATE s SET q = CAST(floor(((dep_a + {config.IST_OFFSET_S}) % 86400) / 1800) AS INTEGER) % 48")
        sq = con.execute(q.format(keys="ca, cb, dt, q")).fetch_df()
        sq[["ca", "cb", "dt", "q", "n", "n_dwell", "run_mean", "dwell_mean"]].to_parquet(
            config.MODEL_DIR / "seg_half.parquet", index=False)
        print(f"U4 half-hour cells: {len(sq):,} (n >= 5: {(sq.n >= 5).sum():,})")
    # city hourly factor: observed run / segment all-hours median → typical slowdown by daytype-hour
    city = con.execute("""
        SELECT dt, h, count(*) AS n, median(run / m) AS factor,
               median(p.dist / run * 3.6) AS speed_kmh, median(dwell) AS dwell_med
        FROM s JOIN segmed USING (ca, cb) JOIN pairs p USING (ca, cb)
        GROUP BY dt, h ORDER BY dt, h""").fetch_df()
    prof = con.execute("""
        SELECT day, h, median(p.dist / run * 3.6) AS speed_kmh, count(*) AS n
        FROM s JOIN pairs p USING (ca, cb) GROUP BY day, h ORDER BY day, h""").fetch_df()

    # real waits from GPS: departures of the same route from the same stop → headways.
    # Expected wait for a random arrival = E[H²] / (2·E[H])  (equals H/2 for perfectly regular
    # buses, larger when buses bunch). One bus counted once per stop visit.
    # Departures come from every GPS stop *visit* (visits_*.parquet), restricted to stops on that route's
    # GTFS patterns; one per bus pass (same bus again within 10 min = same pass). Older runs without visit
    # files fall back to departures that start a kept stretch — those miss buses whose next visit was
    # dropped, which makes headways look longer than they are.
    vfiles = [config.SEG_DIR / f"visits_{config.day_name(d)}.parquet" for d in used]
    if all(f.exists() for f in vfiles):
        rs = []
        for p in g["patterns"]:
            try:
                rid = int(float(p["route_id"]))
            except (TypeError, ValueError):
                continue
            rs += [(rid, int(c)) for c in p["cl"][:-1]]
        con.register("route_stops", pd.DataFrame(rs, columns=["r", "ca"]).drop_duplicates())
        vlist = "[" + ",".join(f"'{f.as_posix()}'" for f in vfiles) + "]"
        con.execute(f"""CREATE TABLE deps AS
            SELECT v.r, v.c AS ca, v.dt, CAST(regexp_extract(filename, '(\\d\\d)\\.parquet$', 1) AS INTEGER) AS day,
                   CAST(floor((v.dep + {config.IST_OFFSET_S}) / 3600) AS BIGINT) % 24 AS h, v.v, v.dep AS dep_a
            FROM read_parquet({vlist}, filename=true) v
            JOIN route_stops rs ON v.r = rs.r AND v.c = rs.ca""")
        con.execute("""CREATE OR REPLACE TABLE deps AS SELECT * FROM (
            SELECT *, dep_a - lag(dep_a) OVER (PARTITION BY r, ca, day, v ORDER BY dep_a) AS same_bus_gap FROM deps)
            WHERE same_bus_gap IS NULL OR same_bus_gap >= 600""")
        src, wait_src = "deps", "GPS stop visits"
        # stop detection: buses of the route seen at this stop ÷ buses seen at the route's best-detected
        # stops (median of its top 3), summed over days. Low = the GPS usually misses this stop (stop
        # placed off the road / next to another cluster) → its headways would look too long.
        con.execute("""CREATE TABLE det AS
            WITH nb AS (SELECT r, ca, day, count(DISTINCT v) AS nb FROM deps GROUP BY r, ca, day),
                 rk AS (SELECT *, row_number() OVER (PARTITION BY r, day ORDER BY nb DESC) AS k FROM nb),
                 top AS (SELECT r, day, median(nb) AS top FROM rk WHERE k <= 3 GROUP BY r, day),
                 tot AS (SELECT r, sum(top) AS top_sum FROM top GROUP BY r)
            SELECT r, ca, least(sum(nb) / any_value(top_sum), 1.0) AS detection
            FROM nb JOIN tot USING (r) GROUP BY r, ca""")
    else:
        src, wait_src = "(SELECT DISTINCT r, ca, dt, day, h, v, dep_a FROM s WHERE r >= 0)", "kept stretches"
        con.execute("CREATE TABLE det AS SELECT DISTINCT r, ca, 1.0 AS detection FROM s")
    gw = con.execute(f"""
        WITH d AS (SELECT r, ca, dt, day, h, dep_a,
                          dep_a - lag(dep_a) OVER (PARTITION BY r, ca, day ORDER BY dep_a) AS hw
                   FROM {src}),
             w AS (SELECT r, ca, dt, h, count(*) AS n, avg(hw) AS mean_hw, avg(hw*hw) / (2*avg(hw)) AS wait_s,
                          avg(CASE WHEN hw < 120 THEN 1.0 ELSE 0.0 END) AS bunched_share
                   FROM d WHERE hw BETWEEN 15 AND 5400 GROUP BY r, ca, dt, h HAVING count(*) >= 4)
        SELECT w.*, det.detection FROM w JOIN det USING (r, ca)""").fetch_df()
    n_all = len(gw)
    gw = gw[gw.detection >= config.MIN_STOP_DETECTION].reset_index(drop=True)
    print(f"GPS waits from {wait_src}; kept {len(gw):,} of {n_all:,} cells at stops where the GPS sees "
          f"≥ {config.MIN_STOP_DETECTION:.0%} of the route's buses")
    gw.to_parquet(config.MODEL_DIR / "gps_wait.parquet", index=False)
    print(f"GPS headway cells (route × stop × daytype × hour): {len(gw):,}; "
          f"median wait {gw.wait_s.median()/60 if len(gw) else float('nan'):.1f} min, "
          f"bunched (<2 min apart) {100*gw.bunched_share.mean() if len(gw) else 0:.1f}% of arrivals")
    if config.SPARSE_CLUSTER:   # experiment, default off (BUSPULSE_SPARSE_CLUSTER=10)
        seg_hour = sparse_cluster_adjust(seg_hour, seg_all, city, config.SPARSE_CLUSTER)
    seg_hour.to_parquet(config.MODEL_DIR / "seg_hour.parquet", index=False)
    seg_all.to_parquet(config.MODEL_DIR / "seg_all.parquet", index=False)
    city.to_parquet(config.MODEL_DIR / "city_hour.parquet", index=False)
    wide = prof.pivot(index="day", columns="h", values="speed_kmh").round(1)
    wide.to_csv(config.MODEL_DIR / "daily_profile.csv")

    cover = len(seg_all) / max(1, len(g["pairs"]))
    meta = dict(train_days=used, n_obs=int(n_obs), outliers_dropped=int(out_n),
                segments_with_data=int(len(seg_all)), gtfs_pairs=int(len(g["pairs"])),
                pair_coverage_pct=round(100 * cover, 1),
                seg_hour_cells=int(len(seg_hour)),
                seg_hour_cells_n_ge_5=int((seg_hour.n >= config.MIN_N_HOUR).sum()))
    with open(config.MODEL_DIR / "model_meta.json", "w") as f:
        json.dump(meta, f, indent=1)
    print(json.dumps(meta, indent=1))
    print("\ncity median bus speed (km/h) by hour, weekday / saturday / sunday:")
    piv = city.pivot(index="h", columns="dt", values="speed_kmh").round(1)
    print(piv.T.to_string())
    # holiday check: per-day 8-10h and 17-20h speed vs daytype
    peak = prof[prof.h.isin([8, 9, 17, 18, 19])].groupby("day").speed_kmh.median().round(1)
    print("\nper-day peak-hour median speed (a holiday looks like a Sunday):")
    for d, sp in peak.items():
        date = f"{config.YEAR}-{config.MONTH:02d}-{int(d):02d}"
        print(f"  {date} {pd.Timestamp(date).day_name()[:3]} dt={config.daytype_of(date)}  {sp}")

    # reliability calibration on (a sample of) training days — never the held-out week
    from app.calibration import calibrate
    from app.traveltime import TravelTimeModel
    tt = TravelTimeModel(g)
    tt.pair_hist = None                # U6: calibrations below are fitted on the model alone
    if config.BIAS_CALIB:              # experiment flag BUSPULSE_BIAS_CALIB=1 (off = shipped behaviour)
        from app.calibration import fit_bias, load_bias
        b = fit_bias(tt, used[-7:])
        tt.bias = load_bias()
        print(f"\nbias calibration on {b['n']} training chains: by length {b['by_n']}; "
              f"by daytype_bucket {b['by_dt_bucket']}")
    if config.U4_DOW or config.U4_RAIN:  # U4 experiment flags BUSPULSE_DOW / BUSPULSE_RAIN (fitted on the hourly model)
        from app.u4time import fit_u4, load_u4
        print(f"\nU4 weekday x hour / rain factors: {fit_u4(tt, used)}")
        tt.u4 = load_u4()
    if config.ROUTE_FACTOR:            # experiment flag BUSPULSE_ROUTE_FACTOR=1 (off = shipped behaviour)
        from app.calibration import fit_route_factor, load_route_factor
        rf = fit_route_factor(tt, used)
        tt.route_factor = load_route_factor()
        print(f"\nroute x boarding stop x daytype x hour factors (U3): {rf}; "
              f"{(config.MODEL_DIR / 'route_factor.npz').stat().st_size / 1e6:.1f} MB")
    cal = calibrate(tt, used[-7:])
    print(f"\ncalibration ratios actual/predicted (q10..q90) on {cal['n']} training chains:")
    for b, q in cal["by_bucket"].items():
        print(f"  {b:8s} {q}")
    # planner calibration: planned legs vs real buses on the last training week (never the held-out one)
    if all((config.SEG_DIR / f"visits_{config.day_name(d)}.parquet").exists() for d in used[-7:]):
        from app.planner import Planner
        from app.ridecheck import calibrate_planner
        pc = calibrate_planner(Planner(g, tt), g, used[-7:], n=700)
        cal.update(pc)
        with open(config.MODEL_DIR / "calibration.json", "w") as f:
            json.dump(cal, f, indent=1)
        rc = pc["ride"]
        print(f"\nwhole-ride ratios actual/planned (q10..q90) on {rc['n_legs']} training bus legs:")
        for b, q in rc["by_bucket"].items():
            print(f"  {b:8s} {q}")
        print(f"wait factors (real ÷ predicted): {pc['wait']}")
    if config.PAIR_HIST:               # experiment flag BUSPULSE_PAIR_HIST=1 (off = shipped behaviour)
        # built after the ride calibration so ride_k stays the model's own (the blend is applied after it)
        from app.pairhist import build as build_pair_hist
        print(f"\nwhole-ride pair history (U6): {build_pair_hist(used, g)}")


def _city_factor(city):
    """City hourly factor (3 daytypes x 24 h) with empty hours filled exactly as app/traveltime.py does."""
    fac = np.full((3, 24), np.nan)
    fac[city.dt.to_numpy(), city.h.to_numpy()] = city.factor.to_numpy()
    hrs = np.arange(24)
    for dt in range(3):
        row = fac[dt]
        if np.isnan(row).all():
            row[:] = np.nanmedian(fac)
        ok = ~np.isnan(row)
        row[~ok] = np.interp(hrs[~ok], np.r_[hrs[ok] - 24, hrs[ok], hrs[ok] + 24], np.r_[row[ok], row[ok], row[ok]])
    return fac


def sparse_cluster_adjust(seg_hour, seg_all, city, n_clusters, seed=0):
    """Experiment (BUSPULSE_SPARSE_CLUSTER=n, default off): sparse stretch-hours borrow a cluster's hourly shape.

    The app shrinks each stretch-hour toward prior = stretch all-hours level x city hourly factor, weight n/(n+K).
    Here stretches (per daytype) are grouped by k-means on their 24-hour shape (log of observed / prior, row mean
    removed, only well-observed stretches fit the clusters). Every stretch with at least SPARSE_CLUSTER_MIN_H hours
    seen is assigned to its nearest cluster on the hours it has, and its prior becomes prior x exp(cluster shape at
    that hour, re-centred on the hours the stretch was seen). seg_hour values are rewritten so that the app's own
    shrink lands on the new prior exactly (cell' = cell + K/n x (new prior - old prior)); hours never seen get a row
    with n=1. Needs the same SHRINK_K at run time."""
    from sklearn.cluster import KMeans
    col = "run_mean" if config.STAT == "mean" else "run_med"
    K = config.SHRINK_K
    fac = _city_factor(city)
    sh = seg_hour.merge(seg_all[["ca", "cb", col]].rename(columns={col: "lvl"}), on=["ca", "cb"], how="inner")
    sh = sh[(sh[col] > 0) & (sh.lvl > 0)].copy()
    sh["prior"] = sh.lvl.to_numpy() * fac[sh.dt.to_numpy(), sh.h.to_numpy()]
    sh["res"] = np.log(sh[col] / sh.prior)
    key = ["ca", "cb", "dt"]
    R = sh.pivot_table(index=key, columns="h", values="res").reindex(columns=range(24))
    W = sh.pivot_table(index=key, columns="h", values="n", aggfunc="sum").reindex(index=R.index, columns=range(24))
    Rv, Wv = R.to_numpy(), np.nan_to_num(W.to_numpy())
    M = ~np.isnan(Rv)
    rich = (Wv >= config.MIN_N_HOUR).sum(1) >= 12
    Xr = Rv[rich] - np.nanmean(Rv[rich], 1, keepdims=True)
    Xr = np.where(np.isnan(Xr), 0.0, Xr)
    km = KMeans(n_clusters=n_clusters, n_init=4, random_state=seed).fit(Xr)
    C = km.cluster_centers_                                   # clusters x 24
    # nearest cluster on the hours each stretch was seen (both sides re-centred on those hours)
    ok = M.sum(1) >= config.SPARSE_CLUSTER_MIN_H
    Rm = np.where(M, Rv, 0.0)
    cnt = np.maximum(M.sum(1, keepdims=True), 1)
    rc = Rm - (Rm.sum(1, keepdims=True) / cnt) * M
    best, bestd = np.zeros(len(Rv), int), np.full(len(Rv), np.inf)
    for c in range(n_clusters):
        cc = (C[c][None] - ((C[c][None] * M).sum(1, keepdims=True) / cnt)) * M
        dd = ((rc - cc) ** 2).sum(1)
        better = dd < bestd
        best[better], bestd[better] = c, dd[better]
    # shape correction re-centred on the stretch's n-weighted seen hours (its all-hours level comes from those)
    Cs = C[best]
    wsum = np.maximum(Wv.sum(1, keepdims=True), 1)
    corr = Cs - (Cs * Wv).sum(1, keepdims=True) / wsum
    corr[~ok] = 0.0
    corr = np.clip(corr, -0.5, 0.5)
    cf = pd.DataFrame(corr, index=R.index, columns=range(24)).stack().rename("corr").reset_index()
    cf.columns = ["ca", "cb", "dt", "h", "corr"]
    cf = cf[cf["corr"] != 0]
    out = seg_hour.merge(cf, on=["ca", "cb", "dt", "h"], how="left")
    lv = out[["ca", "cb"]].merge(seg_all[["ca", "cb", col]], on=["ca", "cb"], how="left")[col].to_numpy()
    prior = lv * fac[out.dt.to_numpy(), out.h.to_numpy()]
    delta = np.nan_to_num(prior * (np.exp(out["corr"].to_numpy()) - 1))
    n = out.n.to_numpy().astype(float)
    out[col] = out[col].to_numpy() + K / np.maximum(n, 1) * delta
    # hours never seen: a row with n=1 whose value makes the shrink land on the new prior
    have = out.set_index(["ca", "cb", "dt", "h"]).index
    miss = cf.set_index(["ca", "cb", "dt", "h"])
    miss = miss[~miss.index.isin(have)].reset_index()
    miss = miss.merge(seg_all[["ca", "cb", col]].rename(columns={col: "lvl"}), on=["ca", "cb"])
    p0 = miss.lvl.to_numpy() * fac[miss.dt.to_numpy(), miss.h.to_numpy()]
    pe = p0 * np.exp(miss["corr"].to_numpy())
    add = pd.DataFrame({"ca": miss.ca, "cb": miss.cb, "dt": miss.dt, "h": miss.h, "n": 1, "ndays": 1})
    val = p0 + (1 + K) * (pe - p0)
    for c in ("run_med", "run_mean"):
        add[c] = val
    for c in ("run_p25", "run_p75", "run_p85"):
        add[c] = pe
    add["dwell_med"] = add["dwell_mean"] = np.nan
    add["n_dwell"] = 0
    add = add.astype({c: out[c].dtype for c in add.columns if c in out.columns and c not in
                      ("dwell_med", "dwell_mean", "run_med", "run_mean", "run_p25", "run_p75", "run_p85")})
    out = pd.concat([out.drop(columns="corr"), add[seg_hour.columns]], ignore_index=True)
    print(f"sparse clusters: {n_clusters} shapes from {int(rich.sum()):,} well-seen stretch-daytypes; "
          f"{int(ok.sum()):,} of {len(ok):,} assigned; {int((cf['corr'] != 0).sum()):,} hour cells re-primed, "
          f"{len(add):,} unseen hours added")
    return out


if __name__ == "__main__":
    main()
