# Guided onboarding

Works for a solo founder walking it alone and for an agency taking on a client. The output is always the same: a config that passes Gate 0, a stage on the growth ladder with its unmet criteria, a budget plan, and a 14-day plan with owners.

## Step 0: setup
Run `setup_status` first and follow `setup.md`. Required before any scale, pause or budget call: the brand file passing Gate 0, one ad platform, and the store or CRM that counts sales. Steps 1 and 2 below fill the brand file. The connections can be made alongside.

## Step 1: who is running this
Ask with AskUserQuestion:
- Operating mode: solo founder or agency/team for a client → `growth.operating_mode`
- Capital tier: lean (AI-first, barter, under ~1 lakh a month), growth, or funded (produced content) → `growth.capital_tier`
- Business model: online store, leads, app, local service, subscription → `business_model`

## Step 2: the numbers (no estimates; unknown = null)
Run `missing_inputs`. It lists what is still empty, required first. Numbers marked from the store (discount, returns, COD share, internal orders) are worked out from the connected store and shown for a yes or a correction. Only the rest is asked, with the client's question widget where there is one, a few at a time. Never send the list below as a block of text; it is here as a reference.

- Prices and share of sales; tax inside price or not; unit cost all-in
- Discount, returns, gateway fee, COD share, RTO rate and cost
- Lead-gen: value per customer, close rate, qualified rate, days to close
- Monthly marketing budget (everything), hard daily ad cap, card per-charge limit
- Test/internal orders to exclude; claims, assets and offers that are off limits

## Step 3: where the brand stands (stage facts)
Ask for whatever is known; unknown stays null and shows as "measure":
- Is the site mobile-tested? Any CRO audit done?
- Number of reviews on site
- Creator posts so far; how many have ad rights in writing
- Content assets ready to run as ads
- Warm pool size (video viewers, engagers, visitors) if ads have run
- Orders last 30 days; MER on retargeting and prospecting if known
- 3 single-line reasons to buy, each with proof → `creative.angles`

## Step 4: run the engine
```
pmos.py validate  brands/<b>.yaml         # until 0 errors; read every warning to the owner
pmos.py econ      brands/<b>.yaml         # show the money split and every assumption
pmos.py audit-template brands/<b>.yaml audit.csv
  → verify each check with live connectors, mark pass/fail/na with evidence
pmos.py audit     brands/<b>.yaml audit.csv --md
pmos.py reconcile brands/<b>.yaml orders.csv --platform-purchases N --spend X --md   # if ads have run
pmos.py creators  brands/<b>.yaml creators.csv --md                                 # if creators have posted
pmos.py stage     brands/<b>.yaml --audit audit.csv --creators creators.csv --md
```
`stage` returns the stage, the unmet exit criteria, the next actions and the budget split.

## Step 5: the plan
Write the 14-day plan from the stage's next actions plus open blockers. Every line has an owner and the number it should move. Then offer:
- the runbook page for the marketer (visual)
- scheduled runs: daily (lights, pacing, daily checks) and weekly (reconcile, creators, facts, stage, report)

## 14-day plan template
**Days 1 to 3: see clearly**
- [ ] Config passes Gate 0 (Claude + Owner)
- [ ] Hygiene audit answered with evidence; blockers assigned (Claude + Marketer)
- [ ] Budgets at or under the cap budget (Marketer)
- [ ] Billing threshold under card limit, backup method (Owner)
- [ ] Reconcile run if ads are live (Claude)

**Days 4 to 7: fix the first unmet stage criterion**
- [ ] The top next action for the stage (owner per action)
- [ ] Every CRO blocker fixed as a draft and approved (Owner, draft by Claude)
- [ ] Expired offers and no-rights assets out of ads and site (Marketer)

**Days 8 to 14: start the loop**
- [ ] First weekly review (MER, stage, hygiene grade) (Marketer)
- [ ] 2 new single-angle creatives (Marketer)
- [ ] Creator seeding batch with written rights (Marketer)
- [ ] growth.facts refreshed; `stage` re-run (Claude)
