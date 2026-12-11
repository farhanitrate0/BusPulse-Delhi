import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fares  # noqa: E402


def test_bus_fare_slabs_match_ticket_amounts():
    # non-AC 5/10/15 and AC 10/15/20/25; October tickets show these minus the 10% phone-payment discount
    assert [fares.bus_fare(k, ac=False) for k in (2, 4, 6, 10, 18)] == [5, 5, 10, 10, 15]
    assert [fares.bus_fare(k, ac=True) for k in (3, 5, 8, 11, 30)] == [10, 15, 15, 20, 25]


def test_add_fares_prices_bus_legs_and_only_long_walks(monkeypatch):
    monkeypatch.setattr(fares, "_AC_SHARE", {"AC1": 1.0, "MIX": 0.5})
    opt = {"legs": [
        {"type": "walk", "kind": "access", "distance_m": 1200},
        {"type": "bus", "route": "AC1", "distance_m": 9000},
        {"type": "walk", "kind": "transfer", "distance_m": 300},
        {"type": "bus", "route": "MIX", "distance_m": 3000},
        {"type": "walk", "kind": "egress", "distance_m": 500},
    ]}
    fares.add_fares(opt)
    legs = opt["legs"]
    assert legs[0]["fare"]["estimate"] is True and legs[0]["fare"]["erickshaw"] == [20, 30]
    assert legs[1]["fare"]["min"] == 20 and legs[1]["fare"]["bus_type"] == "ac"
    assert (legs[3]["fare"]["min"], legs[3]["fare"]["max"]) == (5, 10)  # mixed route: non-AC to AC
    assert "fare" not in legs[2] and "fare" not in legs[4]  # transfer and short walk: no price
    f = opt["fare"]
    assert (f["bus_min"], f["bus_max"], f["digital_min"]) == (25, 30, 22.5)
    assert f["feeder_min"] == 20 and f["feeder_max"] == 40 and f["women_free"] is True
