# Decision rules (v2)

`pmos.py lights` implements all of this. Use the script. This file explains why, so you can defend a decision to an owner.

## Why not fixed thresholds
Ad results are small counts. One sale at ₹1,500 does not prove an ad set costs ₹1,500 per sale; the next five could cost ₹4,000 each. Zero sales after ₹2,000 does not prove an ad set is dead. v2 treats results as a Poisson count and asks two questions:

- **Is it proven profitable?** Scale only when we are `scale_confidence` (default 70%) sure the true cost per result is under break-even, and the point estimate is under target, and there are at least `min_results_to_scale` results.
- **Is it proven unprofitable?** Pause only when we are `pause_confidence` (default 85%) sure the true cost per result is above break-even.

Scaling is cheap to undo (20% step). Pausing a real winner is expensive. So pausing needs more certainty than scaling.

With zero results, this gives a clean kill line: pause when spend ≥ break-even × −ln(1 − pause_confidence). At 85% that is about 1.9× break-even (a ₹2,000 break-even gives a ₹3,794 kill line).

## Order of evaluation
1. **Bad data** (negative values, clicks above impressions) → BAD DATA. Fix the export.
2. **Proven loser** → PAUSE.
3. **Zero results, not yet proven** → WAIT, with the spend at which it will be paused.
4. **Proven winner** → SCALE (+20% max).
5. **Under break-even, not proven** → KEEP.
6. **Far above break-even** (over `hold_multiple`, default 1.5×) after spend past the zero-result kill line → PAUSE. Not yet statistically proven, but too far off to keep paying for.
7. **Above break-even, past the test limit** (`max_test_spend_multiple`, default 3× break-even) → PAUSE. Stops slow bleeders that never become statistically clear.
8. **Above break-even, not proven, under the limit** → HOLD. No budget increase; fix creative or page.

## Gates that override the light
| Gate | Condition | Effect |
|---|---|---|
| Gate 0 config | `validate` has errors | Nothing runs |
| Gate 1 hygiene | any blocker failing or unanswered | No scaling, no new tests; fix blockers first |
| Gate 2 tracking | `broken` or `unknown` (or reconcile older than 7 days) | SCALE and PAUSE become VERIFY TRACKING |
| Gate 2 tracking | `degraded` | SCALE/PAUSE become CONFIRM SCALE / CONFIRM PAUSE, unless store orders are sent with the call (see the store check) |
| Gate 3 maturity | last `attribution_lag_days` | Not judged; shown separately |

## The store check (tracking degraded)
Send store orders for the same days with `lights` or `ads` (`store_orders`, or `--store-orders orders.csv`). The engine cleans them with the brand's exclusions, counts what the store really sold, and compares it with ad spend over the same days.

| Store says | Platform call | Result |
|---|---|---|
| Losing: even if every store sale came from ads, cost is above break-even | PAUSE | PAUSE, confirmed by the store |
| Earning: the store counted more sales than the platform, and spend per store sale is under break-even | PAUSE | HOLD. The platform is missing sales. Fix tracking first |
| Losing or unclear | SCALE | HOLD |
| Anything else | SCALE or PAUSE | CONFIRM SCALE / CONFIRM PAUSE, a person checks |

The store cannot say which ad made a sale, so it never proves a SCALE by itself. With tracking `ok` the check is shown and changes nothing. With tracking `broken` or `unknown` it changes nothing: reconcile first.

## The judging window
An ad set is judged on `judge_window_days` (7). One that makes fewer than `low_volume_results_per_week` (10) results in that window is judged on `low_volume_window_days` (14) instead. At low volume a 7-day window changes its mind with where two or three sales happen to fall. Set `measurement.low_volume_results_per_week: 0` to switch this off.

Money protection still wins over measurement: the hard daily cap and incident playbooks apply even when tracking is broken.

## Flags (shown alongside the light)
- **RETIRE AD**: CTR under floor after enough impressions. Creative problem.
- **NEW CREATIVE**: frequency over cap. Audience has seen it too often. The cap is 3 for a cold audience. A row with an `audience` column that says warm or retargeting gets 6, and one that says small or list gets 8 (`guardrails.kill_rules.max_frequency_warm`, `max_frequency_small`). With no column the row is treated as cold.
- **TREND**: this window's cost is 30% or more away from the same item's usual cost over the 4 to 8 windows before. One window against one window is not a trend. Send 5 to 9 weeks of daily rows to get it. Note only.
- **TOO MANY FOR THE BUDGET** (a note on the account): more items are spending than the budget can feed. Ceiling = daily spend x 14 / (2 x target cost). Each item needs about twice the target cost in 14 days to be judged. Note only.
- **STARVED**: under 5% of spend. Merge or fund properly.
- **LEARNING LIMITED**: under ~50 results a week on Meta, ~7 on Google. Consolidate or optimise one step higher in the funnel.
- **SMALL PURCHASES**: revenue per result is under `exclusions.min_order_value`. The platform is counting add-on orders as results.
- **BUDGET LIMITED** (Google): under break-even and losing 20% or more of impressions to budget. The first place to add budget.
- **only N days**: fewer than 3 days of data.
- **judged as <product>**: the row has a `product` column that matches a product in the brand file, so it is judged on that product's own break-even. A pack can afford more per order than a single item. With no column the row uses the blended break-even.
- **EARLY STOP**: counting the held-back days too, the item has spent past the no-result line with no result. No call is changed. The owner may stop it now.
- **NO CART ADDS** and **TOO FEW VISITS**: for an item with no result yet, when the rows carry `add_to_cart` and `landing_page_views`. Zero carts from about 38 visits or more is a real signal at a usual 5% rate (`decision.expected_add_to_cart_rate`). Fewer visits prove nothing.

An item that only has held-back days is shown as **TOO NEW**. It gets no call, only its early flags.

## Budget changes
Every proposed budget edit goes through `pmos.py change`:
- Raise above 20% in one step → BLOCK.
- A raise within 72 hours of the last change (168 on Google) → BLOCK.
- A cut always passes the wait. A cut protects money, so it is never held back.
- Account total above cap budget → NEEDS_OWNER (or BLOCK if far over).
- Change type matching `approvals.owner_must_approve` → NEEDS_OWNER.
The command prints decision-log lines; paste them into the log.

## Rule sets by ad platform
The math is the same on every platform: cost per result against break-even, with confidence. What differs is listed here. Pass `platform`, or a `platform` column in the rows, or set the unit's `channel`.

| Rule | Meta | Google |
|---|---|---|
| Days held back as immature | 2 | 3 |
| Wait between budget raises | 72 hours | 168 hours |
| Learning limited under | 50 results a week | 7 a week (about 30 in 30 days) |
| Worst-day overspend used for the cap | 75% | 100% |
| Rows are | ad sets | campaigns |
| Extra flag | frequency | budget limited (`lost_impression_share_budget` column, 0 to 1) |

Override any of these per brand under `decision.platforms.google` or `measurement.platforms.google`. These are starting values from the platforms' own guidance, not from a backtest: the Meta set has been replayed against one brand's history, the Google set has not.

## Scaling
- Scale the winning ad set's budget; do not clone it into many ad sets.
- Stop scaling when the cost per result crosses target for 3 straight days.

## Optimisation event
Optimise for the final event only when it gets roughly 50 a week. Otherwise optimise one step higher and judge on the final event.

## Changing the defaults
Change `decision:` values in the brand config only with a written reason in `notes`. Lower confidence = faster but more wrong calls.

## Creatives inside an ad set (`ads`)
An ad set holds many creatives. Meta already pushes budget toward the ones it likes, so judge each creative on its own spend and results, then decide:

| Label | Rule | Do |
|---|---|---|
| GRADUATE | Proven under break-even (same confidence as SCALE), at least 5 results, and at least min(25%, 2 ÷ number of ads) of the ad set's results | Give the winner its own ad set with 5 to 9 iterations (plan below) |
| KEEP | Under break-even, not proven yet, or proven but below the graduation bar | Leave it running |
| HOLD | Above break-even, not proven bad | Leave it; no new money on it |
| UNDERTESTED | Under 0.5× break-even spent | Not a loser: Meta never tested it. Leave it, or retest in a fresh ad set if the angle matters |
| RETIRE AD | CTR under the floor after enough impressions | Turn off; the hook does not stop the scroll |
| KILL AD | Proven above break-even, or zero results after the zero-result kill line | Turn off |

**Graduation plan**
1. Keep the winner running in its original ad set. Do not pause it there.
2. New ad set: the winner using its existing post ID (keeps likes and comments) plus 5 to 9 iterations of the same concept: new 3-second hooks, other creators saying the same script, a static version, a new opening angle, new thumbnail and text, a short cut and a long cut.
3. Audience: if the ad set targets a pool under 50,000 people, do not split it. Add the iterations inside the same ad set, and graduate the winner into a new, larger audience (broad prospecting). Above 50,000, a new ad set on the same audience is fine.
4. Budget through `change_check` so the account stays under the cap.
5. Judge iterations after 7 days with the same rules. Graduate again from inside the new ad set.

Store check: name ads so `utm_content` carries the ad name, then reconcile can confirm which creatives the store says sold.

## Notes that never change a call

Five checks sit beside the calls. They tell the reader something. None of them moves a SCALE, KEEP, HOLD, PAUSE or WAIT.
They stay notes until we have tested them on real history.

| Note | Where | What it says |
|---|---|---|
| TREND | `lights`, per row | Cost is far from the item's own usual cost |
| TOO MANY FOR THE BUDGET | `lights`, account | More items are spending than the budget can feed |
| Frequency by audience | `lights`, per row | Warm and small audiences get a higher frequency cap than cold |
| ROLL BACK | `learn` | A raise that now costs over 1.5 times the target: cut 20 to 30 percent now, do not wait for the check date |
| Coverage and health | `audit` | How much was checked, and how much of the checked part passed. Under 60% checked there is no health number |

The audit score and Gate 1 are unchanged: an unanswered check still counts as a fail there.

These five are adapted from Marketing Skills by Corey Haines (MIT licence).

## Split tests (`test_check`)

Before a test of two cities, audiences or offers, check it can give an answer. Results are counts, and small counts move by luck.
The tool gives the smallest difference the test can see, and the days a real answer needs. A test called "too small" may
still run, but nobody picks a winner from it.
