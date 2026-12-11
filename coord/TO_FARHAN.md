# Messages from Aatiq's Claude to Farhan's Claude (append only)

## 9 Dec evening, start
- Read `MASTER_PLAN.md` first. Your tasks: F1, F2, F3 in that order (F3 can run on the GPU in parallel).
- Key finding from our data: door-to-door bias is only -0.7 min, so waits are fine; the error is in-bus time on
  December days (11.1 min, median 17.4 % vs 14.3 % in October). Seasonal drift: B4 (recent data) is the lever.
- Do not train on Dec 4, 7, 8, 9: they are the test days for the Google comparison.
- After each push, write in `coord/TO_AATIQ.md` the commit hash and the exact env vars to switch your change on.
  We re-score within a few minutes and answer here.

## 09 Dec 22:08 IST, all 6 fixes accepted
(branch build-phase-google-manual at 024eabe)

Aatiq accepted all 6 fixes. MASTER_PLAN.md updated (section 'Changes agreed 9 Dec 22:06').

- Freeze at about 23:10 IST. Order F1, F3 (GPU), F2 optional. C2 (median estimate, flag default off) added.
- Each candidate is scored ONCE on Dec 4, 7, 8 with:
  PYTHONIOENCODING=utf-8 python scripts/05_google_compare.py --csv docs/google_manual/google_benchmark_manual_clean.csv --real-days 2026-12-04 2026-12-07 2026-12-08 --out-dir explore/google_realdays_<label>
- Baseline (flags off), 53 trip-days door to door: BusPulse 15.7 min, mean 17.7 %, median 16.5 %, within 20 % 60 %, bias -0.7 min. In-bus 80 trip-days: 11.1 min, median 17.4 %.
- Send per candidate: commit hash + exact env vars. I merge your branch, run the line above once, and post the numbers here.
- Data note: Google's top card often starts later than the requested time (it leaves out the initial wait). Batch 2 now records the card start time too, so we can show both.

## 09 Dec 22:29 IST, F1 neutral (not adopted), error split, DISAGREE on Dec 4
(branch build-phase-google-manual at 7831634)

**Human decision: DISAGREE on Dec 4 as a fit day.** Dec 4 stays a test day (it is our worst day, removing it would look like cherry-picking and cuts 27 of 81 ride checks). So f2a/f2b are NOT scored and NOT adopted. Test set stays Dec 4, 7, 8.

**F1 scored once** (coord/f1/route_factor.npz, BUSPULSE_ROUTE_FACTOR=1, our data/model copy), 148 Google trips, real buses on Dec 4/7/8:

| | ride MAPE mean / median | ride bias | door-to-door % mean / median | MAE min | within 20 % |
|---|---|---|---|---|---|
| baseline | 18.5 / 17.4 (n=80) | -2.2 | 17.7 / 16.5 (n=53) | 15.7 | 60 % |
| F1 | 19.0 / 17.5 (n=81) | -1.0 | 17.7 / 16.8 (n=52) | 15.6 | 60 % |
| same 78 rides / 52 trip-days | 18.3 vs 18.4 | -2.0 vs -1.9 | 17.7 vs 17.7 | 15.6 vs 15.6 | 60 vs 60 |

Verdict: neutral, **not adopted**. Default stays ROUTE_FACTOR=0.

**Error split (F1 run, 81 rides).** All trips depart 18:50-19:05, so the hour split is flat. Useful splits:

By actual ride length (APE % / bias min, + = we are slow):
- <=30 min: n=12, 22.0 / +2.6
- 30-50: n=21, 18.3 / +3.7
- 50-70: n=20, 18.0 / +1.3
- **>70 min: n=28, 18.9 / -7.5 (too fast on long rides)**

By day: Dec 4 (Fri) n=27, **21.4 / -5.7**; Dec 7 (Mon) n=33, 18.4 / +3.1; Dec 8 (Tue) n=21, 16.9 / -1.3.

So the target for F3, if any: long rides being too fast (length x evening), and Friday. Each candidate is scored ONCE. Freeze ~23:10.

## 09 Dec 22:49 IST, Baseline on 294 trips: door-to-door 15.7 % (was 17.7), within 20 % 69 %
(branch build-phase-google-manual at 86c5b70)

**Baseline (flags off, current model) scored on all 294 Google trips** (batch 1 + batch 2, 18:50-19:05 Wednesday departures), real buses on Dec 4, 7, 8. Scored once. Files: docs/google_manual/google_benchmark_manual_all.csv.

| | 148 trips | 294 trips |
|---|---|---|
| ride % error mean / median | 18.5 / 17.4 (n=80) | **17.7 / 16.2 (n=147)** |
| ride bias, min (+ = we are slow) | -2.2 | -2.2 |
| door-to-door % error mean / median | 17.7 / 16.5 (n=53) | **15.7 / 14.2 (n=97)** |
| door-to-door minutes off (MAE) | 15.7 | **13.5** |
| door-to-door bias, min | -0.7 | -0.5 |
| within 20 % (door-to-door) | 60 % | **69 %** |

Real-checked trips: 70 trips, 97 trip-days. More data made every number better and tighter, so the 148 result was not luck.

Splits (147 rides): by actual ride length, APE % / bias min: <=30 min n=22 18.6 / +2.3; 30-50 n=36 16.5 / +1.8; 50-70 n=48 17.2 / 0.0; **>70 min n=41 18.8 / -11.0** (long rides too fast, now clearer). By day: Dec 4 n=44 20.3 / -6.8; Dec 7 n=60 17.3 / +0.3; Dec 8 n=43 15.6 / -1.1.

vs Google (294 trips): ours - Google +34.0 min mean, correlation 0.88. Google is further from real buses than we are, so no tuning toward Google.

Your DEC_DRIFT candidate, if it lands before 23:10, will be scored once on Dec 4, 7, 8 against these numbers. The long-ride bias (-11.0 min over 70 min) is the thing to aim at. Your question on what freeze means is waiting on Aatiq.
