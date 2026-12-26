# Evaluating a campaign against past cases

Use this when someone asks "is this result good?" or "why is this not working?". It judges one campaign's results against what happened on other brands. The numbers to compare against are in `reference-values`. The stories behind them are in `case-library`.

The evaluation answers four questions in this order:

1. Can the numbers be trusted?
2. Is there enough data to judge?
3. How does the result compare with similar past campaigns?
4. What is the most likely cause, and what is the next action?

## How this fits with the engine
The engine decides. This file explains and compares.

- Scale, pause, hold and budget steps come from `lights`, `ads` and `change_check`. Never override them with a reference value.
- Break-even comes from `econ`. The reference cases carry no margin, so they cannot give a break-even.
- Tracking status comes from `reconcile`. If it is broken or unknown, the verdict here is "Cannot judge" whatever the platform shows.
- Use this file for what the engine does not do: say how a result compares with other brands, find where the funnel drops, name the likely cause, and judge campaign types the engine does not model (walk-in, event tickets, WhatsApp, seeding).

The cases were run by hand with simpler rules than the engine. Where they differ, the engine's rule applies:

| Rule | In the cases | In the engine |
|---|---|---|
| Too early to judge | Under 3 to 4 days since launch or the last major edit | Last `attribution_lag_days` held back |
| Scale | Above break-even on verified sales, held for a full month | Proven under break-even at `scale_confidence` |
| After an edit | Freeze edits for 3 to 4 days | No second change within 72 hours |
| Budget step | 20% at most | 20% at most |

## Rules for using the reference cases
- The cases come from a small number of brands. They are reference points, not industry benchmarks. Say so when the closest case is a weak match.
- Every reference value is marked Observed or Planned. Observed is a real result. Planned is a target written into a plan. Weigh observed above planned.
- When no similar case exists, say that no reference exists. Do not invent a benchmark.
- Judge a campaign against its own objective. A reach campaign is not judged on sales.
- Refer to reference brands by category only.

## Procedure
1. **Classify.** Identify the campaign type and objective. The types are store walk-in, lead form, WhatsApp message, e-commerce sales, event ticket sales, awareness or video, and influencer or page seeding.
2. **Trust check.** Compare platform conversions with a second source: the order sheet, CRM or ticket report. If they disagree, use the second source and mark tracking as suspect. Stop judging sales on platform numbers.
3. **Maturity check.** Under 3 to 4 days since launch or since the last major edit is too early. Under about 50 optimisation events a week means learning is limited. In both cases judge only upper-funnel metrics.
4. **Edit history check.** Look for budget changes above 20%, creatives switched on and off, and campaigns paused and relaunched. If present, treat unstable results as an editing problem before blaming creative or audience.
5. **Compare.** Find the closest case by campaign type, ticket size, geography and daily budget. Compare the key metric for that type.
6. **Locate the drop.** Walk the funnel: impression, click, landing page view, product view, add to cart, checkout, purchase. Name the single biggest drop against the reference.
7. **Economics check.** For sales, compare cost per real order with average order value and margin. Use `econ` for break-even. If margin is unknown, say break-even cannot be worked out. Treat 1.0x ROAS only as the floor below which ad spend is more than revenue.
8. **Conclude.** Give one verdict, one likely cause, one or two next actions, and a list of missing data.

## Inputs
Ask for a missing input once, then proceed and name the gap in the answer.

| Input | Why it is needed | If it is missing |
|---|---|---|
| Campaign type and objective | Picks the yardstick | Ask before evaluating |
| Launch date, days live, date of last major edit | Maturity check | Treat as too early if under 4 days |
| Spend, impressions, reach, frequency, CPM | Delivery and fatigue | Cannot judge delivery |
| Link clicks, CTR, landing page views | Traffic quality | Cannot separate ad problems from page problems |
| View content, add to cart, checkout, purchase, purchase value | Locates the funnel drop | Judge on spend and clicks only |
| Second source of sales or leads: order sheet, CRM, ticket report | Trust check | Mark every sales figure as unverified |
| Average order value and gross margin | Economics check | No break-even. Say so |
| Lead outcomes: contacted, qualified, converted | Lead quality | Judge on cost per lead only, and say that is incomplete |
| Geography, radius and audience size | Reading frequency | Assume a small radius tires fast |
| Activity log or edit history | Finds learning resets | Ask whether budgets or ads changed in the period |
| Ad-level export, not account totals | Per-ad advice | Give account-level findings only |

## Verdict scale
| Verdict | When to use it | Usual next action |
|---|---|---|
| Cannot judge: tracking suspect | Platform and second source disagree, or the funnel looks impossible | Fix tracking. Evaluate on the second source |
| Too early | Under 3 to 4 days live, or just edited | Wait. Do not edit |
| Learning limited | Too few optimisation events a week | Combine ad sets, or optimise for an earlier funnel event |
| Losing: traffic problem | Low CTR, or few clicks reach the landing page | Change creative or audience |
| Losing: funnel problem | Healthy CTR and landing page views, weak add to cart or purchase | Fix the product page, offer or checkout |
| Losing: economics | Funnel is healthy but cost per order is above order value | Raise order value before spending more |
| Holding | Near break-even and stable | Keep the structure. Rotate creative from data |
| Working: scale | Above break-even on verified sales, held for a full month | Raise budget in 20% steps, through `change_check` |

On the last row: in the sneaker case, 22 good days were treated as promising, not proven.

## Yardsticks by campaign type
Each campaign type has its own measure of success. Using the wrong one is the most common evaluation error.

| Campaign type | Judge it on | Do not judge it on | Data needed from outside the platform | Closest cases |
|---|---|---|---|---|
| Store walk-in | Reach inside the radius, frequency near the cap, cost per 1,000 people reached, profile visits | Sales or ROAS. The platform cannot see footfall | The store's own walk-in count, or answers to "how did you hear about us" | Sweets chain, car detailing studio |
| Lead form | Cost per qualified lead, contact rate, lead to sale | Raw cost per lead alone | Lead outcomes from the sales team | University, coaching academy |
| WhatsApp message | Cost per chat, share of chats that answer the qualifiers, share tagged Hot, bookings | Chat count alone | Leads tagged Hot, Warm or Cold | School summer programme |
| E-commerce sales | ROAS on verified orders against break-even, cost per order against order value, add-to-cart rate, landing page views per click | Platform ROAS without an order check. Cost per click | Order sheet and margin | Sneaker brand, soap brand, lifestyle brand |
| Event tickets | Tickets sold in the ticket report against spend, cost per ticket against ticket price, days left | Cost per purchase in the first 2 to 3 days | Ticket sales report from the ticketing page owner | Concert in two cities |
| Awareness or video | Reach, frequency, CPM, completed views | Sales | None. A recall survey if one exists | Rice brand plan, home decor plan. Both planned only |
| Influencer or page seeding | Posts delivered against posts planned, proof per post, views, spread of posting times | Sales, unless a code or tracked link was used | Screenshot or link per post | Film first look, song launches, TV show campaign |

For walk-in, awareness and seeding work the cases hold setups and plans but no outcome numbers. The evaluation can check whether the campaign was built and delivered correctly. It cannot say whether it paid back.

## Diagnostic rules
Each rule maps a signal in the data to a likely cause, a check and an action. The last column names the case it came from.

| Signal | Likely cause | Check | Action | Seen on |
|---|---|---|---|---|
| Platform purchases far from real orders, in either direction | Pixel misfiring, duplicate or missing events | Compare day by day with the order sheet. Open Events Manager | Evaluate on the order sheet. Fix events before judging ads | Soap brand |
| Many landing page views, almost no purchases, tiny website audiences | Pixel not recording | Size of website visitor and add-to-cart audiences. A test purchase | Fix tracking before spending more | Sneaker brand |
| Cost per click falls and landing page views per click fall too | Broad audience with unrelated interests | Landing page views divided by link clicks. The interest list | Tighten the audience. Judge on cost per landing page view | Soap brand |
| Healthy CTR, weak add to cart | Product page: delivery time, missing reviews, price | Add-to-cart rate against the 7 to 9% peer figure | Fix the page before changing creative | Sneaker and soap brands |
| Healthy add to cart, weak purchase | Checkout or payment step losing people | Checkout to purchase rate. Payment to purchase against 75% | Fix the checkout path. Check events fire on every path | Soap brand |
| Cost per order above order value | Order value too small for paid traffic | Average order value and margin | Raise order value before scaling | Soap brand |
| Results swing after many edits | Learning restarted | Activity log for budget jumps above 20%, toggled creatives, relaunches | Freeze edits for 3 to 4 days. Move budget in 20% steps | Soap brand |
| ROAS drops fast in a stable campaign | One or two hero ads fading | Ad-level results for the last 3 to 7 days | Pause the faded ads. Add new ones picked from data | Sneaker brand |
| Retargeting spends with no purchases | Audience too large or loosely defined. Two retargeting campaigns competing | Audience definition and overlap | Narrow the audience. Remove the duplicate | Marketplace account |
| Catalogue campaign spends with no purchases | Feed or audience problem | Catalogue feed status and matched products | Pause until the feed is fixed | Sneaker brand |
| Frequency above 3.5 in a small radius with rising cost | Creative fatigue | Frequency and reach over 7 days | Refresh creative | School campaigns |
| Many chats, few bookings | Low-intent messages | Read 3 conversations. Share that answers the qualifier questions | Pre-qualify in the copy. Add qualifier questions | School campaign |
| Many leads, poor contact rate | Stale prefilled phone numbers. Low-friction form | Connect rate on calls | Typed phone field. Higher Intent form | Coaching academy |
| Zero spend or zero delivery | Wrong date range, ads left in draft, ads in review, unpaid balance, Instagram not linked | Ad-level status and the report dates | Fix the status. Then re-pull | Several accounts |
| Sales campaign with very few purchases near a deadline | Not enough purchase data to learn | Purchase events per week | Optimise for checkouts started | Concert |
| Cheapest result in the account is a followers campaign | Different objective | Campaign objective | Leave it out of the sales evaluation | Sneaker brand |
| Image text cut off or hidden | Wrong aspect ratio for the placement. Text outside safe zones | Preview each placement | Assign media per placement before publishing | Sneaker brand |
| Ad at risk of rejection | Copy states a personal attribute, or urgency has no proof | Read the copy against both rules | Rewrite | Coaching academy, concert |

## False readings
These are results that misled at first glance on real accounts. Check for each before giving a verdict.

**Looks good, is not**
- Very cheap clicks. Cold clicks at ₹0.44 came with almost no purchases.
- High ROAS on platform numbers while the pixel overcounts. One account overcounted by about 2x for a month.
- A followers campaign listed as the top performer in a sales account.
- A one-day jump in add to cart with no change in spend. It was a duplicate event.
- Three good weeks. 22 days at 1.48x was not treated as proof.
- A large projected reach in a seeding plan. Projection is not delivery.

**Looks bad, is not**
- Zero or one purchase on the platform on a day with real orders. One account showed 1 against 17.
- Zero spend across every campaign. It was a report pulled for the wrong year.
- Cost per result swinging in the first 2 to 3 days after launch.
- New ads not delivering. Review takes from 15 minutes to a few hours.
- Spend above the daily budget on a single day.
- A small gap between live data and an exported report. One gap was about ₹11 in total.
- A higher cost per click on retargeting than on cold traffic. Retargeting still returned more.

## Output format
Every evaluation returns these seven fields, in this order. A daily check fits in five or six lines.

1. **Verdict.** One value from the verdict scale.
2. **Data trust.** Verified against a second source, unverified, or suspect.
3. **Key numbers.** The campaign's figures beside the closest case, with the case's category and whether its value is observed or planned.
4. **Likely cause.** One cause. A second only if the data cannot separate them.
5. **Next action.** One or two actions with numbers, such as a budget step or a named ad to pause.
6. **Missing data.** What would change the verdict if supplied.
7. **Confidence.** High, medium or low, with the reason in a few words.

## Guardrails
- The evaluation reports. It does not change an ad account unless asked to in that request.
- It does not suggest again what was already decided for a non-performance reason. A creator video paused for lack of permission stays off.
- It does not credit ads for sales it cannot trace, and it does not blame ads for a product page or checkout problem.
- It flags copy that states a personal attribute of the reader, and urgency claims with no sales data behind them.
- It flags paid page and influencer posts that carry no disclosure.
- Political advertising is outside its scope. In India those ads need Meta's own authorisation first.
- It describes reference brands by category and never outputs names, handles, IDs or contact details.
