# Rhythm: daily, weekly, monthly

Each step names the command that does it. If a command refuses (a gate fails), fixing that gate is the day's first task.

## Daily (15 minutes, same time, brand timezone)
1. **Incidents first.** Account active, billing fine, site and checkout load on a phone, advertised stock in. (Hygiene checks marked `daily`.) Anything wrong → `incidents.md`.
2. **Cap.** `pmos.py pacing` on the last 7 days of spend. Any breach → P1.
3. **Lights.** Export daily ad-set rows (name, date, spend, results, revenue, impressions, clicks, frequency). Run `pmos.py lights ... --md`. Act only on PAUSE and SCALE (and CONFIRM ones after checking store orders).
4. **Change control.** Every budget edit through `pmos.py change` first. Paste its log lines.

**Daily status (5 lines max):**
```
<Date> · Spend <x> of cap <y> · <n> results (store) · cost/result <z> vs target <t> · tracking <status>
Lights: <ad set> SCALE, <ad set> PAUSE (one-line why)
Incidents: <none / what>
Done: <changes made, each passed change control>
Needs owner: <item + number behind it / none>
```

## Weekly (60 minutes, fixed day)
1. `pmos.py reconcile` on last 7 days of orders. Update tracking status in config.
2. MER and new-customer MER vs break-even. This is the score.
3. Which stage broke first? TOFU, MOFU, BOFU vs last week.
4. Creative: retire the bottom 2, launch 2 new (claims, rights, accuracy checks done).
5. Hygiene: answer all `weekly` checks; run `pmos.py audit`.
6. Creators: update creators.csv; run `pmos.py creators`. Any rights blocker = pause today.
7. Refresh `growth.facts` (reviews, posts, warm pool, orders, MER); run `pmos.py stage`.
8. Report to owner.

**Weekly report template:**
```
## Week of <date> · <brand>
Score: MER <x> vs break-even <y> → profit after ads <z>   ·   New-customer MER <n>
Sales (store, clean): <n> · Platform says: <n> · Tracking: <status> (<reason>)
Hygiene: <score>% grade <A/B/C/BLOCKED>, open blockers: <ids or none> · Site ready: <yes/no>
Stage: <G1-G5> (facts prove <Gx>) · first unmet criterion: <criterion, value vs need>
Creators: <n> posts, <n> assets with live rights, cost per 75% viewer <x>, rights blockers <n>

| Stage | Metric | This week | Last week | Status |
| TOFU | cost per visit / CTR | | | |
| MOFU | add-to-cart / form-start | | | |
| BOFU | cost per result | | | |

Stage that broke first: <stage> → one fix this week: <action>
Ads out: <2> · Ads in: <2, angle each>
Needs owner: <list, each with the number behind it>
```

## Monthly (first working day)
1. True profit after fixed costs.
2. Refresh economics in config from last month's actuals (fees, returns, RTO, discount). Re-run `econ`.
3. Full hygiene audit (all frequencies). Grade goes in the report.
4. Reset budgets vs monthly budget and cash. Pick 3 tests (one per stage).
5. Update the runbook page.

## Decision log
```
date | who | ad set / asset | action | number behind it | gate status | check on (date)
```
Every Monday, close the "check on" items: did the change do what it was expected to?
