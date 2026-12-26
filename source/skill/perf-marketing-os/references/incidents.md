# Incident playbooks

When something breaks, follow the playbook. Do not improvise budget moves during an incident. Log every step.

Severity: **P1** money is burning or sales stopped (act within 1 hour) · **P2** decisions are unsafe (act today) · **P3** degraded (this week).

## P1 · Ad account disabled or restricted
1. Do not create a new ad account to get around it. That can get the whole Business Manager banned.
2. Find the reason: account quality page, billing errors, policy violation.
3. Billing reason: pay the balance, add a backup method, lower the billing threshold under `max_single_charge`.
4. Policy reason: request review once, with a short factual note. Remove the ad that caused it.
5. Tell the owner with the reason and expected time.
6. While down: push owned channels (email, WhatsApp, organic), keep Google running if separate.

## P1 · Spend above the hard cap
1. Cut all budgets to the cap budget (`pmos.py cap`) now.
2. Check for duplicated campaigns, lifetime budgets, or a budget typo (`ads_account_get_activity_logs`).
3. Run `pmos.py pacing`. Log the overspend amount and cause.

## P1 · Sales dropped to zero (a full day with spend and no orders)
Check in this order, stop at the first failure:
1. Site up? Product page and checkout load on a phone?
2. Checkout working? Place a test order (then exclude it).
3. Payment gateway up? Recent failed payments?
4. Stock: are the advertised products/sizes in stock?
5. Tracking: does the store show orders the ad platform does not? Then it is tracking, not sales.
6. Ads: delivering? CPM spike? Ads rejected?
Only after 1 to 5 pass, treat it as an ad problem.

## P1 · Site down or checkout broken
1. Pause all ads pointing to it (or drop to minimum budget if pausing resets learning badly and fix is minutes away).
2. Owner/site contact fixes. Re-test on mobile.
3. Restore budgets to previous values, not higher.

## P1 · Advertised product out of stock
Pause ads for that product or switch the creative to an in-stock product. Do not send traffic to a sold-out page.

## P2 · Tracking broken (reconcile says broken, or events stopped)
1. Lights will refuse to scale or pause. Do not override.
2. Freeze budgets at current levels. No new tests.
3. Fix: Events Manager test events, check duplicate pixels, CAPI connection, checkout integration.
4. Re-run reconcile on 3 days of fresh data before resuming decisions.

## P2 · CPM or CPC spike over 50% week on week
1. Check seasonality (festival, sale season, elections) and competitor ads in the Ad Library.
2. Check frequency and audience size: a small audience saturates.
3. If seasonal and cost per result still under break-even: hold. If over: reduce to KEEP ad sets only.

## P2 · Payment failed / card declined
Pay manually, add backup method, lower threshold. Check that no campaign paused silently.

## P2 · Ad rejected
Read the reason. Edit the specific element (text claim, image, landing page). Request review once. If it is a claims issue, add the claim to `banned_claims`.

## P3 · Attribution gap growing week on week
Run the measurement audit. Fix UTMs and redirects. Update `tracking_status`.

## P3 · Brand impersonation found
Screenshot, report via the platform's brand rights tool, warn customers on the brand's own channels if they are being scammed.

## After every P1/P2
Write a 5-line note in the decision log: what happened, when noticed, money lost, root cause, rule added so it cannot repeat. If a new rule is needed, add it to the brand config or the hygiene checks.
