"""Central configuration. Override the data folder with env var BUSPULSE_DATA."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("BUSPULSE_DATA", ROOT / "data")).resolve()

RAW_DIR = DATA / "raw"
GTFS_DIR = DATA / "gtfs"
TICKETS_CSV = DATA / "tickets" / "October-Delhi.csv"
GPS_ARCHIVE = RAW_DIR / "delhi-dtc-bus-gtfs-rt-2026-10.7z"
GPS_DB_DIR = DATA / "gps_db"          # already-extracted (or synthetic) day DBs, used if present
TMP_DIR = DATA / "tmp"
SEG_DIR = DATA / "segments"           # per-day segment observations (parquet)
# aggregated model tables + gtfs cache; BUSPULSE_MODEL_DIR points the app at another build (e.g. data/model_dec,
# October + Dec 4-8) without touching data/model
MODEL_DIR = Path(os.environ.get("BUSPULSE_MODEL_DIR", DATA / "model")).resolve()
GOOGLE_CSV = DATA / "google_benchmark.csv"
# generated reports go to docs/ for the real data; any other data folder (tests, synthetic city) writes
# its reports next to its own data so a test run never overwrites the real results
DOCS_DIR = Path(os.environ.get("BUSPULSE_DOCS",
                               ROOT / "docs" if DATA == (ROOT / "data").resolve() else DATA / "docs")).resolve()

SEVEN_ZIP_CANDIDATES = [
    r"C:\Program Files\7-Zip\7z.exe",
    r"C:\Program Files (x86)\7-Zip\7z.exe",
    "7z", "7za", "7zz",
]

# ---- time ---------------------------------------------------------------
IST_OFFSET_S = 19800  # +05:30
YEAR, MONTH = 2026, 10
# Public holidays treated as Sunday. 2 Oct = Gandhi Jayanti. 20 Oct = Dussehra (verify:
# scripts/02 prints a per-day speed profile; a holiday looks like a Sunday).
HOLIDAYS = {"2026-10-02", "2026-10-20"}
DAYTYPES = ["weekday", "saturday", "sunday"]   # index 0/1/2 ("sunday" = Sunday or holiday)

TRAIN_DAYS = list(range(1, 25))       # 1–24 Oct
TEST_DAYS = list(range(25, 32))       # 25–31 Oct held out (Sun–Sat)
# Processing priority: one full week, then a few held-out days so validation is possible early.
DAY_PRIORITY = [5, 6, 7, 8, 9, 10, 11, 27, 25, 31, 12, 13, 14, 15, 16, 17, 18,
                19, 20, 21, 22, 23, 24, 1, 2, 3, 4, 26, 28, 29, 30]

# ---- GPS cleaning / matching -------------------------------------------
BBOX = (28.2, 29.0, 76.8, 77.6)       # lat_min, lat_max, lon_min, lon_max
STOP_CLUSTER_M = 50.0                 # merge GTFS stops (both sides of road) within this
VISIT_RADIUS_M = 50.0                 # a fix within this of a cluster = at the stop
VISIT_GAP_S = 120                     # max gap between fixes of one visit
DENSIFY_MIN_M = 80.0                  # densify fix pairs further apart than this ...
DENSIFY_MAX_M = 1500.0                # ... but not further than this
DENSIFY_MAX_DT = 180                  # ... and only if the time gap is at most this
DENSIFY_STEP_M = 40.0
SPIKE_SPEED_MS = 100 / 3.6            # in AND out speed above this = GPS jump
DATA_GAP_S = 180                      # raw gap that invalidates a segment observation
DWELL_CAP_S = 180                     # longer = layover; dwell not used
MIN_SPEED_KMH, MAX_SPEED_KMH = 3.0, 70.0
MAX_RUN_S = 1800

# ---- model --------------------------------------------------------------
MIN_N_HOUR = 5                        # obs needed for "segment+hour" confidence
SHRINK_K = float(os.environ.get("BUSPULSE_SHRINK_K", "3.0"))   # shrinkage weight toward the prior
SPARSE_CLUSTER = int(os.environ.get("BUSPULSE_SPARSE_CLUSTER", "0"))     # build-time: k-means clusters (0 = off)
SPARSE_CLUSTER_MIN_H = int(os.environ.get("BUSPULSE_SPARSE_CLUSTER_MIN_H", "3"))  # hours seen to join a cluster
# winsorized mean of run/dwell times: clip to these quantiles per stretch-hour, then average.
# 15–85 % chosen on the model-selection split (train 1–17, score 18–24 Oct); see docs/EXPERIMENTS.md
WINSOR_LO, WINSOR_HI = 0.15, 0.85
if os.environ.get("BUSPULSE_WINSOR"):          # experiment flag, e.g. "0.05,0.95" (build time only)
    WINSOR_LO, WINSOR_HI = (float(x) for x in os.environ["BUSPULSE_WINSOR"].split(","))
# experiment flag: multiply chain/ride predictions by a factor (chain length x day type x time of day) fitted
# for lowest MAPE on training-day chains (app/calibration.py fit_bias). "0" = off (shipped behaviour),
# "1" = length x day type x time of day, "len" = chain-length factor only
BIAS_CALIB = os.environ.get("BUSPULSE_BIAS_CALIB", "0")
BIAS_CALIB = "" if BIAS_CALIB in ("", "0") else BIAS_CALIB
# experiment flag (U3 route-pair hybrid): multiply a ride / chain by a route x boarding-stop x daytype x hour
# factor = shrunk mean log(real / stretch-sum) of training-day rides of that route from that stop
# (app/calibration.py fit_route_factor, model/route_factor.npz). "0" = off (shipped behaviour).
ROUTE_FACTOR = os.environ.get("BUSPULSE_ROUTE_FACTOR", "0") not in ("", "0")
ROUTE_FACTOR_K = float(os.environ.get("BUSPULSE_ROUTE_FACTOR_K", "20"))
# U5 experiment: ride calibration buckets keyed on the leg's boarding hour (as the planner applies them)
# instead of the trip's requested hour (default ON since T3, 7 Dec; "0" = old behaviour; build time + 11_validate_rides)
CALIB_BOARD_HOUR = os.environ.get("BUSPULSE_CALIB_BOARD_HOUR", "1") not in ("", "0")
# experiment flag (9 Dec): October -> December in-bus drift, "evening,other" multipliers (evening = 17-20 h), measured
# on non-test December days only (Dec 5, 6 evenings; Dec 5, 6, 9 mornings). "" / "0" = off (shipped behaviour).
_dd = os.environ.get("BUSPULSE_DEC_DRIFT", "0")
DEC_DRIFT = None if _dd in ("", "0") else tuple(float(x) for x in _dd.split(","))
# U6 experiment: blend a leg with the training-day whole-ride history of the same (route, board stop, alight
# stop, daytype, 2-hour bucket) with weight n/(n+K) (app/pairhist.py, model/pair_hist.*.npy). "0" = off (shipped)
PAIR_HIST = os.environ.get("BUSPULSE_PAIR_HIST", "0") not in ("", "0")
PAIR_HIST_K = float(os.environ.get("BUSPULSE_PAIR_HIST_K", "3"))           # chosen on the inner split
PAIR_HIST_MIN_N = int(os.environ.get("BUSPULSE_PAIR_HIST_MIN_N", "3"))     # rides per cell to keep it
PAIR_HIST_BUSY = int(os.environ.get("BUSPULSE_PAIR_HIST_BUSY", "3"))       # patterns serving a kept stop
PAIR_HIST_MAX_MB = float(os.environ.get("BUSPULSE_PAIR_HIST_MAX_MB", "0"))  # 0 = no cap (table is mmapped)
# U4 experiment flags (all default off = shipped behaviour; app/u4time.py):
#   BUSPULSE_SLOT30   "1" = 30-min slots: per stretch x daytype x half-hour winsorised mean (model/seg_half.parquet)
#                     shrunk with n/(n+K) toward the hourly value interpolated at the slot centre;
#                     "interp" = interpolated hourly values only (no half-hour data). The slot advances along the trip.
#                     "linear" = no slots: hourly run/dwell linearly interpolated between hour centres at the exact
#                     time each stretch is reached (best U4 variant; chain_time, 04 and the planner: run, dwell and
#                     RAPTOR). DEFAULT since T3 (7 Dec): December MAPE 15.55 -> 15.41 (v5), whole rides w4 16.9 -> 16.7.
#                     02_build skips the half-hour table for "linear" (it is not used and filled 56 GB of temp space)
#   BUSPULSE_DOW      weekday (Mon..Fri) x hour factor on weekday days, relative to all weekdays (model/u4_factors.json)
#   BUSPULSE_RAIN     rain-intensity (current hour + previous 3 h, Open-Meteo) x time-of-day factor, relative to dry
#   BUSPULSE_HOLIDAY  "exclude" = drop HOLIDAYS from the training days (they are already Sunday-type by default)
U4_SLOT30 = os.environ.get("BUSPULSE_SLOT30", "linear")   # T3: linear ON by default; "0" = hourly
U4_SLOT30 = "" if U4_SLOT30 in ("", "0") else U4_SLOT30
U4_SLOT30_K = float(os.environ.get("BUSPULSE_SLOT30_K", "6"))
U4_DOW = os.environ.get("BUSPULSE_DOW", "0") not in ("", "0")
U4_RAIN = os.environ.get("BUSPULSE_RAIN", "0") not in ("", "0")
U4_HOLIDAY = os.environ.get("BUSPULSE_HOLIDAY", "0")
U4_HOLIDAY = "" if U4_HOLIDAY in ("", "0") else U4_HOLIDAY
WEATHER_JSON = Path(os.environ.get("BUSPULSE_WEATHER",
                                   ROOT / "EXTRA_DATA" / "weather" / "delhi_hourly_2026-10_2026-12.json"))
if os.environ.get("BUSPULSE_TEST_DAYS"):      # e.g. "8-14": held-out days for 11_validate_rides on a CV fold
    _a, _, _b = os.environ["BUSPULSE_TEST_DAYS"].partition("-")
    TEST_DAYS = list(range(int(_a), int(_b or _a) + 1))
# GPS waits are only used at stops where the GPS sees at least this share of the route's buses
# (app/ridecheck.py explains stop detection); elsewhere the timetable headway is used
MIN_STOP_DETECTION = 0.7
STAT = os.environ.get("BUSPULSE_STAT", "mean")   # "mean" (winsorized) or "median"
REPLAY_DAY = int(os.environ.get("BUSPULSE_REPLAY_DAY", "27"))   # held-out Tue 27 Oct = demo "live" feed
# live blend, tuned on the model-selection split (docs/EXPERIMENTS.md): median of the last 15 min of
# observations on a stretch, weight n/(n+K) fading with how far ahead the stretch is (e-folding 60 min)
LIVE_WINDOW_S = 900
LIVE_K = 3.0
LIVE_DECAY_S = 3600.0

# ---- planner ------------------------------------------------------------
WALK_SPEED_MS = 1.25
WALK_DETOUR = 1.3
ACCESS_MAX_M = 800.0
ACCESS_FALLBACK_M = 1500.0
ACCESS_MAX_STOPS = 25
TRANSFER_MAX_M = 300.0
MIN_TRANSFER_S = 60                   # crossing the road at the same stop cluster
MAX_TRANSFERS = 2
MAX_WAIT_S = 1800
GEOCODE_TIMEOUT_S = float(os.environ.get("BUSPULSE_GEOCODE_TIMEOUT", "3"))  # address search; 0 effectively disables
DIRECT_WALK_MAX_M = 2000.0
MODES = {
    # wait/walk weights, transfer penalty (s), in-vehicle multipliers by crowd level
    # crowd levels: 0 unknown, 1 seats, 2 standing, 3 crowded
    "fastest":     dict(w_wait=1.0, w_walk=1.0, transfer=120, crowd=[1.0, 1.0, 1.0, 1.0]),
    "balanced":    dict(w_wait=1.25, w_walk=1.25, transfer=300, crowd=[1.07, 1.0, 1.15, 1.4]),
    "comfortable": dict(w_wait=1.5, w_walk=1.5, transfer=600, crowd=[1.15, 1.0, 1.3, 1.8]),
}

# ---- crowding -----------------------------------------------------------
ETICKET_SHARE = 0.035                 # e-tickets ≈ 3–4 % of all tickets (P3 brief)
ETICKET_SHARE_RANGE = (0.03, 0.04)
UNTICKETED_UPLIFT = 1.10              # pass holders / free travel not in data
BUS_SEATS = 35
BUS_STANDING = 35
FUZZY_THRESHOLD = 78
CONF_HIGH_TICKETS = 200
CONF_MED_TICKETS = 50


def ensure_dirs() -> None:
    for d in (TMP_DIR, SEG_DIR, MODEL_DIR, DOCS_DIR / "img"):
        d.mkdir(parents=True, exist_ok=True)


try:                                   # report folder must exist for every script that writes one
    (DOCS_DIR / "img").mkdir(parents=True, exist_ok=True)
except OSError:
    pass


def day_name(day: int) -> str:
    return f"{YEAR:04d}_{MONTH:02d}_{day:02d}"


def daytype_of(date_str: str) -> int:
    """date_str 'YYYY-MM-DD' -> 0 weekday, 1 saturday, 2 sunday/holiday."""
    import datetime as _dt
    if date_str in HOLIDAYS:
        return 2
    wd = _dt.date.fromisoformat(date_str).weekday()
    return 2 if wd == 6 else (1 if wd == 5 else 0)
