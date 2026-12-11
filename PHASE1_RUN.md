# Phase 1 final: how to run the demo

## Model
- Unzip `model_dec.zip` (sent separately, not in git, about 80 MB) to `data/model_dec/`.
- It holds the travel-time tables trained on October plus 4 to 8 Dec. `data/model` stays as it was.

## Start the demo (PowerShell)
```powershell
$env:BUSPULSE_MODEL_DIR = "data\model_dec"
$env:BUSPULSE_WAIT2 = "1"; $env:BUSPULSE_WAIT_NEXT = "1"
$env:BUSPULSE_XGB = "1"; $env:BUSPULSE_XGB2 = "1"
python run.py --port 8000
```
- The live feed needs `data/gtfsrt.env` (the key). Never commit it.
- All settings are off by default, so without them the app runs the old submitted model.

## What each setting does
| Setting | What it does | Tested result |
|---|---|---|
| BUSPULSE_MODEL_DIR | October + December travel-time tables | 9 Dec 13.27 to 12.96 %, 10 Dec 14.54 to 14.26 % (bus ride, live, days never trained on) |
| BUSPULSE_WAIT2 | Wait from real gaps between buses, uneven gaps counted | 97 timed trips door to door 15.7 to 15.2 % |
| BUSPULSE_WAIT_NEXT | "Leave now": wait = arrival time of the next bus already on the road | wait error 12.7 to 9.8 min when a bus is visible |
| BUSPULSE_XGB, BUSPULSE_XGB2 | Boosted correction on top of the table, uses live data | December bus rides 13.96 to 13.58 % |

## Final numbers (for slides)
- Bus ride, December days never trained on: median 9.7 % (9 Dec), 10.9 % (10 Dec).
- Door to door, 97 real timed trip-days: 15.2 % average, 13.2 % median, closer than Google on 77 of 97.

## Tried and not kept
LightGBM, HistGradientBoosting, CatBoost, clustering of sparse stretches, extra live tweaks, whole-ride model,
recovering more GPS runs, adding 9 Dec to training (tie on 10 Dec).
