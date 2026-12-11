# Team plan, build phase (9 to 11 Dec 2026)

For the teammate continuing while Farhan sleeps. Deadlines: **build 9 Dec 23:59 IST**, **slides PDF 10 Dec 18:00**,
finals 11 Dec at IIIT Delhi. Problem 1 is judged on: "Accuracy of travel-time estimates against observed trips and
Google Maps". Our goal: **rank 1 on every P1 error and success metric** versus the other teams.

## Step 1. Google times (start as soon as you wake up)

Full commands are in README, section "Google Maps benchmark (how to run it)".

1. **Start Plan B (manual) straight away**, so we have a result no matter what:
   `python scripts/20_google_routes_fetch.py --make-big 4500` then `python scripts/21_google_manual_page.py`,
   open `data/google_manual.html` in Chrome. About 30 s a trip.
2. **If the borrowed API key arrives, switch to Plan A.** Keep the manual trips you already did (second sample).
3. **If no key, keep doing manual trips** (see the stopping rule below). Run the comparison every 50 trips:
   `python scripts/05_google_compare.py --csv data/google_benchmark.csv --out-dir explore/google_manual`.

### The key is someone else's: it must never be billed

- **Never commit or paste the key anywhere.** It goes only in `.env` (gitignored). Delete it after the test.
- **Ask the owner to do these in their Google Cloud console before we use it** (we may have no console access):
  1. Routes API, *Quotas & system limits*: **Compute Routes requests per day = 3,000**. This is the hard stop:
     Google refuses any call past it.
  2. Billing, *Budgets & alerts*: a ₹100 budget with email alerts.
  3. Tell us if they already used the Routes API this month (that eats the same free amount).
- **Run with a lower cap for a borrowed key:** add `--monthly-cap 3000` to every Plan A fetch line (worst-case free
  amount is 5,000 a month; 3,000 leaves room for anything the owner uses). On one PC only, on one day.
- First call: always the `--limit 3` smoke test. If anything says billing, quota or price, **stop and ask Farhan**.

### Stopping rule for manual trips

More trips do not lower our error, they make the comparison bigger and more trustworthy. Stop when all of these hold:
- at least **150 trips** done (beats every hand-made rival sample: Aryan Bansal 33, lakshay 30 OD x 4 times);
- two people working in parallel: aim for **400** (beats Promon's 378 pairs);
- the numbers in the scorecard below have settled (they move less than 1 point when 50 more trips are added).

## Step 2. Scorecard: are we rank 1? (`explore/ps1/SCORECARD.md`)

Score our model in **each rival's own units, on our trips**. Rival numbers from their public READMEs (8 Dec,
`explore/rivals/P1_NUMBERS_2026-12-08.md`); check `python explore/rivals/watch.py` for updates first.

| Metric (their units) | Best rival now | Ours now | Rank 1 needs |
|---|---|---|---|
| Door to door % error vs real, and vs Google | Promon 15.4% vs Google 29.3% (378 pairs) | n/a yet | our % error below 15.4%, more pairs |
| Minutes off vs real, ours vs Google | lakshay 4.7 vs 11.8 min (OD); 3.9 vs 7.0 (legs) | 6.8 vs 13.2 min (87 trip-days) | below 4.7 min OD; below 3.9 min legs |
| Ride % error vs Google | SRahul22 6.4% vs Google 16.3% | n/a yet | below 6.4% |
| Within 20% (success rate) | Aryan Bansal 73% of 50k trips (61% vs Google, 33 trips) | n/a yet | above 73% |
| Stop to stop minutes / % | Raftaar 3.0 min / 16.0% (2.7 / 14.4% live) | Dec: 15.3% MAPE; 1.61 min (5-30 stops) | below 2.7 min and 14.4% |
| Ride median % | Promon 9.4% | n/a yet | below 9.4% |

Rules: same trips for us, Google and the timetable; give the trip count and a confidence interval (bootstrap by day)
for each number; never tune on the December 7-9 test days. Where we are not rank 1, write down why (different trip
mix, different metric) and go to Step 3.

## Step 3. Model upgrades (only after Steps 1 and 2)

Every change: behind an env flag (default off), leave-one-week-out validation on October, **kept only if MAPE improves
in every fold**. December 7-9 is scored once at the end. Write experiment output to `explore/`, never `data/model/`.

Pick from "Ways to lower our error" below; the main items:

1. **Promote the kept upgrades** (ROUTE_FACTOR, SLOT30=linear, CALIB_BOARD_HOUR): use SLOT30 inside the planner,
   validate whole rides (`scripts/11_validate_rides.py`, about 21 min, run in background), then flags on by default.
2. **XGBoost residual model (new candidate):** predict the error of our current estimate per stretch from hour,
   weekday, route, stretch length, live speed, stop density, weather. Train on October weeks 1-3, test on the left-out
   week (all 4 folds). Keep only if every fold improves; check the bundle still fits in about 450 MB memory.
3. **U2, recover "not adjacent" runs** (49% of October visit pairs dropped because a stop was missed): split the time
   over the missed stretches, add with lower weight, same validation.
4. **Live features for the demo:** next real bus for "leave now"; "slowdown detected by buses" alerts.
5. Re-run the scorecard after any kept change.

## Ways to lower our error (menu for Step 3, best value first)

Facts to plan around (from `explore/ps1/UPGRADES.md`): day-to-day variation alone gives a **floor of about 14.1%**
on whole rides for any model that only uses history; live data already beats it (14.4% vs 15.9% on clean runs). So
the big remaining gains are **live data** and the **door-to-door parts** (wait, walk, transfer), not more history
tuning. Gains below are guesses until validated. Same rule for all: flag, default off, every fold must improve.

**A. Door to door (this is what Google comparisons score; biggest gap)**

| # | Idea | Helps | Effort |
|---|---|---|---|
| A1 | **Waits:** our waits are about 3 min too optimistic. Use the real waits measured from GPS headways per route x stop x hour (`app/ridecheck.py` `actual_wait`) instead of half the timetable headway; or calibrate the wait by hour | door-to-door min and %, vs Google | 2-3 h |
| A2 | **"Leave now" uses the real approaching bus** from the live feed (where it is, its ETA to the stop) instead of an average wait | door-to-door now, Promon-style "now" | 3 h |
| A3 | **Walking:** road distance instead of straight line (or a 1.3 detour factor), realistic speed (about 4.5 km/h), plus about 1 min to board | door-to-door | 1 h |
| A4 | **Transfers:** real walk between the two stops plus the real wait of the second route; penalise tight transfers | multi-bus trips | 2 h |
| A5 | **Route choice:** when two routes are close, pick the one with the more reliable real record (fewer missed runs), not only the fastest | door-to-door vs real | 2 h |

**B. In-bus time (stop to stop and whole rides)**

| # | Idea | Helps | Effort |
|---|---|---|---|
| B1 | **Promote the kept upgrades** (ROUTE_FACTOR, SLOT30=linear, CALIB_BOARD_HOUR) into the planner. Already proven: 15.63 to 15.3% chains | all ride metrics | 3 h |
| B2 | **Bus ahead:** blend in the travel time of the last 1-2 buses of the same route over the same stretch (strongest short-term signal) | live ride %, Raftaar-style live | 3 h |
| B3 | **Tune the live blend:** weight by how recent and how many live buses; fade to history as the trip goes further ahead | live metrics | 2 h |
| B4 | **Recent data / seasonal drift:** October model, December test. Add or up-weight recent weeks (Nov, 3-6 Dec recordings) for the final model; check on October folds that the method itself does not hurt | December error | 2 h |
| B5 | **Dwell model:** separate dwell per stop x hour (terminals, big interchanges); the >180 s stops make the long right tail | bias, long rides | 3 h |
| B6 | **Sparse stretches (about 10% have no GPS):** borrow speeds from other routes on the same road (road paths from `scripts/17`) before falling back to the route average | sparse-stretch error | 3 h |
| B7 | **Shrinkage:** route x stop x hour cells with few runs pulled toward their parent (route x hour, then hour) by sample size | noisy cells | 2 h |
| B8 | **U2:** recover the 49% "not adjacent" runs (missed stop) as extra training with lower weight | sparse stretches | 3 h |
| B9 | **XGBoost residual model:** predicts our remaining error per stretch (hour, weekday, route, length, live speed, stop density, weather). Do after B1-B3 | everything, if it passes | 4-6 h |

**C. Fair measurement (honest, no model change)**

| # | Idea |
|---|---|
| C1 | Report each metric the way the rival defined it (same unit, same trip length band); % errors are much higher on short trips, so give results by trip length |
| C2 | Use the point estimate that matches the metric and say so: median for minute errors (MAE), our default for MAPE |
| C3 | Exclude hours where the live feed went stale (already done) and state how many |
| C4 | Confidence intervals (bootstrap by day) on every number, so a small lead is not over-claimed |

**Already tried and dropped, do not redo:** bias calibration / winsorising (U1), route-pair ride history (U6, too much
memory), 30-min slots (U4b), weekday x hour factor (U4c), rain factor (U4d), excluding holidays (U4e).

**Suggested order today:** A3, A1, B1 (fast and safe) then A2, B2, B3 (live) then B4, B5 to B9 if time is left.

## Step 4. Docs, slides, release

- `docs/VALIDATION.md` and `docs/TECH_NOTE.md`: add the Google results and the scorecard.
- Slides PDF by **10 Dec 18:00**: headline = the scorecard table (where we are rank 1) plus the Google comparison.
- Finals Q&A notes: problems we hit and how we solved them (`explore/PROBLEMS_SOLVED.md` on Farhan's PC).
- **Do not push to `main`** and do not touch the live demo without Farhan's OK. Work on this branch.

## Time boxes (9 Dec)

| When | What |
|---|---|
| Wake-up to +2 h | Step 1 (manual, or API if the key came) |
| +2 h to +4 h | Step 2 scorecard |
| Then, until about 20:00 | Step 3, one upgrade at a time; stop any that does not pass validation in its first fold |
| 20:00 to 23:59 | Freeze the model, Step 4 docs, final numbers |
