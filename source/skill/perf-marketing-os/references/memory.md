# Memory: any connector in, lessons out

The engine does not care where a number comes from. It takes rows. Any connector that can supply the rows for a role can fill that role. And every decision is written down, checked later against what happened, and turned into a lesson.

## Roles, not products

Setup records which connector fills each role (`setup.md`). Use whatever the user has connected. Never tell a user to switch tools to fit this system.

| Role | What the connector must give | Examples |
|---|---|---|
| `ads` | Daily rows per ad set or campaign: `name, date, spend, results, revenue, impressions, clicks, frequency` | Meta, Google, TikTok, an export |
| `sales` | Orders: `order_id, created_at, total, status, tags, customer, email` | Shopify, WooCommerce, a CRM, a sheet |
| `memory` | A place to append rows and read them back | Google Sheets, Notion, Airtable, a doc in Drive |
| the optional roles | See `setup.md` | checkout, email, analytics, reviews, social, creative |

For a connector with no recipe in `connectors.md`:

1. List its tools. Find the one that reads the account or the table.
2. Read a small sample, read only.
3. Map its fields to the row shape above. Say which field became which column. A column the source does not have stays empty: never fill it with a guess.
4. Show the user the first rows and ask if they look right.
5. Record the connection with what was read as evidence.

## The memory store

One per brand. Record it in setup as the `memory` step, with its id or link as the account. Create it at setup if the user agrees. Four tables (tabs in a sheet, databases in Notion, sections in a doc):

| Table | Columns | Written when |
|---|---|---|
| `decisions` | `date, who, item, action, number_behind_it, gate_status, check_on, outcome, outcome_on` | Every change, and when `learn` returns an outcome |
| `runs` | `date, task, unit, note` where task is lights, reconcile, audit or learn | After each of those runs |
| `tracking` | `date, status, platform_results, store_results, note` | After each reconcile |
| `lessons` | `date, kind, lesson, suggest, owner_answer` | When `learn` returns a lesson that is new |

`item` is the exact ad set or campaign name from the ad rows. `learn` matches on it.

With a backend, the decision log and the run dates are kept for you and the `memory` step is optional. With no backend, the memory store is the only thing that carries from one chat to the next.

## Every chat, with a memory store

1. **Read first.** The last 30 rows of `decisions`, the last row per task in `runs`, the last row of `tracking`, and all of `lessons`.
2. **Know what is due.** Run `due` with the last run dates: the tool, or `due brands/<slug>.yaml --last lights=<date>,reconcile=<date>,audit=<date> --md`. Do what is due.
3. **Use the last tracking status** if it is under 7 days old. Otherwise reconcile again.
4. **Use the last budget change** in `decisions` for the wait rule in `change_check`.
5. **Write last.** Append the decisions made, one `runs` row per task run, and the tracking status if it was checked. Tell the user what was written.

If the write fails, say so and give the rows to the user as text. Never say a row was saved when it was not.

## Learning from past decisions

Once a week, after the weekly review:

1. Read `decisions`.
2. Pull daily ad rows that cover every item with a check date reached, from a week before its decision date to today.
3. Run `learn` (the tool, or `learn brands/<slug>.yaml rows.csv --decisions decisions.csv --md`).
4. Write each returned outcome into its `decisions` row (`outcome`, `outcome_on`). A row with an outcome is never judged again.
5. Append any new lesson to `lessons`. Show the lessons to the owner.

What the verdicts mean:

| Call | Good outcome | Bad outcome |
|---|---|---|
| scale | `held`: still at or under break-even after the raise | `did not hold`: clearly above break-even |
| pause | `followed`: spend stopped | `not followed`: still spending |
| hold | `recovered`: back at or under break-even | `still losing`: clearly above break-even |

`unclear` means too little data to say. It counts for neither side.

## What a lesson may and may not do

- A lesson needs at least 5 judged calls of one kind. Fewer teach nothing, and the tool says so.
- A lesson suggests a change and names the setting. The owner decides. Record the answer in `owner_answer`.
- If the owner agrees, change the brand file like any other change, with approval where the brand file asks for it, and log it.
- Never change a threshold, skip a gate or soften a call because of a lesson alone.
- At the start of a chat, read the lessons and say the ones that bear on today's calls. Example: "Scale calls on this brand held 2 times out of 6. Today's SCALE on Prospecting is a recommendation to raise by a smaller step."
- A lesson belongs to one brand. Never carry it to another brand.
