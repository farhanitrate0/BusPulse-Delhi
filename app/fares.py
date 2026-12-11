"""Trip prices for the journey planner: Delhi bus fares + a feeder (first/last mile) estimate.

Bus fares (DTC and cluster buses use the same table), in rupees by ride distance:
    non-AC: up to 4 km Rs 5, 4-10 km Rs 10, over 10 km Rs 15
    AC:     up to 4 km Rs 10, 4-8 km Rs 15, 8-12 km Rs 20, over 12 km Rs 25
Paying by phone (mobile ticket / UPI) gives 10% off. October 2026 tickets in data/tickets show exactly these
amounts minus 10% (non-AC 4.5/9/13.5, AC 9/13.5/18/22.5).
The non-AC slabs are on the official Delhi Tourism page. The AC km bands come from third-party guides only (no official
table found), but the fare values match the tickets.
Women: free for women who live in Delhi, on DTC and cluster buses (AC too), but since autumn 2026 only with the Pink
Saheli smart card (paper pink tickets are being phased out). Others pay the normal fare. We show the fare plus a note.

Whether a route is AC comes from the October tickets (app/route_ac.json: share of AC tickets per route).
Routes run by both AC and non-AC buses get a price range.

Feeder estimate: for a walk leg longer than FEEDER_MIN_M we show e-rickshaw and shared-auto price ranges. These are
rough street prices, not an official tariff, and are always labelled "estimate".
"""
from __future__ import annotations

import json
import math
from pathlib import Path

SOURCES = [
    "https://delhitourism.gov.in/transport/city_bus.html",
    "https://dtc.delhi.gov.in/dtc/get-dtc-pass",
    "https://www.business-standard.com/india-news/delhi-women-now-needs-pink-saheli-card-for-free-dtc-cluster-bus-travel-126100400321_1.html",
    "data/tickets/October-Delhi.csv (2.56 M tickets, Oct 2026)",
]

# (upper km bound, fare in Rs)
NON_AC = [(4, 5), (10, 10), (math.inf, 15)]
AC = [(4, 10), (8, 15), (12, 20), (math.inf, 25)]
DIGITAL_DISCOUNT = 0.10
WOMEN_FREE = True

FEEDER_MIN_M = 800
# rough per-seat street prices: base + per started km after the first
FEEDER = {"erickshaw": (10, 10, 20), "shared_auto": (15, 10, 30)}  # (low base, per km, high base)

_AC_SHARE: dict | None = None


def route_ac_share(route: str) -> float | None:
    """Share of AC tickets on this route in October (None if unknown)."""
    global _AC_SHARE
    if _AC_SHARE is None:
        p = Path(__file__).with_name("route_ac.json")
        _AC_SHARE = json.loads(p.read_text()) if p.exists() else {}
    return _AC_SHARE.get(route)


def bus_fare(km: float, ac: bool) -> int:
    for top, fare in (AC if ac else NON_AC):
        if km <= top:
            return fare
    return (AC if ac else NON_AC)[-1][1]


def bus_leg_fare(route: str, km: float) -> dict:
    share = route_ac_share(route)
    if share is None:
        kind = "unknown"
    elif share >= 0.8:
        kind = "ac"
    elif share <= 0.2:
        kind = "non_ac"
    else:
        kind = "mixed"
    lo = bus_fare(km, ac=kind == "ac")
    hi = bus_fare(km, ac=kind != "non_ac")
    return {"kind": "bus", "bus_type": kind, "km": round(km, 1), "min": lo, "max": hi,
            "estimate": False}


def feeder_estimate(distance_m: float) -> dict | None:
    if distance_m <= FEEDER_MIN_M:
        return None
    extra_km = max(0, math.ceil(distance_m / 1000) - 1)
    out = {}
    for mode, (base, per_km, hi_base) in FEEDER.items():
        out[mode] = [base + per_km * extra_km, hi_base + per_km * extra_km]
    return {"kind": "feeder", "km": round(distance_m / 1000, 1), "estimate": True,
            "min": min(v[0] for v in out.values()), "max": max(v[1] for v in out.values()), **out}


def add_fares(option: dict) -> dict:
    """Put a "fare" on every leg (bus legs always, walk legs only when long) and a total on the option."""
    bus_lo = bus_hi = 0
    feed_lo = feed_hi = 0
    for L in option["legs"]:
        if L["type"] == "bus":
            f = bus_leg_fare(L["route"], L.get("distance_m", 0) / 1000)
            bus_lo += f["min"]
            bus_hi += f["max"]
        elif L.get("kind") in ("access", "egress"):
            f = feeder_estimate(L.get("distance_m", 0))
            if f:
                feed_lo += f["min"]
                feed_hi += f["max"]
        else:
            f = None
        if f:
            L["fare"] = f
    option["fare"] = {"currency": "INR", "bus_min": bus_lo, "bus_max": bus_hi,
                      "digital_min": round(bus_lo * (1 - DIGITAL_DISCOUNT), 1),
                      "feeder_min": feed_lo, "feeder_max": feed_hi, "women_free": WOMEN_FREE}
    return option
