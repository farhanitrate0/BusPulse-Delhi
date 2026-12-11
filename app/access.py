"""Ramp checker: step-free (wheelchair) access flags for planner options.

What the data says (checked 7 Dec 2026):
- Bus GTFS trips.txt has wheelchair_accessible = 0 ("no information") on all 80,357 trips, so no bus flag here is
  confirmed by the operator. We use the October tickets' AC share per route (app/route_ac.json): AC buses in Delhi are
  low-floor, so AC routes are "likely"; non-AC, mixed and unknown routes are "check" (ramp not confirmed).
- Walks longer than LONG_WALK_M are flagged "hard" (footpaths are often broken; no footpath data).
- Metro: DMRC accessibility data in GTFS Pathways format (ALLDATA/pathways.zip, Transport Stack open data):
  220 stations, gates linked to lifts. Reduced by build_metro_access() into app/metro_access.json. When the first or
  last bus stop is within METRO_NEAR_M of a station, the walk leg gets a note naming the gates that have a lift.

Levels per leg: "ok" (no barrier known), "likely" (probably step-free, not confirmed), "check", "hard".
The option badge is the worst leg level ("ok" legs are ignored; all-ok gives "likely").
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
import zipfile
from pathlib import Path

from app.fares import route_ac_share

LONG_WALK_M = 500
METRO_NEAR_M = 300
ORDER = {"ok": 0, "likely": 1, "check": 2, "hard": 3}
JSON_PATH = Path(__file__).with_name("metro_access.json")

_METRO: list | None = None


def _gate_label(name: str) -> str:
    m = re.search(r"(\d+[A-Z]?)", name)
    return m.group(1) if m else name


def _coord(v: str) -> float | None:
    """Decimal degrees, or degrees/minutes/seconds text like 28 27' 33.37" N (some rows in pathways.zip)."""
    try:
        return float(v)
    except ValueError:
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", v)]
        if not nums:
            return None
        deg = nums[0] + (nums[1] / 60 if len(nums) > 1 else 0) + (nums[2] / 3600 if len(nums) > 2 else 0)
        return -deg if re.search(r"[SW]", v) else deg


def build_metro_access(zip_path: Path, out: Path = JSON_PATH) -> int:
    """Reduce pathways.zip to [{name, lat, lon, gates_lift: [...], lifts: n}] per station."""
    zf = zipfile.ZipFile(zip_path)
    rd = lambda n: list(csv.DictReader(io.TextIOWrapper(zf.open(n), "utf-8")))  # noqa: E731
    stops, pws = rd("stops.txt"), rd("pathways.txt")
    by_id = {s["stop_id"]: s for s in stops}
    lift_gates: dict[str, set] = {}
    for p in pws:
        if p["pathway_mode"] != "5":
            continue
        for a, b in ((p["from_stop_id"], p["to_stop_id"]), (p["to_stop_id"], p["from_stop_id"])):
            sa = by_id.get(a)
            if sa and "_gate_" in a and sa.get("wheelchair_boarding") == "1" and "_lift_" in b:
                lift_gates.setdefault(sa["parent_station"], set()).add(_gate_label(sa["stop_name"]))
    res = []
    for s in stops:
        if s["location_type"] != "1":
            continue
        sid = s["stop_id"]
        lifts = sum(1 for x in stops if x["parent_station"] == sid and "_lift_" in x["stop_id"])
        gates = sorted(lift_gates.get(sid, ()), key=lambda g: (len(g), g))
        lat, lon = _coord(s["stop_lat"]), _coord(s["stop_lon"])
        if lat is None or lon is None or not (28 < lat < 29.5 and 76.5 < lon < 78):
            continue
        res.append({"name": s["stop_name"].title(), "lat": round(lat, 6), "lon": round(lon, 6),
                    "gates_lift": gates, "lifts": lifts})
    out.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(res)


def metro_stations() -> list:
    global _METRO
    if _METRO is None:
        _METRO = json.loads(JSON_PATH.read_text(encoding="utf-8")) if JSON_PATH.exists() else []
    return _METRO


def _dist_m(lat1, lon1, lat2, lon2) -> float:
    k = math.cos(math.radians((lat1 + lat2) / 2))
    return 111_195 * math.hypot(lat2 - lat1, (lon2 - lon1) * k)


def near_metro(lat: float, lon: float) -> dict | None:
    best = None
    for s in metro_stations():
        d = _dist_m(lat, lon, s["lat"], s["lon"])
        if d <= METRO_NEAR_M and s["gates_lift"] and (best is None or d < best[0]):
            best = (d, s)
    if not best:
        return None
    s = best[1]
    return {"station": s["name"], "gates": s["gates_lift"], "lifts": s["lifts"], "distance_m": round(best[0])}


def bus_access(route: str) -> dict:
    share = route_ac_share(route)
    if share is not None and share >= 0.8:
        return {"level": "likely", "reason": "ac_low_floor"}
    if share is not None and share <= 0.2:
        return {"level": "check", "reason": "non_ac"}
    return {"level": "check", "reason": "mixed" if share is not None else "unknown"}


def walk_access(L: dict) -> dict:
    d = L.get("distance_m", 0)
    out = {"level": "hard", "reason": "long_walk"} if d > LONG_WALK_M else {"level": "ok", "reason": "short_walk"}
    stop = L.get("to_stop") if L.get("kind") == "access" else L.get("from_stop") if L.get("kind") == "egress" else None
    if stop and "lat" in stop:
        m = near_metro(stop["lat"], stop["lon"])
        if m:
            out["metro"] = m
    return out


def add_access(option: dict) -> dict:
    """Put "access" on every leg and an overall "access" badge on the option."""
    worst = "ok"
    for L in option["legs"]:
        a = bus_access(L.get("route", "")) if L["type"] == "bus" else walk_access(L)
        L["access"] = a
        if ORDER[a["level"]] > ORDER[worst]:
            worst = a["level"]
    option["access"] = {"level": "likely" if worst == "ok" else worst, "confirmed": False,
                        "long_walk_m": LONG_WALK_M}
    return option


if __name__ == "__main__":  # python -m app.access <path to pathways.zip>
    import sys
    print(build_metro_access(Path(sys.argv[1])), "stations ->", JSON_PATH)
