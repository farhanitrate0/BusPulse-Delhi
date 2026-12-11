"""Metro option (app/metro.py): timetable search, fare slabs, planner-shaped option."""
from app import metro


def iso_at(date, t):          # local stand-in: importing app.planner would load config before other tests set it up
    return f"{date}T{int(t) // 3600 % 24:02d}:{int(t) % 3600 // 60:02d}"


def test_fare_slabs():
    assert metro.metro_fare(1.5) == 11 and metro.metro_fare(18) == 43 and metro.metro_fare(40) == 64


def test_kashmere_gate_to_nehru_place():
    o = metro.metro_option(28.6675, 77.2282, 28.5494, 77.2519, 8.5 * 3600, 0, "2026-12-08", iso_at)
    assert o is not None and o["mode_kind"] == "metro"
    rides = [L for L in o["legs"] if L["type"] == "metro"]
    assert rides and rides[0]["line"] == "Violet"
    assert 35 < o["total_min"] < 70
    parts = sum(L["duration_s"] for L in o["legs"] if L["type"] == "walk") + sum(
        L["wait_s"] + L["ride_s"] for L in rides)
    assert abs(parts / 60 - o["total_min"]) < 1       # legs add up to the total


def test_line_change_and_no_station():
    o = metro.metro_option(28.7041, 77.1025, 28.5355, 77.3910, 18 * 3600, 0, "2026-12-08", iso_at)
    assert o is not None and o["transfers"] >= 1
    assert metro.metro_option(28.78, 77.078, 28.5177, 77.2165, 18 * 3600, 0, "2026-12-08", iso_at) is None
