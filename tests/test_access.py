import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import access, fares  # noqa: E402


def test_access_levels_per_leg_and_badge(monkeypatch):
    monkeypatch.setattr(fares, "_AC_SHARE", {"AC1": 1.0, "NAC": 0.0})
    monkeypatch.setattr(access, "_METRO", [{"name": "Kashmere Gate", "lat": 28.6679, "lon": 77.2280,
                                            "gates_lift": ["1", "6"], "lifts": 6}])
    opt = {"legs": [
        {"type": "walk", "kind": "access", "distance_m": 200, "to_stop": {"lat": 28.6690, "lon": 77.2285}},
        {"type": "bus", "route": "AC1"},
        {"type": "walk", "kind": "egress", "distance_m": 300, "from_stop": {"lat": 28.70, "lon": 77.30}},
    ]}
    access.add_access(opt)
    L = opt["legs"]
    assert L[0]["access"]["level"] == "ok" and L[0]["access"]["metro"]["gates"] == ["1", "6"]
    assert L[1]["access"] == {"level": "likely", "reason": "ac_low_floor"}
    assert "metro" not in L[2]["access"]                      # far from any station
    assert opt["access"]["level"] == "likely" and opt["access"]["confirmed"] is False

    opt2 = {"legs": [{"type": "walk", "kind": "access", "distance_m": 900}, {"type": "bus", "route": "NAC"}]}
    access.add_access(opt2)
    assert opt2["legs"][1]["access"]["reason"] == "non_ac"
    assert opt2["access"]["level"] == "hard"                  # long walk is the worst leg


def test_dms_coordinates_parse():
    assert abs(access._coord("28\u00b0 27\u2032 33.37\u2033 N,") - 28.45927) < 1e-4
    assert access._coord("77.2") == 77.2
