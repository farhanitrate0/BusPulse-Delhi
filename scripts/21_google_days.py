"""Google Maps vs BusPulse vs real buses, on every weekday that has real GPS (not only 27 Oct).

Same check as scripts/05_google_compare.py, repeated over many days: for each trip in docs/google_benchmark.csv
(Google times for a Tuesday at 08:30 and 18:00) and each weekday date, plan the trip with BusPulse for that date
and time, then follow the real buses of our suggested routes through that day's GPS stop visits
(app/ridecheck.py): real ride + real wait + walk = what riding our suggestion really took ("real").
Who is closer to real: BusPulse or Google? 95 % bootstrap intervals resample whole trips (all days of
a trip together), because the same trip on 5 days is not 5 independent tests.

Days: October held-out weekdays (model trained on 1-24 Oct) and December weekdays (live recording,
visits from scripts/20_december_test.py extract). December hours flagged stale are skipped.

    python scripts/21_google_days.py [--dates 2026-10-26 ... 2026-12-04]
Writes explore/ps1/scorecard/google_days.csv and google_days.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

OUT = ROOT / "explore" / "ps1" / "scorecard"
SEG_DEC = ROOT / "data" / "segments_dec"
DEC_STATS = ROOT / "explore" / "ps1" / "dec" / "extract_stats.json"
DEFAULT_DATES = ["2026-10-26", "2026-10-27", "2026-10-28", "2026-10-29", "2026-10-30", "2026-12-04"]


def visits_path(date: str) -> Path:
    tag = date.replace("-", "_")
    return (config.SEG_DIR if date.startswith("2026-10") else SEG_DEC) / f"visits_{tag}.parquet"


def stale_hours(date: str) -> set[int]:
    if date.startswith("2026-10") or not DEC_STATS.exists():
        return set()
    st = json.loads(DEC_STATS.read_text()).get(date, {})
    hrs = {int(h) for h, q in st.get("hours", {}).items() if q.get("stale")}
    recorded = {int(h) for h in st.get("hours", {})}
    return hrs | (set(range(24)) - recorded)


def check(pl, dv, o) -> dict:
    """Real ride / wait of OUR suggested legs on that day (as in scripts/05_google_compare.py)."""
    pred_ride = act_ride = act_wait = 0.0
    n_obs, wait_ok = 0, True
    for leg in (l for l in o["legs"] if l["type"] == "bus"):
        P = pl.pat[leg["pattern"]]
        sids = list(P["stops"])
        b = sids.index(leg["board_stop"]["stop_id"])
        e = sids.index(leg["alight_stop"]["stop_id"], b + 1)
        seq = [int(c) for c in P["cl"][b:e + 1]]
        hms = leg["depart"][11:19]
        tb = int(hms[:2]) * 3600 + int(hms[3:5]) * 60 + int(hms[6:8])
        r_id = pl.pat_rint[leg["pattern"]]
        got = dv.rides(r_id, seq, tb, max_s=3 * leg["ride_s"] + 900)
        if not got:
            return {}
        act_ride += float(np.median(got))
        n_obs += len(got)
        pred_ride += leg["ride_s"]
        w = dv.actual_wait(r_id, seq[0], tb - leg["wait_s"])
        if w is None:
            wait_ok = False
        else:
            act_wait += w
    rec = {"ours_ride_min": round(pred_ride / 60, 1), "real_ride_min": round(act_ride / 60, 1), "real_runs": n_obs}
    if wait_ok:
        rec["real_min"] = round(o["walk_min"] + (act_wait + act_ride) / 60, 1)
    return rec


def boot(df: pd.DataFrame, fn, B: int = 2000, seed: int = 7):
    """95 % interval of fn(df), resampling whole trips (trip = origin, dest, time)."""
    rng = np.random.default_rng(seed)
    groups = [g.index.to_numpy() for _, g in df.groupby("trip")]
    vals = []
    for _ in range(B):
        pick = rng.integers(0, len(groups), len(groups))
        vals.append(fn(df.loc[np.concatenate([groups[i] for i in pick])]))
    return np.percentile(vals, [2.5, 97.5])


def summary(d: pd.DataFrame) -> dict:
    eo, eg, et = (d.ours_min - d.real_min).abs(), (d.google_min - d.real_min).abs(), (d.timetable_min - d.real_min).abs()
    return {"n": len(d), "trips": d.trip.nunique(), "mae_ours": eo.mean(), "mae_google": eg.mean(),
            "mae_tt": et.mean(), "bias_ours": (d.ours_min - d.real_min).mean(),
            "bias_google": (d.google_min - d.real_min).mean(), "closer": (eo < eg).mean(),
            "mape_ours": (eo / d.real_min).mean() * 100, "mape_google": (eg / d.real_min).mean() * 100,
            "w20_ours": (eo / d.real_min <= 0.2).mean() * 100, "w20_google": (eg / d.real_min <= 0.2).mean() * 100}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dates", nargs="*", default=DEFAULT_DATES)
    ap.add_argument("--csv", default=str(ROOT / "docs" / "google_benchmark.csv"))
    a = ap.parse_args()
    from app import handlers as H
    from app.ridecheck import DayVisits
    pl = H.state()["planner"]
    q = pd.read_csv(a.csv)
    rows = []
    for date in a.dates:
        vp = visits_path(date)
        if not vp.exists() or config.daytype_of(date) != 0:
            print(f"{date}: skipped ({'no visits file' if not vp.exists() else 'not a weekday'})", flush=True)
            continue
        dv = DayVisits(0, path=vp)
        stale = stale_hours(date)
        n0 = len(rows)
        for i, r in enumerate(q.itertuples()):
            hh = int(str(r.depart_time)[:2])
            rec = {"date": date, "trip": i // 1 if False else f"{r.origin_name} > {r.dest_name} {r.depart_time}",
                   "origin": r.origin_name, "dest": r.dest_name, "time": r.depart_time,
                   "google_min": float(r.google_minutes), "google_routes": r.google_routes}
            if stale & {hh, hh + 1, hh + 2}:
                rec["skip"] = "stale feed hour"
                rows.append(rec)
                continue
            try:
                res = pl.plan(f"{r.origin_lat},{r.origin_lon}", f"{r.dest_lat},{r.dest_lon}",
                              f"{date}T{str(r.depart_time)[:5]}", "fastest", 3)
            except Exception as e:  # noqa: BLE001
                rec["skip"] = f"plan error: {e}"
                rows.append(rec)
                continue
            if not res["options"]:
                rec["skip"] = "no route"
                rows.append(rec)
                continue
            o = res["options"][0]
            rec.update(ours_min=o["total_min"], timetable_min=o["timetable_total_min"], walk_min=o["walk_min"],
                       ours_routes=" + ".join(l["route"] for l in o["legs"] if l["type"] == "bus"),
                       transfers=o["transfers"])
            rec.update(check(pl, dv, o))
            rows.append(rec)
        got = pd.DataFrame(rows[n0:])
        print(f"{date}: {len(got)} queries, real door-to-door for "
              f"{int(got.get('real_min', pd.Series(dtype=float)).notna().sum())}", flush=True)
    df = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "google_days.csv", index=False)

    d = df.dropna(subset=["real_min", "ours_min", "google_min"]).reset_index(drop=True)
    s = summary(d)
    ci_closer = boot(d, lambda x: ((x.ours_min - x.real_min).abs() < (x.google_min - x.real_min).abs()).mean())
    ci_diff = boot(d, lambda x: (x.google_min - x.real_min).abs().mean() - (x.ours_min - x.real_min).abs().mean())
    L = ["# Google Maps vs BusPulse vs real buses, many days (scripts/21_google_days.py)\n",
         f"Trips: docs/google_benchmark.csv (Google, Tuesday 08:30 and 18:00). Days: {', '.join(a.dates)}. "
         "\"Real\" = walk + real wait + real ride of BusPulse's suggested buses that day (GPS stop visits). "
         "Intervals: 95 % bootstrap over whole trips (all days of a trip resampled together).\n",
         f"**{s['n']} trip-days ({s['trips']} distinct trips) checkable against real buses.**\n",
         "| | BusPulse | Google Maps | Timetable |", "|---|---|---|---|",
         f"| mean abs. error vs real (min) | **{s['mae_ours']:.1f}** | {s['mae_google']:.1f} | {s['mae_tt']:.1f} |",
         f"| mean error (bias, min) | {s['bias_ours']:+.1f} | {s['bias_google']:+.1f} | |",
         f"| MAPE | {s['mape_ours']:.1f} % | {s['mape_google']:.1f} % | |",
         f"| within ±20 % of real | {s['w20_ours']:.0f} % | {s['w20_google']:.0f} % | |",
         "",
         f"- BusPulse closer to real on **{100 * s['closer']:.0f} %** of trip-days "
         f"(95 % CI {100 * ci_closer[0]:.0f} to {100 * ci_closer[1]:.0f} %).",
         f"- Google's error minus ours: {s['mae_google'] - s['mae_ours']:+.1f} min "
         f"(95 % CI {ci_diff[0]:+.1f} to {ci_diff[1]:+.1f}).\n",
         "## By day\n", "| date | n | BusPulse MAE | Google MAE | BusPulse closer |", "|---|---|---|---|---|"]
    for date, g in d.groupby("date"):
        t = summary(g)
        L.append(f"| {date} | {t['n']} | {t['mae_ours']:.1f} | {t['mae_google']:.1f} | {100 * t['closer']:.0f} % |")
    L += ["\n## By departure time\n", "| time | n | BusPulse MAE | Google MAE | BusPulse closer |", "|---|---|---|---|---|"]
    for tm, g in d.groupby("time"):
        t = summary(g)
        L.append(f"| {tm} | {t['n']} | {t['mae_ours']:.1f} | {t['mae_google']:.1f} | {100 * t['closer']:.0f} % |")
    ride = df.dropna(subset=["ours_ride_min", "real_ride_min"])
    if len(ride):
        e = (ride.ours_ride_min - ride.real_ride_min)
        L.append(f"\nIn-bus time only (no wait check needed): {len(ride)} trip-days, mean abs. error "
                 f"{e.abs().mean():.1f} min, median abs. % error {(e.abs() / ride.real_ride_min).median() * 100:.1f} %.")
    L.append("\nCaveat: Google's own route may differ from ours; \"real\" is what riding BusPulse's suggestion took. "
             "Google times were collected once for a Tuesday and are compared with each weekday.")
    (OUT / "google_days.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[3:14]))


if __name__ == "__main__":
    main()
