# Scheduled runs

A scheduled run is the daily check without a person asking for it. This server cannot read an ad account or a store by itself: it holds no logins. The assistant reads each source through its own connector and passes the rows in. So the schedule lives in the client, and the server says what is due.

## What the server does
- `due` lists what is due today, for one brand or for every brand in the workspace.
- It reads the dates from the brand file and the event log. Nothing is due twice in a day.
- Setup comes first. A brand with required setup steps open shows only that.

| Task | How often | Tool | Counts as done when |
|---|---|---|---|
| Daily decisions | every day | `lights`, with `pacing` | `lights` ran today |
| Reconcile | every 7 days | `reconcile` | `measurement.last_reconciled` is under 7 days old |
| Hygiene audit | every 7 days | `audit` | `audit` ran in the last 7 days |
| Read connections again | every 30 days | `setup_status` | every connected source was read back |
| Approvals | when any wait | `list_requests` | no request is pending |

## The prompt to schedule
Use the `scheduled_check` prompt, or paste this:

> Scheduled run for Performance Marketing OS. Call due. For each brand with something due, read the ad account and the store through their connectors, read only, then run the due tools. Send store orders with lights whenever tracking is degraded. Do not change any ad, budget or store setting. Finish with one short status per brand.

## Where to schedule it
- **A client with scheduled tasks.** Create one task that runs the prompt every morning, in a session that has the ads and store connectors switched on.
- **A client without them.** Open a chat each morning and run the `scheduled_check` prompt. `due` keeps it short: it skips what already ran.
- **Your own app.** Call `due` with `format: "json"` on a timer, pull the rows with your own integrations, then call the due tools.

## Rules for an unattended run
- Read only on every source. A scheduled run never changes an ad, a budget or a store setting.
- A PAUSE or SCALE call is a recommendation until a person acts on it. Log it with `log_decision` when they do.
- When a source cannot be read, say so in the status and stop that brand. Do not decide on old rows.
- With tracking degraded, always send store orders to `lights`. The store then confirms or overrules the call.
