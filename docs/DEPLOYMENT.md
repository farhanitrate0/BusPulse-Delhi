# BusPulse Delhi: deployment and handover

For Delhi Transport and Transport Stack engineers who would run BusPulse as a public service.
Items marked **planned** are not in the code yet; everything else was checked against the repository.

## 1. What runs

| Component | Where | What it does |
|---|---|---|
| Web server | `run.py` | Starts FastAPI with uvicorn (`app.api:app`). Falls back to a stdlib server (`app/serve_stdlib.py`) if FastAPI is missing. |
| Planner and API | `app/` (`api.py`, `handlers.py`, `planner.py`, `traveltime.py`, ...) | Journey planning, stop search, traffic, crowding, health. |
| Web page | `web/index.html` | Single page app, served at `/`. |
| Model bundle | `bundle/` (about 50 MB) | GTFS cache, travel-time tables, calibration, crowding, one replay day. Built by `scripts/09_bundle.py`. |
| Live feed reader | `app/gtfsrt.py`, `app/live.py` | Polls GTFS-RT VehiclePositions in a background thread inside the server and blends fresh bus runs into travel times. Without a feed URL it replays a held-out day. |
| Recorder (optional) | `scripts/19_record_live.py` | Writes new fixes to `data/live_rec/<date>/<hour>.parquet`, for retraining and testing. Runs until stopped. |

Start command (as on Render): `python run.py --host 0.0.0.0 --port $PORT`.
Defaults: port `8000` (or `$PORT`), host `127.0.0.1` (or `$HOST`). API docs at `/docs`.

Environment variables used in production:

| Variable | Value | Notes |
|---|---|---|
| `BUSPULSE_DATA` | `bundle` | Folder with the model. Default is `data/`. |
| `BUSPULSE_GTFSRT_URL` | Transport Stack VehiclePositions.pb URL | Empty means no live feed (replay mode). |
| `BUSPULSE_GTFSRT_HEADERS` | `x-api-key: <key>` | Secret. `;`-separated headers; a bare value is used as `x-api-key`. |
| `BUSPULSE_GTFSRT_POLL_S` | `30` on Render | Poll interval in seconds, default 15. |
| `MALLOC_ARENA_MAX` | `2` | Keeps the threaded server inside 512 MB. |
| `PYTHONUNBUFFERED` | `1` | Logs appear immediately. |
| `PORT`, `HOST` | | Read by `run.py`. |

If `BUSPULSE_GTFSRT_HEADERS` is empty, the reader falls back to the file `$BUSPULSE_DATA/gtfsrt.env`
(one line, same format). That file is for local development only and is gitignored.

## 2. Run with Docker

No Dockerfile is shipped. This one is enough:

```dockerfile
FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ app/
COPY web/ web/
COPY bundle/ bundle/
COPY run.py config.py ./
ENV BUSPULSE_DATA=bundle MALLOC_ARENA_MAX=2 PYTHONUNBUFFERED=1 PORT=8000
EXPOSE 8000
CMD ["python", "run.py", "--host", "0.0.0.0"]
```

```sh
docker build -t buspulse .
docker run -d --name buspulse -p 8000:8000 --memory 1g \
  -e BUSPULSE_GTFSRT_URL="https://dts-backend.transportstack.in/api/dataset/otd/get-file?agency=delhi-buses&category=realtime_gtfs&filename=VehiclePositions.pb" \
  -e BUSPULSE_GTFSRT_HEADERS="x-api-key: $TRANSPORT_STACK_KEY" \
  -e BUSPULSE_GTFSRT_POLL_S=30 \
  buspulse
```

Rules for the key:
- Pass it at run time (`-e`, `--env-file`, or the platform's secret store). Never `COPY` a `gtfsrt.env` into the image and never put it in `ENV`.
- Do not copy `data/` into the image; it may hold `gtfsrt.env`.
- Note: Render uses Python 3.11.9; `requirements.txt` pins the versions the bundle was pickled with, so keep them.

## 3. One live-feed reader for everyone

Each server process runs one poller thread. All users read the same in-memory feed; no user request ever
calls Transport Stack. Why:
- **Rate limits:** the feed is one file for the whole city. Polling it once every 15 to 30 s is enough; per-user polling would hit the provider's limits for no gain.
- **One key:** one service key, one place to rotate it, one place to see errors.
- **Same answer for everyone:** every rider sees travel times blended from the same snapshot.

Consequences for operators:
- Run **one** server instance (one uvicorn worker). If you scale out to several instances, each one polls; **planned:** a single reader process that publishes snapshots to the web workers.
- The recorder (`scripts/19_record_live.py`) is today a second poller with the same key. **Planned:** let the server write the recording so the feed is read once.

## 4. Nightly retrain (planned)

The scripts exist; the nightly schedule and automatic swap do not. Proposed job:

| Step | Script | Notes |
|---|---|---|
| 1. Extract | `scripts/01_gps_extract.py` (archives) or `scripts/20_december_test.py extract` (live recordings) | Fixes to stop-to-stop runs, same code as the live reader (`app/gpsproc.py`). |
| 2. Build model | `scripts/02_build_traveltime.py` | Uses the last 4 weeks of days, minus the last week. |
| 3. Validate | `scripts/04_validate.py`, `scripts/20_december_test.py score` | Score real held-out trips from the last week; MAPE and MAE. |
| 4. Bundle | `scripts/09_bundle.py` | Into a new folder, e.g. `bundle_new/`. |
| 5. Swap | rename folders, restart server | Only if MAPE on the held-out week is not worse than the live bundle. |

- Keep 4 weeks of recordings for training; delete older ones (or archive them cold).
- Keep the previous bundle as `bundle_prev/`. Rollback is: rename it back, restart.
- Run the job off-peak (night), on the same VM or a separate one; it needs more memory than serving.

## 5. Monitoring

| Check | How | Alert when |
|---|---|---|
| Up | `GET /health` (Render `healthCheckPath`) | Not HTTP 200. |
| Feed alive | `/health` field `live`: `polls`, `errors`, `last_error`, `last_poll_utc`, `last_feed_ts`, `vehicles`, `observations` | `last_feed_ts` older than 5 min, or `errors` rising. |
| Feed quality | Hourly fix counts from the recorder | Stale hour: fixes below 25% of the day's median hour, or median fix interval above 2 min. |
| Accuracy | Daily score of yesterday's buses (`scripts/20_december_test.py score`) | MAPE worse than the last 7 day average. **Planned** as a cron job. |
| Memory | Platform metrics (Render dashboard, `docker stats`) | Above 480 MB on a 512 MB instance. |

`/health` also returns `status`, `uptime_s`, `load_s`, GTFS stats, model metadata (`gps_model`) and whether
crowding is loaded. It does **not** report memory today (planned). Measured peak with model v6: 455 MB.

## 6. Cost (rough)

| Option | Fits? | Rough cost |
|---|---|---|
| Render free tier (512 MB) | Yes, runs today. Sleeps when idle, slow first request. | 0 |
| Small VM, 1 vCPU, 1 GB RAM | Yes, with headroom and no sleep | Low, about the price of the smallest paid cloud VM per month |
| Retrain job | Needs a few GB RAM for an hour a night | Small extra, or run on the same VM with swap |

Storage: one weekday of live recording is about 7.5 M fixes, 60 to 85 MB as parquet (measured on
4 to 6 Dec 2026). Four weeks is about 2.5 GB. The bundle is about 50 MB. Bandwidth is small: pages and JSON, gzip on.

## 7. Privacy

- **Data is bus GPS only.** The model uses bus positions, GTFS and aggregated ticket counts. No rider data.
- **No accounts, no tracking, no analytics.** The page stores only the language choice in `localStorage`.
- **Location:** "use my location" is optional. The phone's coordinates are sent once as the `from` of a `/journeys` query to plan the trip; the server does not store them.
- **Address search:** free-text place search is forwarded to Photon (photon.komoot.io, OpenStreetMap) to find coordinates. A government deployment may want a self-hosted geocoder.
- **Logs:** uvicorn runs with `log_level="warning"`, so there are no per-request access logs and no IPs in the app logs. A reverse proxy or the hosting platform may log IPs; turn that off or shorten retention.

## 8. Publishing as a Transport Stack service

Read-only GET API (CORS open, gzip on). Full schema at `/docs` (OpenAPI).

| Endpoint | Purpose |
|---|---|
| `/journeys?from=&to=&depart=&mode=&n=&live=` | Journey options with reliability range and crowding |
| `/matrix` | Travel-time matrix |
| `/stops/search`, `/places/search` | Stop autocomplete, address search |
| `/live/vehicles?bbox=&limit=` | Buses on the map now |
| `/traffic`, `/insights` | Speeds by stretch and hour, slowest stretches |
| `/crowding/route` | Crowding along a route by time of day |
| `/examples`, `/health` | Example trips, status |

```sh
curl "http://localhost:8000/journeys?from=Kashmere%20Gate%20ISBT&to=Nehru%20Place&depart=2026-10-27T08:30&n=3"
```

`from` and `to` take a stop name or `lat,lon`; `mode` is `fastest`, `balanced` or `comfortable`; `live=true` blends live data.

License and credit:
- Code: MIT License (`LICENSE`).
- Data credit, to show in the app and API docs: Transport Stack / IIIT Delhi (GPS, tickets), DTC / Delhi Transport Department (GTFS). Map: OpenStreetMap contributors.
- Before public launch, confirm the Transport Stack data terms for redistribution of derived travel times (planned).
- **Planned** for a public API: versioned path (`/v1/`), rate limits per client, and an uptime target.
