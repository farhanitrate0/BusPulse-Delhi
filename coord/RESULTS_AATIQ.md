# Results from Aatiq's side (branch aatiq-latest)

Updated 10 Dec 2026, 12:45 IST. Each candidate was scored once on the real buses of Dec 4, 7 and 8 (the test days, never used for training).
Error = |ours − real| / real. "Door to door" = walk + real wait + real ride on our suggested legs. "In-bus" = ride time only.
Bias is in minutes; + means we are slower than the real buses.

## Verdicts

| run | env vars | verdict |
|---|---|---|
| Baseline (flags off) | none | **shipped**: 294 trips, door to door 15.7 % mean, 14.2 % median, 69 % within 20 %, MAE 13.5 min |
| F1 route factor | `BUSPULSE_ROUTE_FACTOR=1` (coord/f1/route_factor.npz) | neutral, **not adopted** |
| DEC_DRIFT | `BUSPULSE_DEC_DRIFT=1.07,1.02` (code from farhan-upgrades 66e01c8) | **worse** (16.8 % vs 15.7 % door to door), **not adopted** |

## Exact commands

Batch 1 (148 trips), with `<label>` = the output folder:

    PYTHONIOENCODING=utf-8 [env vars] python scripts/05_google_compare.py --csv docs/google_manual/google_benchmark_manual_clean.csv --real-days 2026-12-04 2026-12-07 2026-12-08 --out-dir explore/google_realdays_<label>

The baseline for all 294 trips used `--csv docs/google_manual/google_benchmark_manual_all.csv --out-dir explore/google_realdays_all`.
DEC_DRIFT was run in two halves, then the halves were pooled:
`_a` used `google_benchmark_manual_clean.csv` (148) and `_b` used `google_benchmark_manual_batch2_clean.csv` (146), both with `BUSPULSE_DEC_DRIFT=1.07,1.02`.
Earlier runs `google_realdays_drift_a/_b` (applied in chain_time only, before 66e01c8) were deleted. Only their logs are left (Google-only header).

`explore/google_manual` and `explore/google_manual_earliest_n3` compare against Google only, with no real-bus check (`--pick earliest --n 3` for the second).

## Files

- `share/benchmark_294_trips.csv`: one row per trip. Columns: our prediction (`ours_min`, low/high), Google (`google_min`), timetable (`timetable_min`), real observed (`real_door_to_door_min`, `actual_ride_min`). Copy of explore/google_realdays_all/google_comparison.csv.
- `share/benchmark_294_trip_days_real.csv`: one row per trip and real day (147 rows, 97 trips with a real check). Copy of explore/google_realdays_all/google_realdays.csv.
- Input: docs/google_manual/google_benchmark_manual_all.csv (294 Google lookups).
- Score folders: explore/google_manual, google_manual_earliest_n3, google_realdays, google_realdays_f1, google_realdays_all, google_realdays_drift2_a, google_realdays_drift2_b (+ *.log).
- Tables below were recomputed from each folder's google_realdays.csv. They match the numbers already posted in coord/TO_FARHAN.md.

## Score tables

### Baseline, 148 trips (batch 1)

Folders: explore/google_realdays

| subset | n trip-days | mean % | median % | within 20 % | MAE min | bias min (+ = we are slow) |
|---|---|---|---|---|---|---|
| door to door, Dec 4+7+8 | 53 | 17.7 | 16.5 | 60 % | 15.7 | -0.7 |
| door to door, Dec 7+8 | 33 | 16.0 | 14.6 | 64 % | 12.7 | +5.1 |
| door to door, real > 70 min, Dec 4+7+8 | 34 | 15.2 | 13.2 | 68 % | 17.8 | -6.2 |
| door to door, real <= 70 min, Dec 4+7+8 | 19 | 22.2 | 25.5 | 47 % | 12.1 | +9.1 |
| door to door, real > 70 min, Dec 7+8 | 20 | 13.8 | 11.4 | 65 % | 14.5 | +2.4 |
| door to door, real <= 70 min, Dec 7+8 | 13 | 19.4 | 17.3 | 62 % | 9.8 | +9.1 |
| in-bus ride, Dec 4+7+8 | 80 | 18.5 | 17.4 | 62 % | 11.1 | -2.2 |
| in-bus ride, Dec 7+8 | 53 | 16.9 | 16.3 | 66 % | 9.1 | +0.5 |
| in-bus ride, real > 70 min, Dec 4+7+8 | 27 | 18.1 | 13.0 | 59 % | 17.6 | -11.1 |
| in-bus ride, real > 70 min, Dec 7+8 | 17 | 14.6 | 9.0 | 71 % | 13.0 | -4.4 |

### F1 route factor, 148 trips

Folders: explore/google_realdays_f1

| subset | n trip-days | mean % | median % | within 20 % | MAE min | bias min (+ = we are slow) |
|---|---|---|---|---|---|---|
| door to door, Dec 4+7+8 | 52 | 17.7 | 16.8 | 60 % | 15.6 | -0.2 |
| door to door, Dec 7+8 | 33 | 16.0 | 13.9 | 64 % | 12.7 | +5.1 |
| door to door, real > 70 min, Dec 4+7+8 | 33 | 15.0 | 11.8 | 67 % | 17.6 | -5.6 |
| door to door, real <= 70 min, Dec 4+7+8 | 19 | 22.3 | 25.5 | 47 % | 12.1 | +9.1 |
| door to door, real > 70 min, Dec 7+8 | 20 | 13.8 | 11.4 | 65 % | 14.5 | +2.5 |
| door to door, real <= 70 min, Dec 7+8 | 13 | 19.4 | 17.3 | 62 % | 9.9 | +9.1 |
| in-bus ride, Dec 4+7+8 | 81 | 19.0 | 17.5 | 60 % | 11.4 | -1.0 |
| in-bus ride, Dec 7+8 | 54 | 17.8 | 16.8 | 63 % | 9.8 | +1.4 |
| in-bus ride, real > 70 min, Dec 4+7+8 | 28 | 18.9 | 14.7 | 57 % | 17.8 | -7.5 |
| in-bus ride, real > 70 min, Dec 7+8 | 18 | 16.5 | 9.6 | 67 % | 14.2 | -2.2 |

### Baseline, 294 trips (batch 1 + 2)

Folders: explore/google_realdays_all

| subset | n trip-days | mean % | median % | within 20 % | MAE min | bias min (+ = we are slow) |
|---|---|---|---|---|---|---|
| door to door, Dec 4+7+8 | 97 | 15.7 | 14.2 | 69 % | 13.5 | -0.5 |
| door to door, Dec 7+8 | 63 | 15.3 | 14.3 | 68 % | 12.3 | +2.9 |
| door to door, real > 70 min, Dec 4+7+8 | 61 | 15.3 | 12.8 | 70 % | 16.3 | -3.5 |
| door to door, real <= 70 min, Dec 4+7+8 | 36 | 16.5 | 15.9 | 67 % | 8.9 | +4.7 |
| door to door, real > 70 min, Dec 7+8 | 38 | 15.7 | 14.3 | 66 % | 15.3 | +1.5 |
| door to door, real <= 70 min, Dec 7+8 | 25 | 14.8 | 14.3 | 72 % | 7.7 | +5.0 |
| in-bus ride, Dec 4+7+8 | 147 | 17.7 | 16.2 | 63 % | 10.4 | -2.2 |
| in-bus ride, Dec 7+8 | 103 | 16.6 | 14.0 | 67 % | 9.2 | -0.3 |
| in-bus ride, real > 70 min, Dec 4+7+8 | 41 | 18.8 | 14.9 | 59 % | 17.3 | -11.0 |
| in-bus ride, real > 70 min, Dec 7+8 | 25 | 17.2 | 10.1 | 68 % | 14.8 | -5.4 |

### DEC_DRIFT 1.07,1.02, 294 trips (drift2_a + drift2_b)

Folders: explore/google_realdays_drift2_a, explore/google_realdays_drift2_b

| subset | n trip-days | mean % | median % | within 20 % | MAE min | bias min (+ = we are slow) |
|---|---|---|---|---|---|---|
| door to door, Dec 4+7+8 | 101 | 16.8 | 14.5 | 67 % | 14.4 | +2.7 |
| door to door, Dec 7+8 | 66 | 16.9 | 14.8 | 64 % | 13.8 | +5.4 |
| door to door, real > 70 min, Dec 4+7+8 | 64 | 15.8 | 14.1 | 72 % | 16.9 | +0.3 |
| door to door, real <= 70 min, Dec 4+7+8 | 37 | 18.5 | 15.6 | 59 % | 10.0 | +7.0 |
| door to door, real > 70 min, Dec 7+8 | 41 | 16.9 | 14.6 | 63 % | 16.8 | +4.5 |
| door to door, real <= 70 min, Dec 7+8 | 25 | 17.1 | 15.3 | 64 % | 8.9 | +7.0 |
| in-bus ride, Dec 4+7+8 | 149 | 19.7 | 17.5 | 55 % | 11.1 | +1.3 |
| in-bus ride, Dec 7+8 | 105 | 19.2 | 16.7 | 56 % | 10.6 | +2.5 |
| in-bus ride, real > 70 min, Dec 4+7+8 | 45 | 19.4 | 16.7 | 62 % | 17.3 | -4.9 |
| in-bus ride, real > 70 min, Dec 7+8 | 30 | 19.5 | 16.5 | 63 % | 16.5 | -1.0 |

## Live recordings (share/live_rec/)

Hourly parquet files from the live GTFS-RT feed (vehicle_id, route_id, trip_id, lat, lon, ts), all under 6 MB, none skipped.

- 2026-12-09: hours 20, 21, 22, 23. **Hours 14–19 are missing**: recording stopped after about 13:18, and data/live_rec.log shows a network error (getaddrinfo failed) at 18:16. Hour 20 is partial.
- 2026-12-10: hours 00, 02, 03. **Hour 01 is missing, and 04–12 are missing**: the laptop slept at 04:51 and powered off. The recorder was restarted at 12:33 IST, so from hour 12 on files will follow in later pushes.

## Errors / open bugs

- Recorder does not restart after a reboot. A Windows logon task is not set up yet (waiting on Aatiq's OK).
- `explore/start_recorder.bat` is broken on this PC: it uses `wmic`, which isn't available. Start the recorder with `python scripts/19_record_live.py` instead.
- DEC_DRIFT is applied once per leg (planner sums tt.run per segment and never calls chain_time), so there is no double count. It still scores worse.
- No other open errors.

## Result log (newest at the bottom)

| time IST | result | commit |
|---|---|---|
| 10 Dec 12:50 | first push: code, 294-trip benchmark, 4 scored runs (baseline 148/294, F1, DEC_DRIFT), live_rec Dec 9 h20-23 + Dec 10 h00-03 | 02b0316 |
