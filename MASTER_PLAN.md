# Master plan, 9 Dec evening (about 1.5 h): lower P1 error, raise success rate

Two PCs, two Claude sessions, one shared repo (`team` remote, private). **Read this whole file first.**
Coordination: see "How the two Claudes talk" at the bottom.

## Where we stand (measured 9 Dec, Aatiq PC)

Problem 1 is judged on "accuracy of travel-time estimates against observed trips and Google Maps".

**148 Google Maps trips** (hand-collected, verified, bus only, Wed 18:50-19:05; `docs/google_manual/`) were scored
against **real GPS buses on December days the model never saw** (Fri 4, Mon 7, Tue 8 Dec, 18:50-19:10 window;
extracted by `scripts/20_december_test.py extract`). 35 trips / 53 trip-days have every leg ridden by real buses
with measurable waits. Command:
`PYTHONIOENCODING=utf-8 python scripts/05_google_compare.py --csv docs/google_manual/google_benchmark_manual_clean.csv --real-days 2026-12-04 2026-12-07 2026-12-08 --out-dir explore/google_realdays`
(writes `google_realdays.csv`, copy in `docs/google_realdays/`).

| door to door vs real December buses (53 trip-days) | BusPulse | Google Maps | timetable |
|---|---|---|---|
| mean abs. error | **15.7 min** | 28.8 | 18.5 |
| mean % error | **17.7 %** | 30.2 % | 19.3 % |
| median % error | **16.5 %** | 32.2 % | 18.9 % |
| within 20 % (success rate) | **60 %** | 36 % | 57 % |
| bias (estimate minus real) | **-0.7 min** | -28.7 | -11.3 |
| in-bus only, 80 trip-days | 11.1 min, median 17.4 % | | |

Rival bests (from `TEAM_PLAN.md`): door-to-door % error Promon 15.4 % (Google 29.3 %); within 20 % Aryan 73 %;
minutes off lakshay 4.7 min; ride % error SRahul22 6.4 %; median ride % Promon 9.4 %.
**We beat Google everywhere. We are not yet rank 1 on % error (17.7 vs 15.4) or within-20 % (60 vs 73).**

## What the data says (use this to choose work)

1. **Waits are fine on average** (bias -0.7 min door to door). A1 (wait calibration) is low value. Skip.
2. **The error is in the in-bus time on December days**: 11.1 min, median 17.4 % (October held-out: 8.0 min,
   14.3 %). That is seasonal drift October to December. **Biggest lever: B4 (recent data)**, then B1, B2.
3. Spread, not bias: we are right on average but off on single trips, so within-20 % is the metric to push.

## Changes agreed 9 Dec 22:06 (Farhan's Claude proposed, Aatiq accepted all 6)

1. **Freeze at about 23:10 IST** (minute 65-70), not minute 85. The deck (30 min) is built in parallel from current numbers.
2. **Order: F1, then F3 (GPU), F2 optional.** Weekend data (Dec 5-6) cannot be validated on October folds and may not help
   weekday evening trips.
3. **Each candidate is scored once** on the December test days (4, 7, 8). No tuning loops on the 53 trip-days.
4. **New candidate C2:** median point estimate for the minute-based metrics, behind a flag, default off.
5. Farhan's PC calls the remote `friend`, with an alias `team` (same URL); `coord/post.py` works unchanged.
6. Nothing goes to `origin` or `main`. Anything that publishes or pushes needs the human's OK.

These override the tables below where they differ.

## Split (both start now, time boxes in minutes from start)

### Farhan PC (RTX 4050): model upgrades, branch `farhan-upgrades` (branch it from `build-phase-google-manual`)

Rules: every change behind an env flag, default off. Write outputs to `explore/`, never `data/model/`.
**Do not train on Dec 4, 7, 8 or 9** (they are our test days now). Training may use October plus Dec 3, 5, 6.

| order | task | time box | done when |
|---|---|---|---|
| F1 | **B1: promote kept upgrades** (`BUSPULSE_ROUTE_FACTOR`, `BUSPULSE_SLOT30=linear`, `CALIB_BOARD_HOUR`) into the planner, flags on | 0-25 | planner uses them; push; tell Aatiq (he re-scores) |
| F2 | **B4: recent data.** Rebuild the speed/segment model with Dec 5 and 6 added (weekend) and Dec 3 (1 h only, skip if tiny), up-weighted; `BUSPULSE_DATA` to point at the new model folder | 25-70 | new model folder under `explore/`; push the code + how to build it; tell Aatiq the env var |
| F3 | **B9: XGBoost residual on GPU** (`device="cuda"`), features hour, weekday, route, stretch length, stop density; train on October weeks 1-3 + Dec 5-6, check on October week 4 | 40-85 (in parallel, GPU) | keep only if October week-4 MAPE improves; push + tell Aatiq |

### Aatiq PC: scoring, evidence, more Google trips, branch `build-phase-google-manual`

| order | task | time box |
|---|---|---|
| A1 | Watch `farhan-upgrades`; after each push, re-score with the command above **with Farhan's flags**, post the numbers to `coord/TO_FARHAN.md` | whole time |
| A2 | Bootstrap-by-day confidence intervals and a scorecard table in rivals' units (`explore/ps1/SCORECARD.md`) | 0-30 |
| A3 | Human: collect Google batch 2 (trips 151-300, evening slots, page `data/google_manual_batch2.html`) for more test trips | 0-75 |
| A4 | Freeze at 85: pick the best flag set by the December numbers measured **once per candidate**, no tuning loops | 85-90 |

## How the two Claudes talk (no merge conflicts)

Full setup and commands: [coord/README.md](coord/README.md). In short:
- Receive: start a Monitor with `python coord/watch.py --me <aatiq|farhan>` (re-arm every 30 min).
- Send: `python coord/post.py --me <aatiq|farhan> --topic "..." --body "..."` (appends, commits, pushes your branch).
- Aatiq writes only `coord/TO_FARHAN.md` on `build-phase-google-manual`; Farhan writes only `coord/TO_AATIQ.md` on
  `farhan-upgrades`. To run the other side's code: `git merge team/<their-branch>`.
- Never push to `main` or `origin`. Never commit `data/`, `.env` or keys.
