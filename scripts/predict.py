"""Predict door-to-door bus travel times for a CSV of trips (for judges and reviewers).

Input CSV columns: origin_lat, origin_lon, dest_lat, dest_lon, depart (YYYY-MM-DDTHH:MM, IST).
Any other columns are copied through unchanged.

    python scripts/predict.py trips.csv predictions.csv

Output adds: buspulse_min (door to door: walk + expected wait + in-bus time from real bus GPS),
low_min / high_min (typical range), ride_min (in-bus only), wait_min, walk_min, timetable_min,
routes, transfers, error (empty when a trip was planned).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    from app import handlers as H
    pl = H.state()["planner"]
    df = pd.read_csv(sys.argv[1])
    out = []
    for r in df.itertuples(index=False):
        rec = {}
        try:
            res = pl.plan(f"{r.origin_lat},{r.origin_lon}", f"{r.dest_lat},{r.dest_lon}", str(r.depart)[:16],
                          "fastest", 1)
            if not res["options"]:
                raise ValueError("no bus route found")
            o = res["options"][0]
            bus = [l for l in o["legs"] if l["type"] == "bus"]
            rng = o.get("range") or {}
            rec = {"buspulse_min": o["total_min"], "low_min": rng.get("low_min"), "high_min": rng.get("high_min"),
                   "ride_min": round(sum(l["ride_s"] for l in bus) / 60, 1),
                   "wait_min": round(sum(l["wait_s"] for l in bus) / 60, 1), "walk_min": o["walk_min"],
                   "timetable_min": o["timetable_total_min"], "routes": " + ".join(l["route"] for l in bus),
                   "transfers": o["transfers"], "error": ""}
        except Exception as e:  # noqa: BLE001
            rec = {"error": str(e)}
        out.append(rec)
    res = pd.concat([df, pd.DataFrame(out)], axis=1)
    res.to_csv(sys.argv[2], index=False)
    ok = res.error.eq("").sum()
    print(f"{ok} of {len(res)} trips planned -> {sys.argv[2]}")


if __name__ == "__main__":
    main()
