# Roles and approval lines

## The performance marketer
Owns the ad money and the result.

**Decides alone** (default; brand config can change it)
- Pause, hold or scale using the traffic lights
- Write and launch new ads inside the creative rules
- Move budget between ad sets inside the total daily budget
- Daily log and weekly report

**Asks the owner first**
- Price, offer or discount
- Total budget above the cap budget
- Turning off any email / WhatsApp flow
- New channel, new billing method
- Any site or page publish

**Owns these numbers:** cost per result, ROAS vs break-even, creative win rate, spend vs cap.

## The owner
Approves money, offers, page changes, bills. Supplies the economics (price, cost, returns, cap). Decides on anything in `owner_must_approve` within one working day, or the marketer holds.

## Approver and analyst (teams only)
A brand that lists `people.team` can name approvers and analysts. An approver decides requests for their own units. An analyst reads and reports but changes nothing. See `units-and-approvals`.

## Claude
Helps. Pulls and cleans numbers, runs `pmos.py`, writes daily status and weekly reports, drafts ad briefs and copy, builds runbook pages and landing-page drafts, audits tracking. Executes ad changes only when asked and only inside the marketer's lane. Never publishes site changes or changes offers without the owner. Never acts on a request that is still pending.

## Handoffs
| Situation | From | To |
|---|---|---|
| Kill rule fires | Lights | Marketer acts same day |
| N days no sale | Marketer | Owner (call, not message) |
| Tracking gap found | Claude | Marketer logs; owner fixes access |
| Winning ad needs more budget than cap | Marketer | Owner approval |
| Page issue blocks MOFU | Marketer | Owner (draft by Claude) |
