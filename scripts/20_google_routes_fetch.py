"""Fill the Google Maps benchmark automatically with the official Google Routes API (bus only).

    python scripts/05_google_compare.py --make-template      # 100 rows: 25 OD pairs x 4 times
    python scripts/20_google_routes_fetch.py --limit 3       # smoke test (3 calls)
    python scripts/20_google_routes_fetch.py                 # all rows -> data/google_benchmark.csv
    python scripts/05_google_compare.py                      # ours vs Google vs real buses

Big run (beats rivals on size: Promon 378 OD pairs):
    python scripts/20_google_routes_fetch.py --make-big 4500     # 4,500 = free-tier-safe (see FREE-TIER note)
    python scripts/20_google_routes_fetch.py --template data/google_big_template.csv --out data/google_benchmark_big.csv
    python scripts/05_google_compare.py --csv data/google_benchmark_big.csv --out-dir explore/google_big
Every Google bus leg is also appended to data/google_legs.jsonl (for a leg-by-leg check vs real GPS).

The key is read from the environment variable GOOGLE_MAPS_API_KEY or from a line
GOOGLE_MAPS_API_KEY=... in the gitignored file .env at the repo root. Never commit the key.
Google only plans transit for current or future times, so each row is asked for the NEXT date
with the row's weekday at the row's time (IST). Rows already filled are skipped (safe to re-run).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
FIELDS = "routes.duration,routes.distanceMeters,routes.legs.steps.travelMode,routes.legs.steps.staticDuration,routes.legs.steps.transitDetails"
BIG_TIMES = ["07:30", "09:00", "12:00", "15:00", "18:00", "21:00"]
# FREE-TIER SAFETY. Google gives each billing account a free monthly allowance per SKU: 5,000 (Pro) or 10,000
# (Essentials) requests; India-billed accounts get 35,000 / 70,000. We assume the worst case (transit billed as Pro,
# non-India account) and stop at 4,500 calls a month. Every call is counted in data/google_calls_count.json, across
# runs. Also set a daily quota in Google Cloud (README) so Google itself refuses calls past the free amount.
MONTHLY_CAP = 4500
COUNT_FILE = config.DATA / "google_calls_count.json"
LEGS_JSONL = config.DATA / "google_legs.jsonl"  # every Google bus leg (line, stops, scheduled times) for leg-level scoring
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def api_key() -> str:
    k = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    env = ROOT / ".env"
    if not k and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("GOOGLE_MAPS_API_KEY="):
                k = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not k:
        sys.exit("No key: put GOOGLE_MAPS_API_KEY=... in .env at the repo root (it is gitignored).")
    return k


def next_departure(weekday: str, hhmm: str) -> dt.datetime:
    now = dt.datetime.now(IST)
    h, m = (int(x) for x in hhmm.strip()[:5].split(":"))
    want = DAYS.index(weekday.strip().lower()) if weekday.strip().lower() in DAYS else 1
    d = now.date() + dt.timedelta(days=(want - now.weekday()) % 7)
    t = dt.datetime(d.year, d.month, d.day, h, m, tzinfo=IST)
    return t if t > now + dt.timedelta(minutes=5) else t + dt.timedelta(days=7)


def make_big(n: int, seed: int = 7) -> Path:
    """n OD pairs between real DTC bus stops, 3-20 km apart (straight line), spread over weekdays and 6 times."""
    import math
    import random
    from app.gtfs import find_gtfs_dir
    st = list(csv.DictReader(open(find_gtfs_dir() / "stops.txt", encoding="utf-8-sig")))
    st = [(s["stop_name"], float(s["stop_lat"]), float(s["stop_lon"])) for s in st if s.get("stop_lat")]
    rnd, rows = random.Random(seed), []
    while len(rows) < n:
        a, b = rnd.sample(st, 2)
        km = 111.0 * math.hypot(a[1] - b[1], (a[2] - b[2]) * math.cos(math.radians(28.6)))
        if 3 <= km <= 20:
            i = len(rows)
            rows.append([a[0], a[1], a[2], b[0], b[1], b[2], DAYS[i % 7], BIG_TIMES[(i // 7) % 6], "", ""])
    out = config.DATA / "google_big_template.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["origin_name", "origin_lat", "origin_lon", "dest_name", "dest_lat", "dest_lon", "weekday",
                    "depart_time", "google_minutes", "google_routes"])
        w.writerows(rows)
    print(f"{n} OD pairs -> {out}")
    return out


def ask(key: str, r: dict, dep: dt.datetime) -> tuple[float, str]:
    body = {"origin": {"location": {"latLng": {"latitude": float(r["origin_lat"]), "longitude": float(r["origin_lon"])}}},
            "destination": {"location": {"latLng": {"latitude": float(r["dest_lat"]), "longitude": float(r["dest_lon"])}}},
            "travelMode": "TRANSIT",
            "departureTime": dep.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "transitPreferences": {"allowedTravelModes": ["BUS"]}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Goog-Api-Key": key,
                                          "X-Goog-FieldMask": FIELDS})
    with urllib.request.urlopen(req, timeout=30) as resp:
        js = json.load(resp)
    if not js.get("routes"):
        return float("nan"), "no route"
    rt = js["routes"][0]
    with open(LEGS_JSONL, "a", encoding="utf-8") as f:
        f.write(json.dumps({"origin": r["origin_name"], "dest": r["dest_name"], "weekday": r["weekday"],
                            "depart_time": r["depart_time"], "asked_for": dep.isoformat(), "route": rt}) + "\n")
    lines = [s["transitDetails"]["transitLine"].get("nameShort", "?") for lg in rt.get("legs", [])
             for s in lg.get("steps", []) if s.get("travelMode") == "TRANSIT" and s.get("transitDetails")]
    return round(int(rt["duration"].rstrip("s")) / 60, 1), " + ".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", default=str(config.DATA / "google_benchmark_template.csv"))
    ap.add_argument("--out", default=str(config.GOOGLE_CSV))
    ap.add_argument("--limit", type=int, default=0, help="max API calls this run (0 = all)")
    ap.add_argument("--monthly-cap", type=int, default=MONTHLY_CAP,
                    help="hard stop: total API calls this calendar month from this PC (see FREE-TIER note at top)")
    ap.add_argument("--make-big", type=int, default=0, help="write data/google_big_template.csv with N OD pairs and stop")
    a = ap.parse_args()
    if a.make_big:
        return make_big(a.make_big)
    key = api_key()
    src = Path(a.template) if Path(a.template).exists() else Path(a.out)
    if not src.exists():
        sys.exit("No template: run  python scripts/05_google_compare.py --make-template  first.")
    rows = list(csv.DictReader(open(src, encoding="utf-8")))
    if Path(a.out).exists() and src != Path(a.out):  # resume: carry over answers already fetched
        k = lambda r: (r["origin_name"], r["origin_lat"], r["dest_name"], r["dest_lat"], r["weekday"], r["depart_time"])
        done = {k(r): r for r in csv.DictReader(open(a.out, encoding="utf-8")) if (r.get("google_minutes") or r.get("google_routes"))}
        for r in rows:
            if k(r) in done:
                for c in ("google_minutes", "google_routes", "google_depart_iso"):
                    r[c] = done[k(r)].get(c, "")
        print(f"resumed {sum(k(r) in done for r in rows)} rows already fetched")
    cols = list(rows[0].keys()) + [c for c in ("google_depart_iso",) if c not in rows[0]]
    month = dt.datetime.now(IST).strftime("%Y-%m")
    counts = json.loads(COUNT_FILE.read_text()) if COUNT_FILE.exists() else {}
    used = counts.get(month, 0)
    print(f"API calls used this month (this PC): {used} of cap {a.monthly_cap}")

    def write_out():
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

    calls = 0
    for r in rows:
        if (r.get("google_minutes") or "").strip() or (r.get("google_routes") or "") == "no route":
            continue
        if a.limit and calls >= a.limit:
            break
        if used >= a.monthly_cap:
            print(f"STOP: monthly cap {a.monthly_cap} reached (free-tier safety). Nothing more is called this month.")
            break
        dep = next_departure(r["weekday"], r["depart_time"])
        used += 1  # count before calling, so a crash can never under-count
        counts[month] = used
        COUNT_FILE.write_text(json.dumps(counts))
        try:
            mins, routes = ask(key, r, dep)
        except urllib.error.HTTPError as e:
            print(f"HTTP {e.code}: {e.read().decode()[:400]}\nStopping; answers so far are saved.")
            break
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"network error ({e}); stopping, answers so far are saved. Re-run to resume.")
            break
        calls += 1
        if calls % 100 == 0:
            write_out()
        r["google_minutes"] = "" if mins != mins else mins
        r["google_routes"], r["google_depart_iso"] = routes, dep.isoformat()
        print(f"{calls:3d}  {r['origin_name']} -> {r['dest_name']} {r['depart_time']}: {mins} min  {routes}")
        time.sleep(0.2)
    write_out()
    print(f"month total {used}/{a.monthly_cap}.  {calls} calls; filled {sum(1 for r in rows if (r.get('google_minutes') or '').strip())}/{len(rows)} -> {a.out}")


if __name__ == "__main__":
    main()
