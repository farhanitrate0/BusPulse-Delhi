"""Live features on top of the bus feed (GTFS-RT, or the replay day as a stand-in).

* next_buses(): the real buses approaching a boarding stop: how many stops away, when they reach it, and
  whether you can still catch them ("leave in X min").
* congestion(): stretches where several live buses run far slower than the model's usual time for this hour
  ("buses as traffic sensors").
"""
from __future__ import annotations

import math
import re

import numpy as np

MATCH_M = 250          # a bus within this distance of a pattern stop is "at" that stop
LOOKBACK_STOPS = 20    # how far up the route we look for approaching buses
MAX_ETA_S = 45 * 60


def _base(route: str) -> str:
    """Route without its direction suffix: feed names come from route_id, so 502DOWN buses may be named 502UP."""
    return re.sub(r"\s*(UP|DOWN)$", "", str(route).strip().upper())


def _dist_m(lat1, lon1, lat2, lon2):
    k = math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot((lat2 - lat1) * 111_195.0, (lon2 - lon1) * 111_195.0 * k)


def _bearing(lat1, lon1, lat2, lon2):
    k = math.cos(math.radians(lat1))
    return (math.degrees(math.atan2((lon2 - lon1) * k, lat2 - lat1)) + 360) % 360


def next_buses(pl, vehicles: list[list], p: int, bpos: int, dt: int, now_tod: float, reach_s: float,
               k: int = 3) -> list[dict]:
    """Buses of pattern p heading to its stop bpos, soonest first.

    vehicles: [[lat, lon, route, bearing, moving, id], ...]; reach_s: seconds until the rider reaches the stop.
    """
    P = pl.pat[p]
    name = _base(P["name"])
    stops = P["stops"]
    j0 = max(0, bpos - LOOKBACK_STOPS)
    sll = [pl.stop_ll[s] for s in stops[j0: bpos + 1]]
    pairs = pl.pat_pairs[p]
    off = pl.pat_off[p]
    tt = pl.tt
    # time from each candidate stop j to the boarding stop (model run + dwell at this hour)
    to_b = [0.0] * (bpos - j0 + 1)
    acc, t = 0.0, now_tod
    for j in range(bpos - 1, j0 - 1, -1):
        pi = int(pairs[j])
        if pi >= 0:
            r = float(tt.run(pi, dt, t)) + (float(tt.dwell(pi, dt, t)) if j < bpos - 1 else 0.0)
        else:
            r = float(off[j + 1] - off[j])
        if not np.isfinite(r) or r <= 0:
            r = max(float(off[j + 1] - off[j]), 30.0)
        acc += r
        to_b[j - j0] = acc
    out = []
    for v in vehicles:
        if _base(v[2]) != name:
            continue
        lat, lon, brg = float(v[0]), float(v[1]), float(v[3])
        best = None
        for i, (a, b) in enumerate(sll):
            d = _dist_m(lat, lon, a, b)
            if d < MATCH_M and (best is None or d < best[1]):
                best = (i, d)
        if best is None:
            continue
        i = best[0]
        j = j0 + i
        # direction check: the bus must point along the pattern (rules out the return trip on the same road)
        if j < bpos and bool(v[4]):
            a2, b2 = sll[i + 1]
            diff = abs((brg - _bearing(sll[i][0], sll[i][1], a2, b2) + 180) % 360 - 180)
            if diff > 100:
                continue
        eta = to_b[i]
        if eta > MAX_ETA_S:
            continue
        out.append({"bus_id": str(v[5]), "stops_away": bpos - j, "eta_s": round(eta),
                    "eta_min": round(eta / 60, 1), "catchable": bool(eta >= reach_s),
                    "lat": round(lat, 5), "lon": round(lon, 5)})
    out.sort(key=lambda x: x["eta_s"])
    seen, uniq = set(), []
    for o in out:
        if o["bus_id"] not in seen:
            seen.add(o["bus_id"])
            uniq.append(o)
    return uniq[:k]


def annotate_next_bus(pl, res: dict, vehicles: list[list], dt: int, now_tod: float, source: str):
    """Adds option['next_bus'] (first bus leg) and option['leave_in_min'] to a 'leave now' plan result."""
    for o in res.get("options", []):
        reach = 0.0
        for L in o["legs"]:
            if L["type"] != "bus":
                reach += L.get("duration_s", 0)
                continue
            # bus index of the boarding stop within its pattern
            p = L["pattern"]
            stops = pl.pat[p]["stops"]
            sid = L["board_stop"]["stop_id"]
            try:
                bpos = list(stops).index(sid)
            except ValueError:
                break
            buses = next_buses(pl, vehicles, p, bpos, dt, now_tod, reach)
            catch = next((b for b in buses if b["catchable"]), None)
            o["next_bus"] = {"route": L["route"], "stop": L["board_stop"]["name"], "source": source,
                             "buses": buses, "catch": catch}
            if catch is not None:
                o["leave_in_min"] = max(0, int((catch["eta_s"] - reach) // 60))
            break


def congestion(tt, g, feed, dt: int, now_tod: float, min_buses: int = 3, ratio: float = 2.0,
               min_excess_s: float = 45.0, limit: int = 60) -> list[dict]:
    """Stretches where >= min_buses live buses took >= ratio x the usual time (and >= min_excess_s longer)."""
    if feed is None:
        return []
    from app.gtfs import pair_paths
    pp = pair_paths()
    out = []
    for pi, (med, n) in feed.snapshot(now_tod).items():
        if n < min_buses:
            continue
        base = float(tt.run(pi, dt, now_tod))
        if not np.isfinite(base) or base <= 0:
            continue
        if med >= ratio * base and med - base >= min_excess_s:
            a, b = g["pairs"][pi]
            dist = float(tt.dist[pi])
            out.append({"pair": int(pi), "buses": int(n), "observed_s": round(med), "usual_s": round(base),
                        "ratio": round(med / base, 2), "excess_s": round(med - base),
                        "speed_kmh": round(dist / med * 3.6, 1), "usual_kmh": round(dist / base * 3.6, 1),
                        "from": [round(float(g["cl_lat"][a]), 5), round(float(g["cl_lon"][a]), 5)],
                        "to": [round(float(g["cl_lat"][b]), 5), round(float(g["cl_lon"][b]), 5)],
                        "road": pp.get(int(pi))})
    out.sort(key=lambda x: -x["excess_s"] * x["buses"])
    return out[:limit]
