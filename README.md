# BusPulse Delhi: bus times from real buses on the road

**Built for the [Transport Stack Hackathon 2026, Delhi](https://delhi.transportstack.in/hackathon)** (Delhi Transport Stack), shortlisted for the finale<br>
**Problem 1: Real-time bus traffic model and journey planner**, with ticket-based crowding shown on every trip

### Live demo: **[buspulse-delhi.onrender.com](https://buspulse-delhi.onrender.com)**
<sub>Free hosting: the first visit after a quiet spell can take about a minute to wake up. API docs: [/docs](https://buspulse-delhi.onrender.com/docs)</sub>

<p>
  <a href="#finale-build-11-dec-2026"><img alt="2x smaller error than Google Maps on 97 real trips" src="https://img.shields.io/badge/vs%20Google%20Maps-2x%20smaller%20error%20on%2097%20real%20trips-0b6e4f?style=for-the-badge"></a>
  <a href="#finale-build-11-dec-2026"><img alt="10.2% median error on 78,179 unseen December rides" src="https://img.shields.io/badge/December%20live%20test-10.2%25%20median%20on%2078k%20rides-0b6e4f?style=for-the-badge"></a>
  <a href="docs/TECH_NOTE.md"><img alt="Tech note" src="https://img.shields.io/badge/tech%20note-assumptions%20%26%20limits-1a5fd0?style=for-the-badge"></a>
  <a href="#quick-start"><img alt="Run: python run.py" src="https://img.shields.io/badge/run-python%20run.py-14212b?style=for-the-badge"></a>
  <a href="tests/"><img alt="Tests: 13 passing" src="https://img.shields.io/badge/tests-13%20passing-0b6e4f?style=for-the-badge"></a>
</p>

<p align="center">
  <img src="docs/img/finale_3d.png" alt="BusPulse Delhi: a planned trip in the 3D city view, with live buses as 3D vehicles" width="100%">
</p>

> **6 pm, bus 507, Okhla Extension → Lajpat Nagar.** The timetable says **23 min**, Google Maps **28**.
> BusPulse says **52**. The real buses that week took **53**.

> **What it is:** a bus journey planner for Delhi whose travel times come from real bus GPS, not the timetable.
> It gives a time range you can plan around, realistic waits, how full the bus usually is, and a Hindi toggle.

**[Screenshots](#screenshots) · [Validation](docs/VALIDATION.md) · [How it works](#how-it-works) · [API](#api) · [Tech note](docs/TECH_NOTE.md) · [Proposal (PDF)](docs/BusPulse_Proposal.pdf) · [Demo video (MP4)](docs/BusPulse_demo_v2.mp4) · [Who rides Delhi's buses](docs/USER_RESEARCH.md) · [Limits](#limits-honestly)**

<p align="center">
  <img src="docs/img/demo_v2.gif" alt="Walkthrough of the app: planning a trip, the trip card and its steps, Hindi, City pulse, the Accuracy page, the 3D view and live buses on the map" width="100%">
  <br><sub><b>Walkthrough</b> · Plan → trip card and steps → हिंदी → City pulse → Accuracy → 3D → live buses (the real app)</sub>
</p>

Local: `pip install -r requirements.txt` then `python run.py` → http://localhost:8000 (API docs at http://localhost:8000/docs)

Delhi's buses are moving traffic sensors. BusPulse turns **31 days of bus GPS (124 GB, 913 M position fixes)**
into a model of how long a bus really takes on every stretch between two stops, at every hour of a weekday,
Saturday and Sunday. Then it plans bus journeys on that model: walk, board, ride, change, walk, with a **reliability range
that holds on real trips**, **realistic waits**, the **same trip at a quieter hour**, and **how full the bus
usually is**. The app has four pages: **Plan**, **City pulse**, **Accuracy** and **How it works**.

## Finale build (11 Dec 2026)

### Results

All numbers are out of sample: the model was frozen before the test days were recorded.

| Door to door, 97 real trips timed on real buses | **BusPulse** | Timetable | Google Maps |
|---|---|---|---|
| Average error | **15.2 %** | 17.8 % | 31.6 % |
| Median error | **12.9 %** | | 31.8 % |
| Trips within ±20 % | **71 %** | | 29 % |
| Average bias (minus = too fast) | **−1.1 %** | | −31.6 % |
| Trips where we are closer to the real time than Google | **77 of 97** | | |

| Time on the bus, December live data the model never saw | Rides | **Median error** |
|---|---|---|
| December live days, whole rides | 78,179 | **10.2 %** |
| 9 Dec only | | **9.7 %** |

The "9 of 10 days" range held on **89.9 %** of real rides (target 90 %).

### What changed since Phase 1

| | Phase 1 | **Finale** | Change |
|---|---|---|---|
| Median error, door to door | 14.2 % | **12.9 %** | 9 % lower |
| Wait error when the bus is in view | 12.7 min | **9.8 min** | 23 % lower |
| Average error, door to door | 15.7 % | **15.2 %** | 3 % lower |
| Trips closer than Google | 76 / 97 | **77 / 97** | +1 |

### What we built in the build sprint

**Model**
- **Real waits from the stop** (`BUSPULSE_WAIT2`): the wait is taken from real departures at the boarding stop, and from the next live bus when one is in view. Door-to-door error went from 15.7 % to 14.8 %.
- **Gradient-boosted correction** (`BUSPULSE_XGB`, `BUSPULSE_XGB2`): a small XGBoost model corrects the stretch-by-stretch estimate by hour, route and stretch length. December ride error went from 13.96 % to 13.58 % mean (10.2 % median).
- **December retrain**: October plus 4 to 8 December, tested on 9 and 10 December. Better in every hour band.

**Product**
- **Presenter-paced demo mode**: one button walks through the whole product; arrow keys or a clicker move to the next step.
- **3D city view**: the trip on the road among 3D buildings, with live buses as 3D vehicles.
- **Traffic on your route**: slow stretches drawn inside the trip line, so the route stays readable.
- **City pulse**: bus speed on every stretch by hour, with the slowest stretch on screen shown automatically as the hour changes, and "what the buses tell us".
- **Trip card**: reliability grade A to E per route, the next real bus with a "leave in X min" time, and Google's time beside ours on benchmark trips.
- **Phone layout**, **Hindi**, **SOS** (call 112 or share location) and a **Reliability** page for operators.
- **Speed**: city traffic is pre-built and served gzipped (8 to 10 s down to 0.15 s); a long cross-city plan went from 21 s to 6 s on first request.

### What we tried and did not keep

Every model change sits behind an env flag and is kept only if it lowers the error on held-out days.

| Idea | Result | Decision |
|---|---|---|
| Bias calibration, winsorised means | Level already optimal; the bias is the right tail | Not kept |
| Route-pair ride history blend | +0.2 points, but needs 499 MB on a 512 MB server | Not kept |
| December drift correction | 16.8 % vs 16.0 % baseline | Not kept |
| Wait multipliers by time of day | 16.2 % vs 16.0 % | Not kept |
| Long-ride correction | Worse on the benchmark | Not kept |
| Per-stretch December run-time ratios | Neutral | Not kept |
| Second live-data blend, other boosting libraries | No gain | Not kept |

### Screenshots

<table>
<tr>
<td width="50%" valign="top"><img src="docs/img/finale_trip.png" alt="Trip from Kashmere Gate to Nehru Place in dark mode, with traffic inside the route line"><br><b>Your trip</b> · time, range, reliability grade, next real bus</td>
<td width="50%" valign="top"><img src="docs/img/finale_3d.png" alt="3D view with live buses as 3D vehicles and the trip line"><br><b>3D city view</b> · live buses and your trip</td>
</tr>
<tr>
<td valign="top"><img src="docs/img/finale_city_pulse.png" alt="City pulse at 6 pm with what the buses tell us and the slowest stretches"><br><b>City pulse</b> · 23 km/h at 6 pm vs 35 at 11 pm</td>
<td valign="top"><img src="docs/img/finale_accuracy.png" alt="Accuracy page: 2x smaller error than Google Maps"><br><b>Accuracy</b> · inside the app, against Google Maps</td>
</tr>
<tr>
<td valign="top"><img src="docs/img/finale_steps.png" alt="Trip steps: walk, wait with live bus, ride, walk, and the same trip at a quieter hour"><br><b>Step by step</b> · and the same trip at a quieter hour</td>
<td valign="top"><img src="docs/img/finale_how_it_works.png" alt="How it works page with the brief's deliverables"><br><b>How it works</b> · the brief's deliverables, with links</td>
</tr>
</table>

<img src="docs/img/finale_phone.png" alt="BusPulse on a phone: home, results, map, 3D, City pulse and Accuracy" width="100%">

## Phase 1 results

These are the results of earlier models (Phase 1 submission, model v5, and the interim model v6), kept for the record.
The current numbers are in [Finale build](#finale-build-11-dec-2026).

### Interim December test (model v6, 3 to 6 Dec)

Model v6 (trained on all of October 2026) tested on **59,375 real December bus trips** (3 to 6 Dec, recorded live
from the Transport Stack feed). Every number is out of sample.

| Test | n | **BusPulse** | Google Maps | Official planner | Timetable |
|---|---|---|---|---|---|
| December stop-to-stop trips (5 to 30 stops) | 59,375 | **15.31 % MAPE**, 73.3 % within ±20 % | | | 33.3 % |
| Whole bus rides (held-out October week) | 420 | **16.7 % MAPE** | | | 26.1 % |
| Real door to door, 6 weekdays (Oct + Dec) | 87 trip-days | **6.8 min** average error | 13.2 min | | 8.3 min |
| Same real trips, official Transport Stack planner | 83 trip-days | **6.6 min** | | 14.7 min | 7.7 min |

BusPulse is closer to the real trip than Google on **67 %** of trips (95 % CI 57 to 77 %) and closer than the official
planner on **80 %** (CI 67 to 90 %). No drift a month later: December error (15.3 %) is below October's held-out week (16.0 %).
Full scorecard: **[docs/VALIDATION.md](docs/VALIDATION.md#december-final-test-and-scorecard-v2)**.
Check any trip yourself: `python scripts/predict.py trips.csv out.csv`.

### October held-out week (the original validation, model v5)

Trained on 1–24 Oct; everything below is measured on **25–31 Oct**, which the model never saw.
Full report: **[docs/VALIDATION.md](docs/VALIDATION.md)**.

**Travel time on the bus** (what the model predicts; errors in minutes against real buses):

| | average error | typical error (median) | within ±20 % |
|---|---|---|---|
| **BusPulse**: real bus trips of 5–30 stops (42,000, median 7 min) | **1.61 min** | **0.79 min** | **71 %** |
| BusPulse + live data (last 15 min of GPS) | **1.44 min** | **0.74 min** | **75 %** |
| Official timetable | 2.84 min | 1.84 min | 38 % |
| One speed for the whole city | 3.65 min | 2.41 min | 26 % |
| **BusPulse**: whole planned bus rides vs the real buses of that route that day (378, median 21 min) | **4.49 min** | **2.14 min** | **70 %** |
| Official timetable, same rides | 6.74 min | 3.99 min | 46 % |

![Error by hour: BusPulse stays near 15% at every hour; the timetable misses by 30–80%](docs/img/validation_by_hour.png)

**The whole journey**: what a rider actually lives through. Few planners check this, because it includes the
random wait for the bus:

| | GTFS timetable | **BusPulse** |
|---|---|---|
| **Door to door** (walk + real wait + real ride, 96 trips, median 72 min): average error · within ±20 % | 12.1 min · 66 % | **8.7 min · 80 %** |
| … MAPE | 17.0 % | **12.4 %** |
| "On 9 of 10 days you arrive by …": real rides that made it | n/a | **89.9 %** (claimed 90 %) |
| Wait at the stop: average error vs real departures | −7.1 min | **−2.8 min** |
| **vs Google Maps**: trips checkable against real buses (15 of 47), average difference from the real trip | Google 17.4 min | **8.7 min**, closer on 10 of 15 |
| Answer time for a full journey plan (one user) | n/a | **≈ 0.5 s** |

What the GPS revealed: buses run **22 % slower than the timetable** at the evening peak (median route), **23 km/h
at 6 pm vs 35 km/h at 11 pm**, and real waits are about **twice** what the timetable implies. On routes the GPS
barely sees, real waits are **~6×** the timetable's promise, so the planner steers riders towards routes that run.
**Versus Google Maps** (47 bus-only trips at 08:30 and 18:00): in the morning we agree (median difference 12 %).
At 6 pm Google's times barely change (65 min average vs 64 in the morning) while BusPulse expects 90, because
the real buses crawl. On the trips we could check against real buses, BusPulse was off by 8.7 min and Google
by 17.4. Example: bus 507 Okhla Extension → Lajpat Nagar at 6 pm: Google ~28 min ride, BusPulse 52, real
buses 53 (median of 7). Details and where we lose: [docs/VALIDATION.md §3](docs/VALIDATION.md).

## What it does

<table>
<tr>
<td width="25%" valign="top"><img src="docs/img/icons/journey.svg" width="40" alt=""><br><b>Door to door</b><br><sub>Walk, board, ride, change, walk. Stop names with typos, Delhi nicknames, addresses or a tap on the map.</sub></td>
<td width="25%" valign="top"><img src="docs/img/icons/hour.svg" width="40" alt=""><br><b>Times that follow the clock</b><br><sub>08:30 on a Tuesday is not 23:00 or a Sunday. Stretch speeds by hour and day type.</sub></td>
<td width="25%" valign="top"><img src="docs/img/icons/range.svg" width="40" alt=""><br><b>A range you can plan on</b><br><sub>"Usually 37–41 min · on 9 of 10 days you arrive by 09:13", checked on a held-out week.</sub></td>
<td width="25%" valign="top"><img src="docs/img/icons/wait.svg" width="40" alt=""><br><b>Real waits</b><br><sub>From real bus departures, bunching included, and a nudge towards routes that actually run.</sub></td>
</tr>
<tr>
<td valign="top"><img src="docs/img/icons/crowd.svg" width="40" alt=""><br><b>How full the bus is</b><br><sub>Seats / standing / crowded per leg from 2.56 M e-tickets, and "leave 15 min later for a seat".</sub></td>
<td valign="top"><img src="docs/img/icons/live.svg" width="40" alt=""><br><b>Live + historical</b><br><sub>GTFS-RT connector with the same stop-visit code as the pipeline; the demo replays the held-out Tuesday.</sub></td>
<td valign="top"><img src="docs/img/icons/traffic.svg" width="40" alt=""><br><b>City pulse for operators</b><br><sub>Bus speed on every stretch by hour, slowest stretches, timetable vs reality by route.</sub></td>
<td valign="top"><img src="docs/img/icons/rider.svg" width="40" alt=""><br><b>For every rider</b><br><sub>Big type, icons, one answer first, one-tap examples, English · हिंदी, works on phones.</sub></td>
</tr>
</table>

* **Origin → destination** (stop name with typos, Delhi nicknames like "cp" or "ndls", an address or landmark via
  OpenStreetMap, `lat,lon`, or a tap on the map) + departure time → 2–3 options, each with walk to stop, boarding stop, route, wait, ride, alighting stop,
  changes, walk, total and arrival.
* **Times change with the hour and day.** 08:30 on a Tuesday is not 23:00 or a Sunday; night queries roll to the
  first useful bus.
* **"Usually 37–41 min · on 9 of 10 days you arrive by 09:13"**: a range calibrated on real rides of training days
  and checked on the held-out week.
* **Waits from real bus departures**, including bunching (two buses together, then a long gap).
* **Live + historical blend.** A **GTFS-RT connector** (`app/gtfsrt.py`) reads a VehiclePositions feed:
  set `BUSPULSE_GTFSRT_URL` and, if the feed needs a key, `BUSPULSE_GTFSRT_HEADERS="x-api-key: …"`. It measures
  stop-to-stop times with the same code as the historical pipeline, and on 27 Oct's GPS replayed as a feed it
  matches the offline numbers within 1 % ([LIVE_CONNECTOR.md](docs/LIVE_CONNECTOR.md)). **Running on the real
  Transport Stack feed** (24 Nov 2026): 5,424 buses tracked and 649 stop-to-stop runs measured in the first
  90 seconds. Without a key, the demo replays the held-out Tuesday.
* **Your buses near you**: plan a trip for "now" and the real buses of your route that are near your stop
  appear on the map as vehicles, like a ride-hailing app ("425 · 2 buses · nearest 2.4 km").
* **Crowding** (seats / standing / crowded) per leg from 2.56 M e-tickets; **Fastest / Balanced / A seat** toggle;
  "leave 15 min later for a seat".
* **City pulse page** for operators: bus speed on every stretch by hour, slowest stretches at 6 pm vs 11 pm,
  timetable vs reality by route, and "what the buses tell us".
* **Accuracy page** (our error against real buses and Google Maps, inside the app) and a **How it works** page
  that maps each deliverable of the brief to the app.
* Simple UI for everyday riders: big type, icons, one answer first, one-tap examples, **Hindi toggle**, works on
  phones.

## More screenshots

<img src="docs/img/live_buses_v2.gif" alt="Live buses layer, animated: buses gliding through Connaught Place, ITO and Mandi House with their headings; 10 seconds recorded from the app" width="100%">

**Live buses** · every bus on the road, gliding along its route with heading and route number (`/live/vehicles`:
the GTFS-RT feed when connected, otherwise the held-out Tuesday at today's clock time).

<img src="docs/img/finale_insights.png" alt="What the buses tell us: city-wide findings from the bus GPS for operators" width="100%">

**What the buses tell us** · city-wide findings from the GPS, for operators and planners.

<img src="docs/img/mobile_v2.png" alt="BusPulse on a phone: planning a trip, one clear answer, the app in Hindi" width="100%">

**On a phone** · map on top, one answer first, the whole app in Hindi.

## Quick start

```bash
pip install -r requirements.txt
python run.py                      # → http://localhost:8000   (API docs at /docs)
```

Docs: **[API](https://buspulse-delhi.onrender.com/docs)** (interactive, also at `/docs` locally) ·
**[Tech note](docs/TECH_NOTE.md)** (method, assumptions, limits) · **[Validation report](docs/VALIDATION.md)**.

The repo ships compact model files in `bundle/` (about 50 MB; the deploy runs with `BUSPULSE_DATA=bundle`), so the app
runs without the raw data. To rebuild everything from the raw data:

```bash
# data/raw/delhi-dtc-bus-gtfs-rt-2026-10.7z, data/tickets/October-Delhi.csv, data/gtfs/<GTFS zip>  (downloads: delhi.transportstack.in)
python scripts/00_inspect.py --skip-gps      # GTFS + ticket matching check
python scripts/01_gps_extract.py --workers 3 # GPS → stop visits + stop-to-stop observations, a day at a time (resumable)
python scripts/02_build_traveltime.py        # model tables, GPS waits, chain + whole-ride calibration (training days)
python scripts/03_tickets_crowding.py        # crowding
python scripts/07_insights.py                # operator insights
python scripts/04_validate.py                # held-out validation: stop-to-stop chains
python scripts/11_validate_rides.py          # held-out validation: whole rides and waits
python scripts/10_experiments.py --inner     # model selection (train 1–17, test 18–24 Oct)
python scripts/05_google_compare.py          # vs Google Maps (needs data/google_benchmark.csv)
python scripts/08_data_quality.py            # data quality report
python scripts/09_bundle.py                  # refresh bundle/ for deploys
```

Windows: `scripts\make_all.ps1` runs 02 → 09 plus the stress test. Extraction of the whole month takes ~15 min on a
laptop (3 workers). Tests (synthetic city with known ground truth, whole pipeline end to end): `python -m pytest -q`.

## API

| Endpoint | Purpose |
|---|---|
| `GET /journeys?from=&to=&depart=&mode=&n=&live=` | journey options (JSON) |
| `GET /matrix?origins=a\|b&destinations=c\|d&depart=` | travel-time matrix (like a distance-matrix API) |
| `GET /stops/search?q=` | typo-tolerant stop search |
| `GET /places/search?q=` | search box: stops + addresses/landmarks (OpenStreetMap via Photon; stops only if it is unreachable) |
| `GET /live/vehicles?bbox=&limit=` | buses on the road now: position, route, heading (GTFS-RT feed, or the replayed held-out Tuesday) |
| `GET /traffic?daytype=&hour=` | bus speed and slowdown per stretch (map layer) |
| `GET /insights` | slowest stretches, timetable vs reality |
| `GET /crowding/route?route=8UP&daytype=` | load by stretch and hour for one route |
| `GET /examples` | the one-tap example trips |
| `GET /health` | model and data status |

```bash
curl "http://localhost:8000/journeys?from=ISBT%20Kashmiri%20Gate&to=Nehru%20Place&depart=2026-10-27T08:30"
```

## How it works

<table>
<tr>
<td width="50%" valign="top"><img src="docs/img/story_1_collect.png" alt="Collect: every bus is a traffic sensor. 31 days, 124 GB, 913 M fixes; map of Delhi drawn from 3,411 live buses"><br><b>1. Collect.</b> 31 days of bus GPS, 913 M position fixes, plus the live feed. The map is Delhi drawn only from live bus positions.</td>
<td width="50%" valign="top"><img src="docs/img/story_2_measure.png" alt="Measure: GPS fixes cleaned, snapped to 50 m stop circles and turned into 48 million timed stop-to-stop runs"><br><b>2. Measure.</b> Clean the fixes, find stop visits, and time the bus between every two stops: 48 M runs, running time and stop time kept apart.</td>
</tr>
<tr>
<td valign="top"><img src="docs/img/story_3_learn.png" alt="Learn: a time for every stretch and every hour, with a fallback ladder for sparse roads"><br><b>3. Learn.</b> A time for each of 14,299 stretches at every hour and day type; 90% measured from real buses, the rest from a fallback ladder.</td>
<td valign="top"><img src="docs/img/story_4_prove.png" alt="Prove: trained on 1–24 October, tested on 25–31 October: 1.61 min error, 71% within 20%, 89.9% promise kept, 8.7 vs Google's 17.4 min"><br><b>4. Prove.</b> Trained on 1–24 Oct, tested on 25–31 Oct, a week it never saw, against real buses and Google Maps.</td>
</tr>
</table>

<details><summary><b>Architecture diagram</b></summary>

```mermaid
flowchart LR
  subgraph SRC["Data (Transport Stack)"]
    GPS["Bus GPS, Oct 2026<br/>913 M fixes"]
    GTFS["GTFS<br/>stops · routes · timetable"]
    TIX["E-tickets<br/>2.56 M"]
    RT["GTFS-RT live feed<br/>VehiclePositions"]
  end

  subgraph PIPE["Offline pipeline (scripts/00–11)"]
    CLEAN["Clean<br/>duplicates · jumps · gaps"]
    VISITS["Stop visits<br/>50 m stop clusters"]
    OBS["48 M stop-to-stop runs<br/>running time + dwell"]
    MODEL["Travel-time model<br/>stretch × day type × hour<br/>+ 4-level fallback"]
    WAITS["Real waits<br/>from real departures"]
    CROWD["Crowding<br/>load by stretch and hour"]
    CAL["Ranges and calibration<br/>learned on training days"]
  end

  subgraph SERVE["App (app/)"]
    LIVE["Live blend<br/>last 15 min, fades ahead"]
    PLAN["Planner<br/>time-dependent RAPTOR, ≤ 2 changes"]
    API["JSON API<br/>/journeys · /matrix · /traffic<br/>/live/vehicles · /places/search"]
    WEB["Web app<br/>map · 3D · live buses · हिंदी"]
  end

  GPS --> CLEAN --> VISITS --> OBS --> MODEL
  GTFS --> VISITS
  GTFS --> MODEL
  OBS --> WAITS
  OBS --> CAL
  TIX --> CROWD
  RT -- "same stop-visit code" --> LIVE
  MODEL --> PLAN
  WAITS --> PLAN
  CAL --> PLAN
  CROWD --> PLAN
  LIVE --> PLAN
  PLAN --> API --> WEB

  VAL["Validation<br/>held-out week 25–31 Oct<br/>+ Google Maps check"]
  PLAN -.-> VAL
```

</details>

In one line, for a trip leaving at hour *h* on day type *d* (weekday / Saturday / Sunday):

```
total = walk + Σ legs [ wait(route, stop, d, h) + Σ stretches run(s, d, h) + Σ stops passed dwell(stop, d, h) ] + walk
```

`run` and `dwell` are measured from real buses (winsorised means), `wait` from real departures; when a stretch
has too little data, `run` steps down the fallback chain (city hourly factor → city speed → timetable), and
the hour moves along the trip as the bus advances.

1. **GPS → stop visits → stop-to-stop stretches.** Clean (38.5 % duplicates, jumps, gaps), snap to 50 m stop
   clusters, detect stop visits, keep the time between consecutive stops on the same GTFS route, with running time and
   time at the stop separately ([DATA_QUALITY.md](docs/DATA_QUALITY.md)).
2. **Model.** Per stretch × day type × hour (winsorised mean), with a fallback chain for sparse roads and hours
   (stretch-hour → stretch × city hourly factor → city speed at that hour → timetable).
3. **Planner.** Time-dependent, frequency-based RAPTOR (≤ 2 changes) on that model; waits from real headways;
   whole-ride and wait calibration learned from real buses on training days; live blend.

![Bus speed by hour](docs/img/speed_by_hour.png)

Details, assumptions and limits: **[docs/TECH_NOTE.md](docs/TECH_NOTE.md)** · validation:
**[docs/VALIDATION.md](docs/VALIDATION.md)** (stop-to-stop: [validation_results.md](docs/validation_results.md),
whole rides: [RIDE_VALIDATION.md](docs/RIDE_VALIDATION.md), model selection: [EXPERIMENTS.md](docs/EXPERIMENTS.md),
stress: [stress_results.md](docs/stress_results.md)) · crowding checks: [CROWDING_CHECKS.md](docs/CROWDING_CHECKS.md) ·
operator insights: [INSIGHTS.md](docs/INSIGHTS.md)

## Google Maps benchmark

Problem 1 is judged against observed trips and Google Maps. We never scrape Google Maps and used no API key:
Google's times were looked up by hand, under fixed rules.

1. **Collect.** 150 bus-only trips between real bus stops, looked up on Google Maps on Wed 9 Dec, 18:50 to 19:05 IST,
   then checked a second time with "Depart at" set to the same weekday and time. 148 kept (2 dropped: metro or no bus
   route). We take the top card, which leaves at the requested time, so its minutes include the wait.
2. **Compare with reality.** Each trip-day with a real door-to-door time (97) is scored for BusPulse, the timetable
   and Google Maps. Results: [Finale build](#finale-build-11-dec-2026).

| Step | Script |
|---|---|
| Collection page (opens each trip in Maps, bus only; type the minutes, press Enter) | `scripts/21_google_manual_page.py` |
| Review page (re-opens each trip; confirm, change or drop) | `scripts/23_google_review_page.py --csv <file>` |
| Compare BusPulse and Google on the same trips | `scripts/05_google_compare.py --csv <file>` |
| Door-to-door score on the 97 real trips | `scripts/22_combo97.py` |
| Optional, with a Routes API key (call cap so it is never billed) | `scripts/20_google_routes_fetch.py` |

Data and the trip-by-trip table: [docs/google_manual/](docs/google_manual/google_comparison.md).
On Windows run the scripts with `PYTHONIOENCODING=utf-8`.

## Limits (honestly)

About 10 % of stretches have no GPS observation and use fallbacks (the app shows how much of each trip is measured);
waits are expected values, not predictions for a specific bus, and are still ~3 min optimistic on average;
crowding's absolute scale rests on the 3–4 % e-ticket share. The December tests score the model on live positions
recorded from the Transport Stack feed; December fixes arrive every 33 s (October about 11 s), and hours where the
feed went stale are excluded and stated. The Google benchmark is 97 trips: large enough to show a clear gap, small
enough that the exact percentages carry some uncertainty.

## Running it as a public service

Docker, one shared live-feed reader, nightly retrain with a held-out check, monitoring, cost and privacy:
**[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

## Repo

```
config.py        every assumption in one place        run.py           one-command start
app/             gtfs · gpsproc · traveltime · live · gtfsrt · calibration · ridecheck · crowding · planner · handlers · api · serve_stdlib
scripts/         00–11 pipeline, 17–23 road paths, charts, live recorder, December test, Google benchmark
web/index.html   the app (one page)                   docs/            tech note, validation, deployment
tests/           synthetic Delhi + end-to-end tests  bundle/          compact model files for deploys
```

Data: Transport Stack / IIIT Delhi (GPS, tickets), DTC/DoT (GTFS). Map © OpenStreetMap contributors.
