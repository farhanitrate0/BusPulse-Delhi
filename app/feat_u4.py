"""Feature U4: "Next bus" panel for a planned trip.

GET /live/next_bus?pattern=P&stop_id=S&reach_s=R
    The next 2-3 live buses of pattern P heading to stop S (reuses livefeat.next_buses), with a
    "leave in X min" for a rider who needs R seconds to walk to the stop.
GET /feat_u4.js, /feat_u4.css
    The panel's script and style (kept in their own files so index.html only gains one line).
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, JSONResponse

import config
from app import handlers as H
from app.livefeat import next_buses

router = APIRouter()
WEB = config.ROOT / "web"


def next_bus(pattern: int, stop_id: str, reach_s: float = 0.0, k: int = 3) -> tuple[int, dict]:
    s = H.state()
    pl = s["planner"]
    if not (0 <= pattern < len(pl.pat)):
        return 400, {"error": "bad_request", "message": "unknown pattern"}
    stops = [str(x) for x in pl.pat[pattern]["stops"]]
    if str(stop_id) not in stops:
        return 400, {"error": "bad_request", "message": "stop is not on this pattern"}
    bpos = stops.index(str(stop_id))
    t = time.time()
    veh, src, sec = H._now_vehicles(t)
    ist_day = time.strftime("%Y-%m-%d", time.gmtime(t + config.IST_OFFSET_S))
    dt = config.daytype_of(ist_day)
    mode = "gtfs-rt" if s.get("rt") is not None else ("replay" if src else "off")
    # The feed has no heading: a bus gets one only once it has moved between two polls (else -1). A bus with
    # no heading yet (e.g. standing at a stop) is kept only if its feed route name matches this direction
    # exactly, and then skips livefeat's heading check (it would compare against -1 and drop it at random).
    pname = str(pl.pat[pattern]["name"]).strip().upper()
    veh = [v if float(v[3]) >= 0 else [*v[:4], False, *v[5:]] for v in veh
           if float(v[3]) >= 0 or str(v[2]).strip().upper() == pname]
    buses = next_buses(pl, veh, pattern, bpos, dt, sec, max(0.0, float(reach_s)), k) if veh else []
    for b in buses:
        b["leave_in_min"] = int((b["eta_s"] - reach_s) // 60)
    return 200, {"mode": mode, "source": src, "vehicles_seen": len(veh), "route": pl.pat[pattern]["name"],
                 "time": f"{sec // 3600:02d}:{sec % 3600 // 60:02d}", "reach_s": round(reach_s), "buses": buses}


@router.get("/live/next_bus", tags=["live"], summary="Next live buses to a boarding stop, with 'leave in X min'")
def live_next_bus(pattern: int, stop_id: str, reach_s: float = Query(0.0, ge=0), k: int = Query(3, ge=1, le=5)):
    code, body = next_bus(pattern, stop_id, reach_s, k)
    return JSONResponse(body, status_code=code)


@router.get("/feat_u4.js", include_in_schema=False)
def _js():
    return FileResponse(WEB / "feat_u4.js", media_type="application/javascript")


@router.get("/feat_u4.css", include_in_schema=False)
def _css():
    return FileResponse(WEB / "feat_u4.css", media_type="text/css")
