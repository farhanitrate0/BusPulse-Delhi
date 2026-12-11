"""U3: "Traffic now vs usual" for the bus legs of a planned trip.

For every stretch (stop to stop) of each bus leg we compare what live buses took in the last
LIVE_WINDOW_S (median, the same snapshot the live blend uses) with the usual time from the October model
for this day type and hour. Read-only: it never changes the plan or the model numbers.

GET /api/traffic_now?legs=<pattern>:<board stop_id>:<alight stop_id>[;...]
Register with one line in app/api.py:  from app import feat_u3 as _fu3; _fu3.register(app)
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np

import config

WEB = Path(__file__).resolve().parents[1] / "web"
MIN_RUN_S = 10.0          # ignore degenerate stretches
SLOW_MIN, HEAVY_MIN = 1.0, 3.0   # extra minutes for "slower" / "heavy"
SLOW_RATIO, HEAVY_RATIO = 1.10, 1.40


def _status(delta_s: float, ratio: float) -> str:
    m = delta_s / 60
    if m >= HEAVY_MIN and ratio >= HEAVY_RATIO:
        return "heavy"
    if m >= SLOW_MIN and ratio >= SLOW_RATIO:
        return "slower"
    if m <= -SLOW_MIN and ratio <= 1 / SLOW_RATIO:
        return "faster"
    return "normal"


def _leg(pl, tt, snap: dict, p: int, board: str, alight: str, dt: int, now: float) -> dict:
    stops = [str(s) for s in pl.pat[p]["stops"]]
    bpos = stops.index(board)
    apos = stops.index(alight, bpos + 1)
    pairs = pl.pat_pairs[p]
    route = str(pl.pat[p]["name"])
    obs = usual = 0.0
    n_cov, worst = 0, None
    for j in range(bpos, apos):
        pi = int(pairs[j])
        if pi < 0 or pi not in snap:
            continue
        med, n = snap[pi]
        base = float(tt.run(pi, dt, now))
        if not np.isfinite(base) or base < MIN_RUN_S or not np.isfinite(med) or med <= 0:
            continue
        n_cov += 1
        obs += med
        usual += base
        d = med - base
        if worst is None or d > worst["extra_s"]:
            worst = {"from": pl.stop_name[pl.pat[p]["stops"][j]], "to": pl.stop_name[pl.pat[p]["stops"][j + 1]],
                     "extra_s": round(d), "observed_s": round(med), "usual_s": round(base), "buses": int(n)}
    out = {"route": route, "pattern": p, "stretches": apos - bpos, "stretches_live": n_cov}
    if n_cov == 0:
        return {**out, "status": "none"}
    delta = obs - usual
    return {**out, "status": _status(delta, obs / usual), "extra_s": round(delta), "extra_min": round(delta / 60),
            "observed_s": round(obs), "usual_s": round(usual), "worst": worst}


def traffic_now(legs: str):
    from app import handlers as H
    t = time.time()
    sec = int((t + config.IST_OFFSET_S) % 86400)
    res = {"time": f"{sec // 3600:02d}:{sec % 3600 // 60:02d}", "mode": "off", "source": None,
           "status": "none", "legs": []}
    try:
        s = H.state()
        pl, tt = s["planner"], s["tt"]
        feed = tt.live
        res["mode"] = "gtfs-rt" if s.get("rt") is not None else ("replay" if feed is not None else "off")
        res["source"] = "GTFS-RT feed" if s.get("rt") is not None else getattr(feed, "label", None)
        dt = config.daytype_of(time.strftime("%Y-%m-%d", time.gmtime(t + config.IST_OFFSET_S)))
        snap = feed.snapshot(sec) if feed is not None else {}
    except Exception as e:  # noqa: BLE001  (feed or model trouble: show "no live buses", never fail)
        res["note"] = f"live data unavailable: {type(e).__name__}"
        return 200, res
    for part in str(legs or "").split(";")[:8]:
        bits = part.split(":")
        if len(bits) != 3:
            continue
        try:
            res["legs"].append(_leg(pl, tt, snap, int(bits[0]), bits[1], bits[2], dt, sec))
        except Exception as e:  # noqa: BLE001
            res["legs"].append({"pattern": bits[0], "status": "none", "note": type(e).__name__})
    live = [L for L in res["legs"] if L["status"] != "none"]
    if live:
        obs, usual = sum(L["observed_s"] for L in live), sum(L["usual_s"] for L in live)
        delta = obs - usual
        res.update(status=_status(delta, obs / usual), extra_s=round(delta), extra_min=round(delta / 60),
                   worst=max((L["worst"] for L in live), key=lambda w: w["extra_s"]))
    return 200, res


def register(app):
    """Adds the endpoint and the page script to the FastAPI app."""
    from fastapi.responses import FileResponse, JSONResponse

    @app.get("/api/traffic_now", tags=["live"], summary="Traffic now vs usual on the bus legs of a trip")
    def _traffic_now(legs: str = ""):
        code, body = traffic_now(legs)
        return JSONResponse(body, status_code=code)

    @app.get("/feat_u3.js", include_in_schema=False)
    def _feat_u3_js():
        return FileResponse(WEB / "feat_u3.js", media_type="application/javascript")
