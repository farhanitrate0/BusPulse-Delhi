"""U1: "Checked on real buses" badge. Serves the badge JS/CSS, the headline numbers
(web/feat_u1_stats.json, edit that file to update) and a per-route real check from
share/benchmark_294_trip_days_real.csv. Register with: feat_u1.register(app)."""
import csv
import json
from pathlib import Path

from fastapi import Query
from fastapi.responses import FileResponse, JSONResponse

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
BENCH = ROOT / "share" / "benchmark_294_trip_days_real.csv"
_cache = {}


def _f(x):
    try:
        return float(x) if x not in ("", None) else None
    except ValueError:
        return None


def _norm(s):
    return " ".join((s or "").lower().split())


def _rows():
    if "rows" not in _cache:
        rows = []
        if BENCH.exists():
            with open(BENCH, newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
        # Phase 1 door-to-door estimates (WAIT2, October model) replace the old ones where the trip-day was re-run,
        # so this badge matches the Accuracy page and web/feat_u1_stats.json
        p1 = ROOT / "share" / "combo97_wait2.csv"
        if p1.exists():
            with open(p1, newline="", encoding="utf-8") as fh:
                new = {(r["origin"], r["dest"], r["day"]): r["new_min"] for r in csv.DictReader(fh)}
            for r in rows:
                k = (r["origin"], r["dest"], r["day"])
                if k in new and r.get("real_door_to_door_min"):
                    r["ours_min"] = new[k]
        _cache["rows"] = rows
    return _cache["rows"]


def route_check(frm, to):
    """Real-trip check for one origin/destination pair, or None if not in the benchmark."""
    a, b = _norm(frm), _norm(to)
    if not a or not b:
        return None
    hits = [r for r in _rows() if _norm(r["origin"]) == a and _norm(r["dest"]) == b]
    if not hits:
        return None
    trips = []
    for r in hits:
        real, ours, goo = _f(r["real_door_to_door_min"]), _f(r["ours_min"]), _f(r["google_min"])
        ride_real, ride_ours = _f(r["actual_ride_min"]), _f(r["ours_ride_min"])
        t = {"day": r["day"], "time": r["time"]}
        if real:
            t.update(kind="door", real=real, ours=ours, google=goo)
        elif ride_real and ride_ours:
            t.update(kind="ride", real=ride_real, ours=ride_ours)
        else:
            continue
        t["ours_err"] = round(abs(t["ours"] - t["real"]) / t["real"] * 100, 1) if t.get("ours") else None
        t["google_err"] = round(abs(t["google"] - t["real"]) / t["real"] * 100, 1) if t.get("google") else None
        trips.append(t)
    return {"origin": hits[0]["origin"], "dest": hits[0]["dest"], "trips": trips} if trips else None


def register(app):
    @app.get("/feat_u1.js", include_in_schema=False)
    def _u1_js():
        return FileResponse(WEB / "feat_u1.js", media_type="application/javascript")

    @app.get("/feat_u1.css", include_in_schema=False)
    def _u1_css():
        return FileResponse(WEB / "feat_u1.css", media_type="text/css")

    @app.get("/feat_u1/stats", tags=["accuracy"], summary="Real-bus accuracy check (headline and per route)")
    def _u1_stats(frm: str = Query("", alias="from"), to: str = Query("")):
        try:
            stats = json.loads((WEB / "feat_u1_stats.json").read_text(encoding="utf-8"))
        except Exception:
            stats = {}
        return JSONResponse({"stats": stats, "route": route_check(frm, to)},
                            headers={"Cache-Control": "no-cache"})
