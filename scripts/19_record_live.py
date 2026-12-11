"""Record the live GTFS-RT feed to data/live_rec/<date>/<hour>.parquet (new fixes only; runs until stopped)."""
from __future__ import annotations

import datetime as dt
import os
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from app.gtfsrt import decode_vehicle_positions  # noqa: E402

URL = os.environ.get("BUSPULSE_GTFSRT_URL", "https://dts-backend.transportstack.in/api/dataset/otd/get-file"
                     "?agency=delhi-buses&category=realtime_gtfs&filename=VehiclePositions.pb")
POLL_S = float(os.environ.get("BUSPULSE_REC_POLL_S", "15"))
OUT = config.DATA / "live_rec"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def headers() -> dict:
    raw = os.environ.get("BUSPULSE_GTFSRT_HEADERS") or (config.DATA / "gtfsrt.env").read_text(encoding="utf-8")
    raw = raw.strip().strip("'\"")
    k, v = raw.split(":", 1) if ":" in raw else ("x-api-key", raw)
    return {k.strip(): v.strip(), "User-Agent": "BusPulse-recorder"}


def flush(rows: list, hour_key: str):
    if not rows:
        return
    day, hh = hour_key.split("T")
    d = OUT / day
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{hh}.parquet"
    df = pd.DataFrame(rows, columns=["vehicle_id", "route_id", "trip_id", "lat", "lon", "ts"])
    df["lat"] = df.lat.astype("float32"); df["lon"] = df.lon.astype("float32"); df["ts"] = df.ts.astype("int64")
    if p.exists():  # restart within the same hour: append
        df = pd.concat([pd.read_parquet(p), df], ignore_index=True)
    df.to_parquet(p, compression="zstd", index=False)


def main():
    h = headers()
    seen: dict[str, int] = {}          # vehicle → last ts written
    rows, cur, errs, polls = [], None, 0, 0
    print(f"[rec] → {OUT} every {POLL_S:.0f} s", flush=True)
    while True:
        t0 = time.time()
        key = dt.datetime.now(IST).strftime("%Y-%m-%dT%H")
        if cur and key != cur:
            flush(rows, cur); print(f"[rec] {cur}: {len(rows):,} fixes, {polls} polls, {errs} errors", flush=True)
            rows, polls, errs = [], 0, 0
        cur = key
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, headers=h), timeout=30) as r:
                _, recs = decode_vehicle_positions(r.read())
            polls += 1
            for x in recs:
                v, ts = x.get("vehicle_id"), x.get("ts")
                if not v or ts is None or x.get("lat") is None or seen.get(v) == ts:
                    continue
                seen[v] = ts
                rows.append((v, x.get("route_id"), x.get("trip_id"), x["lat"], x["lon"], ts))
        except Exception as e:  # keep going through network blips
            errs += 1
            print(f"[rec] {dt.datetime.now(IST):%H:%M:%S} error: {type(e).__name__}: {e}", flush=True)
            time.sleep(min(120, 10 * errs))
        if len(rows) > 400_000:      # safety: flush big hours early
            flush(rows, cur); rows = []
        time.sleep(max(0.0, POLL_S - (time.time() - t0)))


if __name__ == "__main__":
    main()
