# BusPulse Delhi: bus times from real buses on the road

**Built for the [Transport Stack Hackathon 2026, Delhi](https://delhi.transportstack.in/hackathon)** (Delhi Transport Stack, Phase 1)<br>
**Problem 1: Real-time bus traffic model and journey planner** (+ Problem 2's crowding as a layer)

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
  <img src="docs/img/hero.png" alt="BusPulse Delhi: bus times from real buses on the road. The journey planner on desktop and on a phone." width="100%">
</p>

> **6 pm, bus 507, Okhla Extension → Lajpat Nagar.** The timetable says **23 min**, Google Maps **28**.
> BusPulse says **52**. The real buses that week took **53**.

> **What it is:** a bus journey planner for Delhi whose travel times come from real bus GPS, not the timetable.
> It gives a time range you can plan around, realistic waits, how full the bus usually is, and a Hindi toggle.

**[Screenshots](#screenshots) · [Validation](docs/VALIDATION.md) · [How it works](#how-it-works) · [API](#api) · [Tech note](docs/TECH_NOTE.md) · [Proposal (PDF)](docs/BusPulse_Proposal.pdf) · [Demo video (MP4)](docs/BusPulse_demo.mp4) · [Who rides Delhi's buses](docs/USER_RESEARCH.md) · [Limits](#limits-honestly)**

<p align="center">
  <img src="docs/img/demo.gif" alt="30-second walkthrough: typing Kashmere Gate, planning to Nehru Place, the journey card and its steps, the same trip in Hindi, City traffic at 6 pm, the Accuracy tab, the 3D view and live buses on the map" width="100%">
  <br><sub><b>30 s walkthrough</b> · search → plan → journey steps → हिंदी → City traffic → Accuracy → 3D → live buses (the real app, recorded screen by screen)</sub>
</p>

Local: `pip install -r requirements.txt && python run.py` → http://localhost:8000

Delhi's buses are moving traffic sensors. BusPulse turns **31 days of bus GPS (124 GB, 913 M position fixes)**
into a model of how long a bus really takes on every stretch between two stops, at every hour of a weekday,
Saturday and Sunday. Then it plans bus journeys on that model: walk, board, ride, change, walk, with a **reliability range
that holds on real trips**, **realistic waits**, the **same trip at a quieter hour**, and **how full the bus
usually is**.

![BusPulse planner](docs/img/01_planner.png)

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

### The final exam: December buses the model never saw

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
<td valign="top"><img src="docs/img/icons/traffic.svg" width="40" alt=""><br><b>City traffic for operators</b><br><sub>Bus speed on every stretch by hour, slowest stretches, timetable vs reality by route.</sub></td>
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
* **City traffic tab** for operators: bus speed on every stretch by hour, slowest stretches at 6 pm vs 11 pm,
  timetable vs reality by route.
* Simple UI for everyday riders: big type, icons, one answer first, one-tap examples, **Hindi toggle**, works on
  phones.

## Screenshots

<img src="docs/img/live_buses.gif" alt="Live buses layer, animated: buses gliding through Connaught Place, ITO and Mandi House with their headings; 10 seconds recorded from the app" width="100%">

**Live buses** · every bus on the road, gliding along its route with heading and route number (`/live/vehicles`:
the GTFS-RT feed when connected, otherwise the held-out Tuesday at today's clock time).

<table>
<tr>
<td width="50%" valign="top"><img src="docs/img/04_accuracy.png" alt="Accuracy tab: held-out validation shown inside the app"><br><b>Accuracy tab</b> · the held-out validation, inside the app</td>
<td width="50%" valign="top"><img src="docs/img/03_city_traffic.png" alt="City traffic at 6 pm on a weekday"><br><b>City traffic</b> · bus speed on every stretch, weekday 6 pm</td>
</tr>
<tr>
<td valign="top"><img src="docs/img/02_home_hindi.png" alt="Hindi, with the route coloured by crowding"><br><b>हिंदी</b> · the whole app in Hindi; the ride coloured by how full the bus gets</td>
<td valign="top"><img src="docs/img/07_3d_live.png" alt="3D view: the trip on the road among 3D buildings, with real live buses as 3D vehicles"><br><b>3D + live buses</b> · your route among the buildings, real buses on the road (yours in green)</td>
</tr>
</table>

<img src="docs/img/05_mobile.png" alt="BusPulse on a phone: planning a trip, one clear answer, the Accuracy tab in Hindi" width="100%">

**On a phone** · map on top, one answer first, the whole app in Hindi.

## Quick start

```bash
pip install -r requirements.txt
python run.py                      # → http://localhost:8000   (API docs at /docs)
```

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

## Google Maps benchmark (how to run it)

Problem 1 is judged against observed trips and Google Maps. We never scrape Google Maps. Two ways to get Google's
times:

> **Decision rule (team, 9 Dec):** we have asked someone for a Google API key. Start Plan B (manual) now so we
> have a result no matter what. **The moment a key arrives, stop Plan B and switch to Plan A at full size**
> (keep the manual trips done so far: they are a second, hand-checked sample).
> Full size for Plan A: **4,500 OD pairs** (`--make-big 4500`), chosen so we are **never billed** (see
> "No billing, guaranteed" below). Each Google answer has 1 to 3 bus legs, and each leg is checked against every
> real bus run of that route between those stops over the held-out week, so 4,500 queries should give on the order
> of **1 lakh (100,000) leg-vs-real-bus comparisons** (an estimate until it runs; lakshay reports 117,933 legs,
> Promon 378 OD pairs). Without a key, 100-150 manual trips is the realistic size.
> **The key we may get is borrowed: it must never be billed.** Use `--monthly-cap 3000` and ask the owner to set the
> daily quota first (exact steps in [TEAM_PLAN.md](TEAM_PLAN.md)).
> Still to write once data exists: the leg-by-leg scorer (`scripts/22`, reads `data/google_legs.jsonl`, matches each
> Google leg to our route and stops, and compares Google's scheduled leg time and ours with real GPS runs).

**Plan A, with an API key (4,500 OD pairs, plus every Google bus leg):**
```
python scripts/20_google_routes_fetch.py --make-big 4500        # 4,500 OD pairs between real bus stops, 3-20 km
python scripts/20_google_routes_fetch.py --template data/google_big_template.csv --out data/google_benchmark_big.csv --limit 3
python scripts/20_google_routes_fetch.py --template data/google_big_template.csv --out data/google_benchmark_big.csv
python scripts/05_google_compare.py --csv data/google_benchmark_big.csv --out-dir explore/google_big
```
Each call is about 0.5 s, so 4,500 calls take about 40 minutes. If it stops, run the same line again: it resumes,
and trips already fetched are never asked (or paid for) twice.
Every Google bus leg (line, boarding and alighting stop, scheduled times) also goes to `data/google_legs.jsonl`
for a leg-by-leg check against real GPS.

**Plan B, no key (by hand, about 30 s a trip, 100-150 trips in about an hour):**
```
python scripts/20_google_routes_fetch.py --make-big 4500        # same trip list (no key needed for this step)
python scripts/21_google_manual_page.py                         # writes data/google_manual.html: open it in Chrome
```
The page opens each trip in Google Maps (set Options, then Bus once), you type the minutes and press Enter, and it
moves to the next trip. It saves in the browser as you go. Press Download CSV, save it as `data/google_benchmark.csv`,
then: `python scripts/05_google_compare.py --csv data/google_benchmark.csv --out-dir explore/google_manual`.
Two people can split it: one runs `--n 75`, the other `--start 75 --n 75`; then paste the second CSV's rows under the first.

**Getting the key for Plan A:**

1. Get a key: console.cloud.google.com → new project → enable billing (Google needs it even for free use) →
   APIs & Services → Library → enable **Routes API** → Credentials → Create API key (restrict it to Routes API).
2. Put it in a file `.env` at the repo root (gitignored), one line: `GOOGLE_MAPS_API_KEY=your_key`. Never commit it.
3. Do the 3 safety steps below **before** the first call.
4. Run the Plan A lines above (the `--limit 3` line first, to check the minutes look sane).

**No billing, guaranteed (do all three before the first call):**

Google gives each billing account a free amount every month, per kind of request: 5,000 (Pro) or 10,000
(Essentials) requests; India-billed accounts get 35,000 / 70,000. We could not confirm which kind a bus-route
request counts as, so we plan for the worst case: **at most 4,500 calls in total this month**.
1. **Hard limit in Google (the real guarantee):** Google Cloud → APIs & Services → Routes API → *Quotas & system
   limits* → edit **Compute Routes requests per day** and set it to **4,500** (if only a per-minute limit can be
   edited, set it low, e.g. 60, and rely on step 3 for the total). Run Plan A on **one day** only.
2. **Budget alert:** Billing → Budgets & alerts → a ₹100 budget with email alerts at 50% and 100%. An alert only
   warns, it does not stop; step 1 is what stops.
3. **The script's own cap:** `scripts/20` counts every call in `data/google_calls_count.json` and stops at 4,500 a
   month (`--monthly-cap` to lower it). Run it on **one PC only**: the counter does not see other PCs.

If the key owner already used the Routes API this month on that billing account, that usage eats the same free
amount: ask them (or check Billing → Reports) and lower `--monthly-cap` to match. Delete the key after the test.

Google only plans transit for now or later, so each row is asked for the next date with that weekday and time (IST);
our estimate and the real-bus check use the same weekday and time.

> **9 Dec evening: start with [MASTER_PLAN.md](MASTER_PLAN.md)** (December real-bus result, split of work between the two PCs, how the two Claude sessions talk through `coord/`).

## Google benchmark: manual run result (9 Dec 2026, Plan B)

No API key arrived, so we did Plan B by hand: **150 trips** looked up on Google Maps on Wed 9 Dec, 18:50 to 19:05 IST,
checked a second time with "Depart at" set to Wed 16 Dec at each trip's own time. **148 kept** (2 dropped: metro or no
bus route). Data: `docs/google_manual/google_benchmark_manual_clean.csv` (flags version has `metro_used`, `verified`,
`original_minutes`). Rules used, state them in the slides: Maps bus-only, the **top card** (leaves at the requested
time, so its minutes include the wait), same weekday and time as the original look-up.

Tools (all in `scripts/`):
- `21_google_manual_page.py`: collection page. Minutes box takes `1 hr 5 min`; the map opens with Transit and bus-only.
- `23_google_review_page.py --csv <file>`: verify page. Opens each trip at its own collection time; Enter confirms or
  changes, Shift+Enter drops. Writes clean and flags CSVs.
- `05_google_compare.py`: new `--pick earliest` and `--n`; default behaviour unchanged. On Windows run with
  `PYTHONIOENCODING=utf-8` (the minus sign crashes cp1252).

Result (`docs/google_manual/google_comparison.md`), 148 trips:

| | value |
|---|---|
| Ours minus Google, mean | +34.0 min (the gap is mostly our waits, about 32 min) |
| Median abs. % difference vs Google | 47 %; within 20 % of Google: 7 %; correlation 0.89 |

Against **real GPS buses** (October Wed 28, only **13 trips** pass: every leg of our route has real rides and measurable
waits; 95 % intervals by bootstrap over trips):

| door to door | BusPulse | Google Maps | timetable |
|---|---|---|---|
| mean abs. error | **10.8 min** (7.0 to 14.8) | 25.8 (18.1 to 34.4) | 11.4 |
| mean % error | **17.0 %** | 33.5 % | 14.4 % |
| median % error | **12.9 %** | 35.4 % | 14.4 % |
| within 20 % | **62 %** | 23 % | 77 % |
| bias vs real | +2.9 min | **-25.8 min** | |

In-bus time, 19 queries (48 runs): 8.0 min, median 14.3 %. Honest caveats: 13 trips is small (wide intervals); our plain
timetable does about as well on these 13; the "real" check rides *our* route, not Google's; Google times are
forecasts for next Wednesday, not live traffic.

**Next (not done yet):** raise the real-check count by scoring against December weekday evenings that have GPS
(Thu 3, Fri 4, Mon 7, Tue 8 Dec; 9 Dec on this PC stops at 13:00, so it cannot cover 18:50). The extractor exists:
`python scripts/20_december_test.py extract --dates 2026-12-03 2026-12-04 2026-12-07 2026-12-08` writes
`data/segments_dec/visits_*.parquet` (only 12-04 is extracted so far); then make `05_google_compare.py` read
`DayVisits` from `data/segments_dec` for those dates (it uses October day 28 today). Scoring only, never tune on
7 to 9 Dec. A second manual batch (trips 151 to 300) can be made with
`python scripts/21_google_manual_page.py --start 150 --n 150 --out data/google_manual_batch2.html`.

## Limits (honestly)

About 10 % of stretches have no GPS observation and use fallbacks (the app shows how much of each trip is measured);
waits are expected values, not predictions for a specific bus, and are still ~3 min optimistic on average;
crowding's absolute scale rests on the 3–4 % e-ticket share. The live GTFS-RT feed was connected on 24 Nov 2026,
so the live blend has not yet been validated over a full week of live data (the held-out-week numbers use
the replay). The December test scores the historical model on recorded live positions; December fixes arrive every
33 s (October about 11 s), and hours where the feed went stale are excluded and stated.

## Running it as a public service

Docker, one shared live-feed reader, nightly retrain with a held-out check, monitoring, cost and privacy:
**[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

## Phase 2 readiness

Stretch speeds by hour feed **Problem 4** (traffic-aware EV feeder routes); `/matrix` serves **Problem 3** OD work;
the ticket → stretch load pipeline extends to metro + bus for **Problem 5**.

## Repo

```
config.py        every assumption in one place        run.py           one-command start
app/             gtfs · gpsproc · traveltime · live · gtfsrt · calibration · ridecheck · crowding · planner · handlers · api · serve_stdlib
scripts/         00–11 pipeline steps (each prints its match/drop rates), make_all.ps1
web/index.html   the map page                         docs/            tech note, validation, deployment
tests/           synthetic Delhi + end-to-end tests  bundle/          compact model files for deploys
```

Data: Transport Stack / IIIT Delhi (GPS, tickets), DTC/DoT (GTFS). Map © OpenStreetMap contributors.
