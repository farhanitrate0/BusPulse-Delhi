"""Metro option for the journey planner (Farhan's request #5: "add metro routes in PS1").

Data: DMRC static GTFS from Transport Stack open data (ALLDATA/dmrc_static_gtfs_v1.zip): 262 stations, 36 line
directions, 5,438 timetabled trips for weekday / Saturday / Sunday. build() reduces it to app/metro_tt.npz
(about 1 MB, shipped with the app; ALLDATA itself is local only). Rebuild: python -m app.metro ALLDATA/dmrc_static_gtfs_v1.zip

Search: earliest arrival over the timetable (connection scan). The trip starts with a walk, or an e-rickshaw when
the nearest station is too far to walk, to one of the closest stations; line changes cost INTERCHANGE_S at the same
station or a short walk between stations within FOOTPATH_M; the trip ends the same way at the destination.
Metro times are timetable times (DMRC runs close to its timetable); they are not learned from GPS like the bus times.

Fare: DMRC distance slabs (Aug 2025 revision), by the distance ridden. Labelled as an estimate: DMRC charges by the
shortest path between the two stations and has lower Sunday and smart-card fares.
"""
from __future__ import annotations

import csv
import io
import math
import zipfile
from array import array
from pathlib import Path

import numpy as np

NPZ = Path(__file__).with_name("metro_tt.npz")

WALK_SPEED_MS = 1.25
WALK_DETOUR = 1.3
WALK_MAX_M = 1200            # walk to a station up to this straight-line distance
FEEDER_MAX_M = 4000          # beyond the walk limit, take an e-rickshaw up to this distance
FEEDER_SPEED_MS = 12 / 3.6   # e-rickshaw in city traffic
FEEDER_WAIT_S = 180          # time to find one
N_NEAR = 4                   # stations tried at each end
ENTRY_S = 180                # gate, security and platform at the start
EXIT_S = 120                 # platform to street at the end
INTERCHANGE_S = 300          # line change at the same station
FOOTPATH_M = 350             # stations this close are linked by a walk

# (upper km bound, fare in Rs), weekdays and Saturdays
FARES = [(2, 11), (5, 21), (12, 32), (21, 43), (32, 54), (math.inf, 64)]
FARE_SOURCE = "DMRC fare slabs, Aug 2025 revision (estimate: Sunday and smart-card fares are lower)"

LINE_COLOURS = {"RED": "#d32f2f", "YELLOW": "#f2b600", "BLUE": "#1e5bc6", "GREEN": "#2e9e44", "VIOLET": "#7b3fa0",
                "PINK": "#e86aa6", "MAGENTA": "#b0287a", "GRAY": "#7d8790", "ORANGE/AIRPORT": "#f08a24",
                "AQUA": "#1fb5c9", "RAPID": "#4a6fa5"}
SERVICES = ["weekday", "saturday", "sunday"]   # same order as config.DAYTYPES


def _hms(s: str) -> int:
    h, m, x = s.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + int(x)


def _hav(lat1, lon1, lat2, lon2):
    r = math.pi / 180
    a = (np.sin((lat2 - lat1) * r / 2) ** 2
         + np.cos(lat1 * r) * np.cos(lat2 * r) * np.sin((lon2 - lon1) * r / 2) ** 2)
    return 2 * 6371000 * np.arcsin(np.sqrt(a))


def build(zip_path: Path) -> int:
    z = zipfile.ZipFile(zip_path)

    def rows(name):
        return list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="latin-1")))

    stops = rows("stops.txt")
    sid = {s["stop_id"]: i for i, s in enumerate(stops)}
    routes = {r["route_id"]: r for r in rows("routes.txt")}
    rlist = sorted(routes)
    rix = {r: i for i, r in enumerate(rlist)}
    trips = {t["trip_id"]: t for t in rows("trips.txt")}
    st = {}
    for r in rows("stop_times.txt"):
        st.setdefault(r["trip_id"], []).append(r)
    # connections: (dep, arr, from, to, trip, dist_m, service, route)
    con = []
    tlist = sorted(st, key=lambda x: int(x) if x.isdigit() else x)
    for ti, tid in enumerate(tlist):
        seq = sorted(st[tid], key=lambda r: int(r["stop_sequence"]))
        tr = trips[tid]
        sv = SERVICES.index(tr["service_id"]) if tr["service_id"] in SERVICES else 0
        for a, b in zip(seq[:-1], seq[1:]):
            d = float(b["shape_dist_traveled"] or 0) - float(a["shape_dist_traveled"] or 0)
            con.append((_hms(a["departure_time"]), _hms(b["arrival_time"]), sid[a["stop_id"]], sid[b["stop_id"]],
                        ti, max(d, 0.0), sv, rix[tr["route_id"]]))
    c = np.array(con, dtype=np.float64)
    c = c[np.lexsort((c[:, 1], c[:, 0]))]
    names = [r["route_long_name"] for r in (routes[x] for x in rlist)]
    np.savez_compressed(
        NPZ, dep=c[:, 0].astype(np.int32), arr=c[:, 1].astype(np.int32), frm=c[:, 2].astype(np.int16),
        to=c[:, 3].astype(np.int16), trip=c[:, 4].astype(np.int32), dist=c[:, 5].astype(np.float32),
        svc=c[:, 6].astype(np.int8), route=c[:, 7].astype(np.int16),
        lat=np.array([float(s["stop_lat"]) for s in stops]), lon=np.array([float(s["stop_lon"]) for s in stops]),
        stop_name=np.array([s["stop_name"].strip() for s in stops]), route_name=np.array(names))
    return len(c)


class _Cons:
    """Connections stored as 7 typed int arrays (about 1 MB per day type instead of ~30 MB of tuples)."""
    def __init__(self, cols):
        self.c = cols

    def __len__(self):
        return len(self.c[0])

    def __getitem__(self, k):
        c = self.c
        return c[0][k], c[1][k], c[2][k], c[3][k], c[4][k], c[5][k], c[6][k]


class Metro:
    def __init__(self, path: Path = NPZ):
        z = np.load(path, allow_pickle=False)
        self.lat, self.lon = z["lat"], z["lon"]
        self.stop_name = [str(x) for x in z["stop_name"]]
        self.route_name = [str(x) for x in z["route_name"]]
        self._path = path
        self._svc = None                      # (day type, dep array, connection list): one day type in memory
        n = len(self.lat)
        self.foot = [[] for _ in range(n)]
        for i in range(n):
            d = _hav(self.lat[i], self.lon[i], self.lat, self.lon)
            for j in np.nonzero((d > 0) & (d <= FOOTPATH_M))[0]:
                self.foot[i].append((int(j), float(d[j]) * WALK_DETOUR / WALK_SPEED_MS + 60))

    def _service(self, dt: int):
        """Connections of one day type as plain tuples (the scan loop is pure Python). Only the last day type
        asked for is kept, so the server holds about a third of the timetable."""
        if self._svc is None or self._svc[0] != dt:
            self._svc = None
            with np.load(self._path, allow_pickle=False) as z:
                m = z["svc"] == dt
                cols = [array("i", z[k][m].astype(np.int32).tobytes()) for k in
                        ("dep", "arr", "frm", "to", "trip", "dist", "route")]
            self._svc = (dt, np.frombuffer(cols[0], np.int32), _Cons(cols))
        return self._svc[1], self._svc[2]

    # ------------------------------------------------------------------ helpers
    def line_info(self, r: int) -> dict:
        full = self.route_name[r]
        colour, _, rest = full.partition("_")
        return {"line": colour.title().replace("/Airport", " (Airport)"), "colour": LINE_COLOURS.get(colour, "#555"),
                "headsign": rest.split(" to ")[-1].strip() if " to " in rest else rest}

    def ends(self, lat: float, lon: float) -> list[tuple[int, float, float, str]]:
        """Nearest stations: (station, seconds to reach, straight-line metres, 'walk' | 'erickshaw')."""
        d = _hav(lat, lon, self.lat, self.lon)
        out = []
        for i in np.argsort(d)[:N_NEAR]:
            m = float(d[i])
            if m <= WALK_MAX_M:
                out.append((int(i), m * WALK_DETOUR / WALK_SPEED_MS, m, "walk"))
            elif m <= FEEDER_MAX_M:
                out.append((int(i), FEEDER_WAIT_S + m * WALK_DETOUR / FEEDER_SPEED_MS, m, "erickshaw"))
        return out

    def _stop(self, i: int) -> dict:
        return {"name": self.stop_name[i], "lat": round(float(self.lat[i]), 6), "lon": round(float(self.lon[i]), 6)}

    # ------------------------------------------------------------------ search
    def route(self, olat, olon, dlat, dlon, t0: float, dt: int) -> dict | None:
        """Earliest-arrival metro journey departing at t0 (seconds of the day), or None."""
        acc, egr = self.ends(olat, olon), self.ends(dlat, dlon)
        if not acc or not egr:
            return None
        if {a[0] for a in acc} & {e[0] for e in egr}:
            return None                       # same station at both ends: the metro does not help
        n = len(self.lat)
        INF = float("inf")
        board = [INF] * n                     # earliest time one can board a train at the station
        how = [None] * n                      # how we got there: ("acc", i) | ("ride", trip, first_con, last_con) | ("foot", j, s)
        for i, s, m, mode in acc:
            t = t0 + s + ENTRY_S
            if t < board[i]:
                board[i], how[i] = t, ("acc", (i, s, m, mode))
        deps, cons = self._service(dt)
        reach = {}                            # trip -> index of the connection where it was boarded
        arrive = [INF] * n                    # actual train arrival at the station
        via = [None] * n
        lo = int(np.searchsorted(deps, int(t0)))
        egr_ids = {e[0]: e for e in egr}
        best_total, best_end = INF, None
        for k in range(lo, len(cons)):
            dep, arr, a, b, trip, _, _ = cons[k]
            if dep > best_total:
                break
            if trip in reach or board[a] <= dep:
                if trip not in reach:
                    reach[trip] = k
                if arr < arrive[b]:
                    arrive[b], via[b] = arr, (trip, reach[trip], k)
                    tb = arr + INTERCHANGE_S
                    if tb < board[b]:
                        board[b], how[b] = tb, ("ride", b)
                        for j, ws in self.foot[b]:
                            if tb - INTERCHANGE_S + ws < board[j]:
                                board[j], how[j] = tb - INTERCHANGE_S + ws, ("foot", b, ws)
                    if b in egr_ids:
                        e = egr_ids[b]
                        tot = arr + EXIT_S + e[1]
                        if tot < best_total:
                            best_total, best_end = tot, b
        if best_end is None:
            return None
        return self._legs(best_end, egr_ids[best_end], how, via, cons, t0, best_total)

    def _legs(self, end, e, how, via, cons, t0, t_end):
        rides, walks = [], {}
        s = end
        guard = 0
        while guard < 50:
            guard += 1
            trip, k0, k1 = via[s]
            rides.append((k0, k1))
            a = cons[k0][2]
            h = how[a]
            if h[0] == "acc":
                acc = h[1]
                break
            if h[0] == "foot":
                walks[len(rides)] = (h[1], a, h[2])
                s = h[1]
            else:
                s = a
        else:
            return None
        rides.reverse()
        nr = len(rides)
        foot_before = {nr - i: w for i, w in walks.items()}      # walk before ride index
        legs = []
        i0, s0, m0, mode0 = acc
        legs.append({"type": "walk", "kind": "access", "duration_s": round(s0 + ENTRY_S), "distance_m": round(m0),
                     "feeder": mode0 == "erickshaw", "to_stop": self._stop(i0), "metro": True})
        t_ready = t0 + s0 + ENTRY_S
        dist_total = 0.0
        for r, (k0, k1) in enumerate(rides):
            if r in foot_before:
                frm, to, ws = foot_before[r]
                legs.append({"type": "walk", "kind": "transfer", "duration_s": round(ws),
                             "distance_m": round((ws - 60) * WALK_SPEED_MS / WALK_DETOUR),
                             "from_stop": self._stop(frm), "to_stop": self._stop(to)})
                t_ready = cons[rides[r - 1][1]][1] + ws
            elif r > 0:
                t_ready = cons[rides[r - 1][1]][1] + INTERCHANGE_S
            c0, c1 = cons[k0], cons[k1]
            # connections of one trip are not contiguous in the sorted list: collect them in order
            trip = c0[4]
            path = []
            for kk in range(k0, k1 + 1):
                if cons[kk][4] == trip:
                    path.append(cons[kk])
            dist = sum(p[5] for p in path)
            dist_total += dist
            stops = [path[0][2]] + [p[3] for p in path]
            info = self.line_info(c0[6])
            wait = max(0.0, c0[0] - t_ready)
            if r > 0 and (r not in foot_before):
                wait += INTERCHANGE_S
            legs.append({"type": "metro", "route": info["line"] + " Line", "line": info["line"],
                         "colour": info["colour"], "headsign": info["headsign"],
                         "board_stop": self._stop(stops[0]), "alight_stop": self._stop(stops[-1]),
                         "stops": len(stops) - 1, "distance_m": round(dist),
                         "wait_s": round(wait), "depart_s": c0[0], "arrive_s": c1[1], "ride_s": round(c1[1] - c0[0]),
                         "polyline": [[round(float(self.lat[x]), 6), round(float(self.lon[x]), 6)] for x in stops]})
        legs.append({"type": "walk", "kind": "egress", "duration_s": round(EXIT_S + e[1]), "distance_m": round(e[2]),
                     "feeder": e[3] == "erickshaw", "from_stop": self._stop(e[0]), "metro": True})
        return {"t_arrive": t_end, "total_s": t_end - t0, "legs": legs, "dist_m": dist_total}


def metro_fare(km: float) -> int:
    for top, f in FARES:
        if km <= top:
            return f
    return FARES[-1][1]


_M: Metro | None = None


def get() -> Metro | None:
    global _M
    if _M is None and NPZ.exists():
        _M = Metro()
    return _M


def metro_option(olat, olon, dlat, dlon, t0: float, dt: int, date: str, iso_at) -> dict | None:
    """A planner-shaped option (same keys the page reads for bus options), or None."""
    m = get()
    if m is None:
        return None
    j = m.route(olat, olon, dlat, dlon, t0, dt)
    if j is None:
        return None
    walk = wait = ride = 0.0
    feed_lo = feed_hi = 0
    from app.fares import feeder_estimate
    for L in j["legs"]:
        if L["type"] == "walk":
            walk += L["duration_s"]
            if L.get("feeder"):
                f = feeder_estimate(L["distance_m"])
                if f:
                    L["fare"] = f
                    feed_lo += f["min"]
                    feed_hi += f["max"]
        else:
            wait += L["wait_s"]
            ride += L["ride_s"]
            L["depart"] = iso_at(date, L.pop("depart_s"))
            L["arrive"] = iso_at(date, L.pop("arrive_s"))
    fare = metro_fare(j["dist_m"] / 1000)
    rides = [L for L in j["legs"] if L["type"] == "metro"]
    for L in rides:
        L["fare"] = {"kind": "metro", "km": round(L["distance_m"] / 1000, 1), "estimate": True}
        L["access"] = {"level": "likely", "reason": "metro_lift"}
    for L in j["legs"]:
        if L["type"] == "walk":
            L.setdefault("access", {"level": "hard" if (L["distance_m"] > 500 and not L.get("feeder")) else "ok",
                                    "reason": "long_walk" if (L["distance_m"] > 500 and not L.get("feeder")) else None})
    worst = max((L["access"]["level"] for L in j["legs"]), key=lambda x: {"ok": 0, "likely": 1, "check": 2, "hard": 3}[x])
    return {"depart": iso_at(date, t0), "arrive": iso_at(date, j["t_arrive"]),
            "total_min": round(j["total_s"] / 60, 1), "walk_min": round(walk / 60, 1),
            "wait_min": round(wait / 60, 1), "ride_min": round(ride / 60, 1),
            "timetable_total_min": round(j["total_s"] / 60, 1), "gps_share": 0,
            "crowding": "unknown", "crowding_level": 0, "legs": j["legs"],
            "mode_kind": "metro", "transfers": len(rides) - 1, "tags": ["metro"],
            "fare": {"currency": "INR", "bus_min": fare, "bus_max": fare, "digital_min": round(fare * 0.9, 1),
                     "feeder_min": feed_lo, "feeder_max": feed_hi, "women_free": False, "metro": True,
                     "source": FARE_SOURCE},
            "access": {"level": "likely" if worst == "ok" else worst, "confirmed": False},
            "range": None, "profile_minutes_by_hour": None, "quiet_hour": None, "busiest_hour": None,
            "estimate_note": "DMRC timetable (static GTFS), not GPS"}


if __name__ == "__main__":  # python -m app.metro ALLDATA/dmrc_static_gtfs_v1.zip
    import sys
    print(build(Path(sys.argv[1])), "connections ->", NPZ)
