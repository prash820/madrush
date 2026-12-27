# MadRush — Product and Engineering Spec

**Version:** 1.2 · **Date:** 28 December 2026 · **Status:** Builder-ready draft for review
**Change in 1.2:** Kept v1.1's structure and merged three fixes from review. Added **A0**, an evidence gate: validate the engine's verdicts on real accounts before polishing the shell. Added a **Week-1 checkpoint**: put the product in front of 1-2 real agencies and have one run a real client before building the week-2 sellability work. Reframed **Product B as a demand-gated option, not an inevitable destination.** Why: v1.1 was a complete plan ahead of evidence; these force engine-correctness proof and real-agency contact before any scale work.
**Change in 1.1:** Sequencing corrected after review — **Product A (MCP-native operator) ships first; Product B (standalone SaaS) is the expansion funded by A's revenue.** Added the A-vs-B decision (Section 1A), a ticket-ready P0-A two-week build list (Section 6), inference-cost economics, skills/IP boundary, and licensing stance; reframed gap G1; fixed the value metric. B's requirements are kept in full as the destination, resequenced — not cut.
**One line:** MadRush is the performance-marketing decision engine that tells any founder or marketer exactly what to do next with their ad money — and, once approved, does it and proves it was done.

---

## 1. Vision and positioning

Most marketing tools show data. MadRush makes decisions. A user connects their ad and store accounts once; every day MadRush answers four questions in plain language:

1. What is working, what is wasting money, and what changed?
2. What is the single most valuable action to take now?
3. What will it cost or save, and what is the risk?
4. Did yesterday's approved action actually happen, and did it work?

**Positioning:** "The marketing operator in your pocket." Not another dashboard, not an autonomous black box that spends money unsupervised, and not an agency replacement for brand strategy. MadRush is the operating layer between raw ad platforms and human judgment: it ingests, diagnoses, recommends, asks for approval on money moves, executes, verifies, and remembers.

**Why now:** The decision logic already exists as a Claude connector (33 tools). What blocks everyone else from using it is everything around the logic — onboarding, safe execution, verification, auth, and plain-language UX. This spec builds that shell without diluting the engine — in the order Section 1A sets: sell the thin product that mostly exists, then fund the thick one.

## 1A. Product A vs B — the decision that sets everything else

There are two different MadRush products in this spec. Version 1.0 quietly assumed the bigger one. This section makes the fork explicit, because it decides what P0 is.

| | **A. MCP-native operator (thin) — ship first** | **B. Standalone SaaS (thick) — expansion** |
|---|---|---|
| Where it lives | Inside Claude or any MCP host | Own web app, own surfaces |
| Data | Orchestrates connectors the user already has (Meta Ads, Shopify, Google Ads) to fetch rows | Own OAuth ingestion for Meta/Google/Shopify |
| What MadRush owns | The engine, economic gates, memory, approvals, decision log — the actual moat | All of A, plus pipes, execution, billing, inference |
| Who writes verdicts | The host model, in plain language, at no inference cost to MadRush | MadRush's own inference, paid per active user |
| Execution | Human makes the edit, logs it, MadRush verifies (read-back via host connectors where possible) | MadRush executes via platform APIs under guardrails |
| Reach | People who live in Claude/MCP hosts — agencies first | Founders who don't live in Claude — "everyone can just use it" |
| Cost to build | Mostly built today (33 tools, per-customer links, metering); P0-A is ~two weeks | Quarters of work; Meta/Google app review; ongoing inference bill |
| Monetization | Now — hosted connector, per-customer links, agency plans | Later — self-serve SaaS tiers |

**Decision: ship A first.** It is most of the way built, it is the fastest path to paying agencies, and it matches the wedge — the gates are the moat, not the dashboard. **B is the expansion funded by A's revenue**, gated on paying customers, not built on spec. **B is an option, not a foregone destination:** if A (agency-first, MCP-native) proves to be the whole business, B may never need to ship. Keep it fully specified so it stays coherent if demand proves it out, but let real agency demand — not this document — decide whether B gets built. Build first-party ingestion only for sources host connectors cannot reach; everything else B needs (own ingestion, execution, web app, billing, inference) stays specified in Sections 6B–8.

Two consequences run through the rest of this spec:

- **"No ingestion of its own" is architecture under A, not a defect** (see G1, Section 4.2). It becomes a defect only for B. What A still owes is row contracts and freshness checks — garbage rows in means confident wrong verdicts out.
- **Inference cost flips sides.** Under A the host pays for the LLM. Under B MadRush pays, per active user, and that line must sit in pricing and SLOs (Sections 12, 17) before B is committed to.

## 2. Target users and jobs to be done

| User | Situation | Job to be done | Success feels like |
|---|---|---|---|
| Non-marketer founder | Runs ads themselves, no marketing hire | "Tell me if my ads are working and what to change, without jargon" | One clear action a day; no wasted spend surprises |
| In-house marketer | Owns Meta/Google budgets, reports to leadership | "Catch losers early, scale winners safely, prove impact" | Fewer manual checks; defensible decision log |
| Agency / freelancer | Manages many client accounts | "Run the same disciplined process across every client" | Portfolio view, client-ready updates, audit trail |

Secondary users: e-commerce operators (Shopify-first), local businesses running lead-gen ads, and creators selling products. All share one trait: they have money in ad platforms and no time to babysit them.

## 3. Product principles

1. **Decisions, not dashboards.** Every screen and tool output ends in a decision, a deliberate "do nothing", or a named missing input. Charts support decisions; they are never the deliverable.
2. **Guardrails before automation.** No automated money move ships until its limits, kill-switch, and rollback are specified and tested.
3. **Human approval for money moves.** Anything that changes spend, budgets, bids, audiences, or live creative requires explicit approval, unless the user has pre-approved a bounded rule (Section 7.1).
4. **Evidence for every recommendation.** Each recommendation carries the numbers behind it, the window used, data freshness, and confidence. No naked verdicts.
5. **Plain language first.** Verdicts in words a founder understands; technical detail one level down, never hidden.
6. **Memory compounds.** Every decision, outcome, and override is logged, so MadRush gets smarter per brand and the user can audit why anything happened.
7. **Works where the user works.** Claude (MCP) is the first surface — under Product A, the only surface. Web app, Slack, WhatsApp, and email arrive with Product B and carry the same decisions.

## 4. Current state (December 2026)

MadRush today is a two-layer product used through Claude:

- **Layer 1 — hosted connector** ("Madrush Connector", Active as a custom plugin in Claude): the engine, rules, and memory — brand files, decision log, approvals, scheduled runs, and claimed 14-day backups. 33 tools (17 read / 16 write in settings), every tool set to "Needs approval" in Manual mode.
- **Layer 2 — free self-hosted plugin:** skills, agents, hooks, and a local memory sheet. No connector, no hosted memory.

By design, MadRush does **not** change anything in Meta or Google itself: a human makes the edit, then logs it. That safety stance is correct; the missing piece is verification that the edit happened.

### 4.1 Existing tool inventory

| Area | Tools |
|---|---|
| Setup and economics | `setup_status`, `create_brand`, `get_brand`, `update_brand`, `list_brands`, `validate`, `missing_inputs`, `econ`, `plan`, `stage`, `record_connection`, `projects` |
| Daily decisions | `due`, `lights` (SCALE / KEEP / HOLD / PAUSE / WAIT), `ads` (creative verdicts), `pacing`, `test_check` |
| Change control and approvals | `change_check`, `request_approval`, `decide_request`, `list_requests`, `log_decision`, `read_log` |
| Weekly loop | `reconcile`, `audit`, `audit_template`, `learn`, `client_update` |
| Extras | `creators`, `skill`, `skills`, `feedback`, `share_run` |

A live `setup_status` check succeeded but showed **0 brands, name unset, folder not stored, run sharing off** — the hosted memory is effectively uninitialized in that view. Onboarding, not engine quality, is the first failure a new user hits.

### 4.2 Gaps this spec must close

| # | Gap | Consequence |
|---|---|---|
| G1 | No data ingestion of its own; analysis tools take rows passed in | **Architecture under A, defect only under B.** Orchestrating host connectors is the design ("any connector that gives the rows can fill a role"). The real A-gap is contract discipline: without row contracts + freshness checks, stale or partial rows silently drive confident wrong verdicts. B closes it with first-party ingestion (Section 6B) |
| G2 | No execution and no read-back verification | Logged decisions may never have been applied; the loop never closes |
| G3 | No delete / archive / rename / search / pagination | Workspaces rot; lists break at scale |
| G4 | No health/version tool; no export/backup-restore tool | Claimed 14-day backups are unverifiable and unrestorable by the user |
| G5 | Token-in-URL auth on a temporary host; no OAuth, scopes, expiry, or rotation shown | Cannot be sold or trusted with client ad accounts |
| G6 | Read/write classification mismatches (`audit_template`, `lights`, `ads`, `creators`, `pacing`, `change_check`) | Approval prompts don't match real side effects; either friction or false safety |
| G7 | Duplicate older connector with same-named tools | The assistant can call the wrong connector; results become ambiguous |
| G8 | Onboarding incomplete (0 brands, name/folder unset) | New users reach a dead end before first value |

## 5. Target architecture

This is the **Product B** end-state. Product A is the same decision core, memory, and approvals, with ingestion and execution borrowed from host connectors and human hands respectively (Section 1A). Nothing in A is thrown away in B — B replaces the borrowed layers with owned ones.

```text
Surfaces        Claude (MCP) · Web app · Slack · WhatsApp · Email · API
                     |            (same decisions, same approvals)
Decision core   Rules + statistics engine · Economics model · Playbooks
                     |            (evidence + confidence on every output)
Action layer    Approval service -> Execution service -> Verification (read-back)
                     |
Memory          Brands · Decision log · Approvals · Outcomes · Audit trail
                     |
Ingestion       Meta Ads · Google Ads · Shopify · GA4 · CRM / leads · Sheets/CSV
                     (OAuth, scheduled sync, freshness tracked per source)
```

### 5.1 Ingestion and connectors

- **Meta Ads** (B): campaigns, ad sets, ads, spend, impressions, clicks, conversions, revenue where available; account, pixel/dataset, and catalog identifiers stored per brand.
- **Google Ads** (B): campaigns, ad groups, keywords/search terms where permitted, spend, conversions, conversion value.
- **Shopify** (B): orders, revenue, refunds, product margins inputs; the ground truth for reconcile.
- **GA4 / analytics** (P1): sessions, landing-page performance, funnel drop-off for CRO diagnosis.
- **CRM / lead sources** (P1): lead volume and quality stages for lead-gen brands (generic webhook + CSV first, native integrations after).
- **Manual / CSV / Sheets import** (B): fallback for any source without an API, so no user is blocked.
- Every source shows **last synced at, sync status, and coverage window**. Analysis tools must refuse or clearly caveat verdicts when data is stale beyond a per-source threshold (default: ads data older than 26 hours).

### 5.2 Decision engine

- Keeps the existing verdict vocabulary: `lights` (SCALE / KEEP / HOLD / PAUSE / WAIT), creative verdicts via `ads`, `pacing`, `test_check`, `econ`, `plan`, `stage`.
- Every verdict returns: recommendation, evidence rows, comparison window, money impact estimate, confidence (high/medium/low with reason), data freshness, and the exact next action.
- Low-volume rules are first-class: minimum spend/conversion thresholds before PAUSE/SCALE verdicts, rolling-window evaluation instead of single-day reactions, and explicit "not enough data yet — check again on \<date\>" outputs.
- Economics per brand: AOV, gross margin, target CPA/ROAS, break-even CPA, payback window. `econ` derives guardrail thresholds from these; missing inputs are requested via `missing_inputs`, never assumed silently.

### 5.3 Approval, execution, verification

- **Approval service:** every proposed money move becomes a request (`request_approval`) with before/after values, money impact, evidence, expiry, and approver. `decide_request` records approve/reject/edit. Approvals are actionable from Claude, web, Slack, and WhatsApp with identical semantics.
- **Execution service (P1):** applies approved changes via Meta/Google APIs — budget changes, pause/resume, bid caps, schedule changes. Each execution is idempotent, dry-runnable (`change_check` shows the exact diff first), and reversible where the platform allows.
- **Verification / read-back (P1; manual-mode version ships in P0-A item A4):** after execution — or after a human logs a manual edit — MadRush re-reads the platform state and confirms the change is live, or raises a mismatch alert. This closes gap G2 and is the single biggest trust feature.
- **Outcome tracking:** 3/7/14 days after a decision, MadRush compares expected vs actual and writes the result to the decision log via `learn`.

### 5.4 Memory, scheduling, notifications

- **Memory:** brand files, decision log (`log_decision` / `read_log`), approvals, outcomes, and per-brand learnings persist server-side (Layer 1) with export and restore (Section 6.7).
- **Scheduling:** daily decision run (`due`), weekly reconcile/audit, and threshold alerts (spend spike, zero conversions with spend, tracking break, budget exhaustion forecast).
- **Notifications:** Slack, WhatsApp, and email digests that lead with the decision needed, not a chart. Every alert deep-links to the approval action.

### 5.5 Creative, landing, email, SEO, CRO modules

- **Creative pipeline (P1):** brief generation from winning/losing patterns, creative test plans (`test_check`), fatigue detection (frequency + CTR decay), and a creative library tagged by angle, hook, and result.
- **Landing / CRO (P1):** funnel diagnosis (view → cart → checkout → purchase), page-level recommendations tied to ad traffic quality.
- **Email / retention (P2):** campaign calendar prompts, abandoner-recovery checks, list-growth diagnostics — recommendations first, sending stays in the user's ESP.
- **SEO / content (P2):** search-demand gaps vs paid keywords, content briefs; advisory only.
- Each module follows the same contract: evidence, one next action, money impact, approval before any external change.

## 6. P0-A — The two-week build list (Product A, sellable)

P0-A goal: turn the existing 33-tool connector into something an agency can buy and onboard a client onto unaided — **inside Claude, orchestrating the connectors they already have.** No own ingestion, no own execution, no web app; those are Product B (Section 6B). Each item is ticket-ready: what, why, acceptance check.

### Week 1 — Stop the friction, finish the setup

| # | What | Why | Acceptance check |
|---|---|---|---|
| A0 | **Validate the engine's verdicts on real accounts (evidence gate).** Run `lights`/`econ`/`ads` over real historical accounts (the `backtests` set, plus 2-3 live agency accounts with permission) and reconcile each verdict against what actually happened. Record hit/miss per verdict type; fix or explicitly caveat any rule that misfires, before any shell polish | The moat is the gates being *right*. A wrong verdict on a real account plus polished onboarding is worse than no product, and nobody has checked the engine against real outcomes yet. Do this before building the shell around it | On ≥3 real accounts, every `lights`/`ads`/`econ` verdict is reconciled against the actual outcome; misfires are fixed or caveated; a one-page accuracy note exists (verdict type → hit rate → known failure modes). **First pass done on 1 of 3 accounts — see `docs/A0-ENGINE-ACCURACY.md`: PAUSE 13/13, SCALE/KEEP unproven, 2 fixes identified** |
| A1 | **Fix tool annotations.** `lights`, `ads`, `pacing`, `change_check`, `audit_template` are pure reads that compute verdicts — declare them read-only so they stop prompting for approval. Audit all 33 tools' declared vs actual side effects; CI test fails a "read-only" tool that writes (Section 10) | G6: approval prompts that don't match reality train users to click through — friction now, false safety later. This is an afternoon, not a project: do it first among the build items (A0 runs in parallel as the evidence gate) | In Manual mode, a full daily run (`due` → `lights` → `ads` → `pacing`) prompts zero times for reads; every write tool still prompts; annotation CI test green |
| A2 | **Finish onboarding.** Brand creation, workspace name, and folder storage actually complete; `setup_status` returns a resumable checklist instead of a dead end. Guided first-brand flow in-conversation: name → template/economics → `validate` → first `lights` run | G8: live check showed 0 brands, name unset, folder not stored — the first failure a new user hits is setup, not engine quality | Fresh workspace → first decision with evidence in one session, unaided; `setup_status` shows brand ≥ 1, name set, folder stored; abandoning mid-setup resumes from the checklist |
| A3 | **Row contracts + freshness for host connectors.** Publish the exact row schema each analysis tool accepts (fields, units, currency, timezone, window); validate on entry and reject/caveat malformed, partial, or stale rows with structured errors (`STALE_DATA`, `MISSING_INPUT`); every verdict carries `data_as_of` and source | G1-under-A: orchestrating host connectors is the architecture, but garbage rows in = confident wrong verdicts out. This is A's substitute for owning ingestion | Feeding stale (>26h ads data), partial, or wrong-currency rows produces a caveat/refusal, never a naked verdict; 100% of decision outputs show freshness + source |
| A4 | **Approval UX friction reduction.** One approval card format in Claude: what changes, before → after, money impact, evidence, expiry, Approve / Edit / Reject. Bulk-approve low-risk batches under a total money-impact cap; 48h expiry; stale evidence forces re-run. Manual execution stays: approval → step-by-step instructions → "mark done" → read-back check via host connector where possible | Approvals are the product's trust surface; today every tool prompts (A1) and the card format is unspecified. Verification of manual edits is the loop-closer A can ship without execution APIs | An approver can decide from the card alone, without scrolling the chat; expired/stale approvals cannot be approved; "mark done" triggers a verification result or a named mismatch |

> **Checkpoint — do not start Week 2 until this is true.** A0 passes (engine verdicts reconcile on real accounts) and A1–A4 are live; then **put the product in front of 1–2 real agencies and have one run a real client through it.** Week 2 (A5–A8) is "sellable at scale" work — housekeeping, health, hosting, billing — only worth building once a real agency has said the Week-1 product is worth paying for. Their reaction reorders everything below. If no agency bites, the gap is positioning or the engine, not the shell; fix that before building more shell.

### Week 2 — Make it operable and sellable

| # | What | Why | Acceptance check |
|---|---|---|---|
| A5 | **Housekeeping CRUD.** Rename/archive/delete (soft-delete, 30-day recovery) for brands, projects, log entries, requests; search across brands/log/requests; cursor pagination on `list_brands`, `list_requests`, `read_log`, `projects` | G3: workspaces rot without it; agencies with many clients hit list limits first | All four entity types rename/archive/delete/restore; search returns across entities; lists paginate with `next_cursor` at >50 items |
| A6 | **Health, export, backup-restore.** `health` tool (version, uptime, last run per brand, backup status); `export_workspace` (JSON + CSV); daily backups retained ≥14 days with a tested restore drill | G4: 14-day backups are claimed but unverifiable/unrestorable — unsellable to agencies holding client data | `health` answers version + backup status; export file re-imports cleanly; restore drill demonstrated and logged |
| A7 | **Duplicate connector cleanup.** Remove or rename-and-deprecate the older duplicate connector with same-named tools; publish old → new migration note; one canonical MadRush connector | G7: the assistant can call the wrong connector and results become ambiguous — a silent correctness bug | Only one MadRush connector installable; no duplicate tool names; migration note published |
| A8 | **Per-customer links + metering/billing for agencies.** Production hosting/domain (off the temporary host), scoped expiring rotatable tokens per customer (no token-in-URL), usage metering per workspace/brand, plan limits, invoicing. Read-only token physically cannot write | G5 + monetization: A is sellable now, but not on a temporary host with token-in-URL auth. Agencies are the first buyers | A paying agency gets its own link/token, usage is metered and invoiced; revoked/expired token fails closed; read-only scope write attempt is rejected server-side |
| A9 | **Agency quickstart docs.** Install → connect host connectors (Meta/Shopify/Google) → first brand → first decision → approval flow → client update. One page, plus a worked example with sample rows. State the skills/IP boundary (Section 11.1) in the docs | A sells through agencies onboarding themselves; docs are the onboarding team until B exists | A new agency user reaches first decision following only the quickstart, in usability test; no step requires asking the MadRush team |

**P0-A non-negotiables** (carry into B): no verdict without evidence, window, freshness, confidence; no silent defaults for money inputs; every write logged with actor, timestamp, before/after, surface.

## 6B. Expansion — Product B (standalone SaaS), gated on A revenue

Everything in Sections 6.1–6.8 was P0 in v1.0. It is now the **Product B expansion**: own web app, own OAuth ingestion, own execution, own billing, own inference. **Gate: A has paying agencies and revenue to fund it** — plus Meta/Google app review timelines and the inference-cost line (Sections 12, 17) explicitly budgeted. The requirements below are unchanged; they are the **option** ("everyone can just use it"), demand-gated and resequenced — not an inevitability. Build first-party ingestion only for sources host connectors cannot reach, even inside B.

B goal: a non-marketer founder goes from sign-up to first trustworthy decision in **10 minutes**, with no other connector required.

### 6.1 Identity, hosting, auth

- Production domain and hosting (replace the temporary host); TLS everywhere; status page.
- OAuth 2.0 sign-in (Google first) plus email magic link. No token-in-URL anywhere.
- Connector auth for MCP clients: OAuth with scoped, expiring, rotatable tokens; scopes at minimum `read`, `propose`, `approve`, `execute`, `admin`. A read-only token must be physically unable to write.
- Workspace model: user → workspace → brands. One user can belong to multiple workspaces (agency case).

### 6.2 Ten-minute onboarding wizard

1. Create workspace, name the brand (template picker, Section 6.4).
2. Connect Meta and/or Google via OAuth; pick ad account(s).
3. Connect Shopify or enter AOV/margin manually; set target CPA or ROAS (with sane suggested defaults, clearly labelled as suggestions).
4. Backfill 90 days of history; show sync progress and data-quality checks (tracking present? conversions firing? currency/timezone confirmed?).
5. First decision run: `lights` + `pacing` + top-3 actions with evidence.
6. Invite approver (optional) and choose alert channel (Slack/WhatsApp/email).

Exit state: `setup_status` returns brand count ≥ 1, name set, connections healthy, last sync fresh. The current "0 brands, name unset" state must be impossible to reach silently — incomplete setup shows a resumable checklist.

### 6.3 Ingestion and freshness

- Scheduled sync: ads hourly, store/orders hourly, full reconcile daily; manual "sync now" per source.
- Normalized schema across Meta/Google/Shopify (Section 9) with currency and timezone normalized per brand, original values preserved.
- Freshness surfaced in every tool output (`data_as_of`, per-source status). Stale data downgrades confidence and is stated in the verdict, never hidden.
- Backfill on connect (90 days default), incremental sync after, deduplication on platform IDs.

### 6.4 Brand templates

- Templates: D2C e-commerce, lead generation, local services, app installs, creator/store. Each pre-fills economics prompts, guardrail thresholds, verdict windows, and the weekly checklist.
- Templates are starting points: every default is visible and editable, and `validate` flags values that look like unedited placeholders.

### 6.5 Approval UX (B: extend A's card to every surface)

- One approval card format everywhere (Claude — shipped in P0-A item A4 — plus web, Slack, WhatsApp in B): what changes, before → after, money impact, evidence summary, risk note, expiry, Approve / Edit / Reject.
- Bulk approve for low-risk batches with a total money-impact cap; anything above the cap needs item-by-item approval.
- Approval requests expire (default 48 hours) and stale evidence forces a re-run before approval.
- In A and early B execution is still manual: approval produces step-by-step instructions plus a "mark done" action that triggers read-back verification (Section 5.3). The user is never left wondering whether it worked.

### 6.6 Correct tool annotations and housekeeping (shipped in P0-A items A1/A5; B keeps them under CI)

- Fix read/write classification for `audit_template`, `lights`, `ads`, `creators`, `pacing`, `change_check`: declare true side effects (read-only, writes memory, writes external) so approval prompts match reality. Pure reads never prompt.
- Housekeeping CRUD: rename, archive, and delete (soft-delete with 30-day recovery) for brands, projects, log entries, and requests; search across brands/log/requests; cursor pagination on every list tool (`list_brands`, `list_requests`, `read_log`, `projects`).
- Remove or rename the duplicate older connector so tool names are unambiguous; publish a migration note mapping old → new.

### 6.7 Health, export, backup, restore (shipped in P0-A item A6; B adds per-source sync status)

- `health` tool/endpoint: version, uptime, per-source sync status, queue depth, last successful run per brand.
- `export_workspace`: full export (brands, decision log, approvals, outcomes, settings) as JSON + CSV, on demand.
- Backups: automated daily, retained at least 14 days (matching the existing claim — now verifiable), with a tested `restore` flow and a restore drill in the release checklist. Backup status visible in `health`.
- Data deletion: workspace deletion removes hosted data and revokes platform tokens, with confirmation and audit entry.

### 6.8 B non-negotiables (same as P0-A, enforced on owned pipes too)

- No verdict without evidence, window, freshness, and confidence.
- No silent defaults for money inputs (margin, target CPA/ROAS).
- Every write is logged with actor, timestamp, before/after, and source surface.

## 7. P1 — Close the loop (Product B, after 6B)

P1 goal: approved decisions execute themselves safely, prove they landed, and report whether they worked — across a team. Execution requires B's owned ingestion and platform app review; it does not start until A revenue funds B and manual-edit verification (A4) is proven — automating an unverified loop scales mistakes.

### 7.1 Execution with guardrails

- Execute approved changes via Meta/Google APIs: budget up/down, pause/resume, bid caps, ad-set/ad toggles. Creative publishing follows in the same framework once asset handling is proven.
- Guardrails per brand: max daily budget change (₹ and %), max total daily spend, protected campaigns (never auto-pause), allowed action types, execution windows (e.g. no changes 11pm–6am local).
- Pre-approved rules (opt-in, bounded): e.g. "pause any ad set spending > 2× target CPA with zero conversions over 3 days, max 5 pauses/day". Rules are versioned, simulated on history before activation, and kill-switchable in one tap.
- Every execution: dry-run diff (`change_check`), idempotency key, platform response stored, read-back verification within 15 minutes, mismatch alert with one-tap revert where supported.

### 7.2 Scheduled runs and alerts

- Daily decision digest at user-chosen time; weekly reconcile + audit; monthly economics review.
- Alerts: spend anomaly, conversion tracking break (spend with zero events), budget exhaustion forecast, disapproved ads, verification mismatch, approval expiring.
- Channels: Slack, WhatsApp, email; per-user channel preferences; quiet hours; alert deduplication so one incident sends one message.

### 7.3 Attribution and reconcile depth

- `reconcile` compares platform-reported conversions/revenue vs store/CRM truth, quantifies the gap, and states which number decisions used and why.
- Tracking health checks: pixel/dataset event presence, duplicate events, checkout-step coverage; a fix brief is generated when a gap is found (what's missing, evidence, acceptance test).
- Decision windows account for attribution lag: recent days marked provisional, verdicts weighted to settled data.

### 7.4 Creative testing pipeline

- Structured tests: hypothesis, variants, budget, duration, success metric, minimum detectable effect — `test_check` judges results only when the test has enough data.
- Fatigue and saturation detection per creative/audience; refresh briefs generated from fatigue signals and past winners.
- Creative library with angle/hook/format tags and performance history; `creators` workflow for UGC sourcing, briefs, and usage-rights tracking.

### 7.5 Multi-user, roles, audit

- Roles: Owner, Admin, Marketer (propose), Approver (approve money moves), Viewer, Client (read-only, scoped to their brand).
- Separation of duties option: proposer cannot approve own request above a threshold.
- Full audit trail: who proposed, approved, executed, overrode — exportable; overrides require a reason and feed `learn`.

### 7.6 Billing and plans

- Subscription billing with trials, plan limits (brands, ad accounts, seats, executions/month), usage metering, invoices, and dunning. Failed payment degrades to read-only, never deletes data.
- Layer 2 self-hosted plugin remains free; hosted memory, ingestion, execution, and alerts are the paid layer.

## 8. P2 — Become a platform

- **Playbook marketplace:** vetted playbooks (launch, scale, festive sale, lead-gen quality, creative refresh) installable per brand; authors can publish, version, and charge; every playbook declares its guardrails and required inputs. Only MadRush-owned or author-owned playbooks can be sold — the credited MIT skills library (Section 11.1) is never sold or white-labelled as first-party.
- **Benchmarks:** opt-in, anonymized, aggregated benchmarks by category and spend band (CPA, CTR, conversion rate) with minimum cohort sizes so no brand is identifiable. Benchmarks inform confidence, never override brand economics.
- **Agency white-label:** agency branding on client reports and digests, client portals, portfolio-level `due` across all clients, per-client approval routing.
- **Public API and webhooks:** REST API mirroring MCP tools, webhooks for decision proposed/approved/executed/verified/outcome-recorded, API keys with scopes.
- **More surfaces and sources:** additional ad platforms, marketplaces, and CRM/ESP integrations driven by user demand; mobile app only if digest/approval usage proves the need.

## 9. Data model sketch

Core entities (all scoped by `workspace_id`, soft-deletable, timestamped):

| Entity | Key fields |
|---|---|
| Workspace / User / Membership | name, plan, role, alert preferences |
| Brand | name, template, currency, timezone, economics (AOV, margin, target CPA/ROAS), guardrails, stage |
| Connection | provider, account IDs, OAuth token reference, scopes, status, last sync, coverage window |
| MetricDaily (normalized) | brand, source, campaign/ad set/ad IDs, date, spend, impressions, clicks, conversions, revenue |
| Decision | brand, type, verdict, evidence snapshot, money impact, confidence, proposed by, status |
| ApprovalRequest | decision, before/after, approver, expiry, outcome, reason |
| Execution | approval, platform, action, idempotency key, platform response, verification status |
| Outcome | decision, window (3/7/14d), expected vs actual, verdict on the decision |
| LogEntry | actor, action, entity, before/after, surface, timestamp |
| Alert / Schedule | type, channel, cadence, quiet hours, dedupe key |
| Creative / Test | asset refs, tags, hypothesis, variants, result |
| Playbook / Skill | version, inputs, guardrails, steps |

Rules: evidence snapshots are immutable (a decision shows the data it was made on, even after re-sync); money stored in minor units with currency; platform IDs stored verbatim; PII minimized (Section 11).

## 10. MCP tool contract standards

- **Naming:** `verb_noun` snake_case, stable once shipped; renames ship with a deprecated alias for one major version. One canonical connector; no duplicate tool names across connectors.
- **Annotations:** every tool declares `read_only`, `writes_memory`, `writes_external`, `requires_approval`, and required scope. Annotations are tested in CI against actual behavior (a "read-only" tool that writes fails the build).
- **Inputs:** typed schemas, explicit units (currency, timezone, date windows), no free-text where an enum exists. Missing inputs return a structured `missing_inputs` list, not a guess.
- **Outputs:** structured JSON plus a short human summary. Decision outputs always include evidence, window, `data_as_of`, confidence, money impact, and next action.
- **Errors:** machine-readable codes (`STALE_DATA`, `MISSING_INPUT`, `GUARDRAIL_BLOCKED`, `PLATFORM_ERROR`, `PERMISSION_DENIED`) with a human explanation and the fix. Platform errors include the platform's message verbatim.
- **Idempotency:** all write tools accept an idempotency key; retries never double-apply a budget change or duplicate a log entry.
- **Pagination:** cursor-based on every list tool, default 50, max 200, with `next_cursor` and total count where cheap.
- **Versioning:** tool schema changes are additive within a major version; `health` reports server and schema versions.
- **New tools implied by this spec:** `health`, `connect_source`, `sync_now`, `connection_status`, `archive_brand`, `delete_brand`, `rename_brand`, `search`, `export_workspace`, `restore_backup`, `verify_execution`, `list_executions`, `set_guardrails`, `simulate_rule`.

## 11. Security, privacy, compliance

- Platform OAuth tokens encrypted at rest (KMS-backed), never logged, never returned by any tool, rotatable and revocable per connection; disconnecting revokes at the provider where supported.
- Least-privilege scopes per provider; read-only connections by default, write scope requested only when execution is enabled for that brand.
- Workspace isolation enforced server-side on every query; role checks on every write; approval actions require authenticated identity, not just a link.
- PII: MadRush needs aggregates, not customer identities. Order/lead ingestion stores counts and values; any unavoidable PII is hashed or excluded, with a documented data map.
- Retention: raw metrics retained while the workspace is active; export anytime; deletion completes within 30 days including backups aging out; audit entries retained per plan/legal needs.
- Compliance basics: privacy policy, terms, DPA for agencies, data-residency note, breach-notification process, and platform policy compliance for Meta/Google API use (including app review where required).
- Secrets management, dependency scanning, and an annual penetration test before agency/enterprise sales.

### 11.1 Skills/IP boundary and licensing stance

- **The current marketing-skills library is Corey Haines' work under MIT — not MadRush's.** It ships as a credited add-on with its licence and attribution intact. It cannot be sold, white-labelled, or presented as first-party MadRush IP, in the marketplace (Section 8), agency white-label, or anywhere else.
- **What is MadRush's to monetize:** the decision engine and economic gates, memory/approvals/decision log, guardrails, and any skills/playbooks authored by MadRush itself. The spec, docs, and pricing must keep this boundary explicit — "resembles ours" is not ours. Before any skill is put behind a paid tier, its provenance is recorded (author, licence, right to charge).
- **Licensing stance (to confirm — open decision 9):** the paid layer — hosted engine/memory under A; ingestion and execution under B — stays **closed / source-available**, not open source. If that layer is the moat, it is not given away. The free Layer 2 plugin remains free; exactly which MadRush-authored skills stay in it is open decision 5.

## 12. Reliability and observability

- SLOs: ingestion freshness (ads data < 2 hours old, 99% of brand-days), decision run success ≥ 99.5%, approval notification delivery < 5 minutes, execution verification < 15 minutes.
- Every sync, run, execution, and alert is a tracked job with retries, dead-letter handling, and user-visible status — silent failure is a bug class, not an edge case.
- Structured logs with workspace/brand/job IDs; error tracking; uptime and freshness dashboards; on-call alert when freshness SLO burns.
- Platform API rate-limit handling with backoff and per-account budgets; partial failures degrade to caveated verdicts, never fabricated numbers.
- Backup restore drill each release; disaster-recovery runbook with RPO ≤ 24 hours, RTO ≤ 4 hours.
- **Inference cost (explicit line, B only):** under A the host pays for the LLM and MadRush's marginal cost per decision run is hosting only. Under B every verdict, digest, and alert is MadRush-paid inference — track cost per active workspace per month, set a budget/alert threshold, and include it in unit economics before B pricing is set (Section 17). Model choice, caching, and deterministic-engine-first routing (LLM writes language, engine computes verdicts) are cost controls, not afterthoughts.

## 13. UX requirements for non-marketers

- **One next action** per digest/screen, ranked by money impact; everything else is "also noticed".
- Plain language: "This ad spent ₹4,200 in 3 days with no sales. Pausing it saves about ₹1,400/day." Jargon (CPA, ROAS, CTR) is defined inline on first use per user.
- Money impact on every recommendation, in the brand's currency, with the basis shown ("based on last 7 days").
- Confidence shown as words with a reason: "High confidence — 14 days of data, 38 sales" or "Low — only 2 days since launch; check again Friday."
- "Do nothing" is a valid, explicit output with the reason and the next check date — it builds more trust than forced activity.
- Undo/revert wherever the platform allows; every automated action explains how to stop it.
- Empty and error states teach: what's missing, why it matters, and the one step to fix it.

## 14. Acceptance criteria

### P0-A exits when (Product A sellable)

- Items A0–A9 each pass their acceptance check (Section 6). In particular: the engine's verdicts were reconciled against real outcomes (A0) before any shell polish; the Week-1 checkpoint cleared — at least one real agency ran a real client through the Week-1 product before Week-2 build began; read tools never prompt; a fresh workspace reaches first decision unaided; stale/partial host-connector rows caveat or refuse; only one canonical connector exists; a paying agency is onboarded on its own scoped link with metering, following only the quickstart.

### Expansion B (6B) exits when

- A new founder completes onboarding (connect Meta + Shopify or manual economics) and receives a first decision with evidence in under 10 minutes, unaided, in usability tests.
- `setup_status` on a fresh workspace guides to completion; no path leaves 0 brands/name unset without a visible checklist.
- Verdicts refuse or caveat on stale data; freshness appears in 100% of decision outputs.
- Read-only tools never prompt for approval; write tools always declare side effects; CI annotation tests pass.
- Rename/archive/delete/search/pagination work on brands, projects, log, requests.
- Export produces a complete workspace file; restore from backup is demonstrated in a drill.
- Only one MadRush connector exists with unambiguous tool names; auth is OAuth with scopes/expiry/rotation and no token-in-URL.

### P1 exits when

- Approved budget/pause changes execute via API and verify by read-back within 15 minutes; mismatches alert with revert offered. Zero executions without approval or a bounded pre-approved rule.
- Guardrail breaches are blocked before execution and explained (`GUARDRAIL_BLOCKED`).
- Daily digest and alerts arrive on Slack/WhatsApp/email with working approve actions; deduplication proven in tests.
- `reconcile` quantifies platform-vs-store gaps and names the number decisions used.
- Roles and separation-of-duties enforced; audit trail exportable and complete.
- Billing live: trial → paid → failed-payment read-only degradation, with no data loss.

### P2 exits when

- A third-party playbook installs, runs under guardrails, and reports outcomes; benchmarks meet cohort minimums; an agency runs ≥ 5 client brands white-labelled; API/webhooks pass contract tests.

## 15. Roadmap

| Phase | Theme | Indicative scope |
|---|---|---|
| **P0-A (~2 weeks)** | **Product A sellable** | Engine-verdict validation on real accounts (A0), annotations fix, onboarding completion, row contracts/freshness, approval UX → **week-1 checkpoint with 1–2 real agencies** → housekeeping, health/export/restore, duplicate cleanup, per-customer links + metering/billing, agency quickstart (Section 6) |
| **Expansion B (gated on A revenue)** | **Usable by everyone** | Own web app, OAuth ingestion (only where host connectors can't reach), templates, billing, own inference with cost line (Section 6B) |
| P1 | Closed loop | Execution + guardrails + verification, scheduling/alerts, reconcile depth, creative pipeline, roles/audit |
| P2 | Platform | Playbook marketplace (MadRush/author-owned only), benchmarks, agency white-label, public API/webhooks, more sources |

Sequence: A0 (validate the engine's verdicts on real accounts) is the evidence gate — run it alongside A1 (annotations, an afternoon, unblocks daily use). Then A2 onboarding and A3 row contracts (first trustworthy value). **Checkpoint: put A1–A4 in front of 1–2 real agencies and have one run a real client before building A5–A8** — the week-2 sellability work is only justified once an agency wants to buy. B does not start until A has paying agencies; P1 execution does not start until manual-edit verification (A4) is proven — automating an unverified loop scales mistakes.

## 16. Success metrics

Proposed targets to validate, not current results:

- **Activation:** ≥ 60% of sign-ups reach first decision within one session; median time-to-first-decision < 10 minutes.
- **Trust:** ≥ 90% of proposed decisions approved or explicitly edited (not ignored); verification mismatch rate < 1% of executions.
- **Value:** decisions logged with expected vs actual outcome — the provable metric. ≥ 80% of decisions get an outcome review (3/7/14-day) comparing what was predicted with what happened. No "waste paused / money saved" counterfactual claims in product, pricing, or marketing: they cannot be attributed honestly, and the decision log can.
- **Retention:** weekly decision-run engagement (digest opened / action taken) as the core habit metric; logo retention by cohort.
- **Quality:** stale-data verdicts = 0 without caveat; support tickets per activated workspace trending down after onboarding fixes.

## 17. Pricing and packaging sketch

- **Free (Layer 2):** self-hosted plugin, skills and playbooks, local memory. The adoption wedge; no hosted data. Credited MIT skills stay credited and free (Section 11.1).
- **Agency (Product A, first revenue):** hosted connector, per-customer links, metering, client brands via host connectors, manual execution with verification. White-label/portals/API arrive with B/P2.
- **Starter (Product B):** 1 brand, Meta or Google, daily digest, manual execution with verification, 1 seat. For founders.
- **Growth (Product B):** up to 5 brands, Meta + Google + Shopify, execution with guardrails, alerts, creative pipeline, 5 seats. For in-house marketers.
- Price on brands/seats, not ad spend, for self-serve tiers — spend-based pricing punishes the scaling MadRush is meant to cause. Percentage-of-spend exists only as a bespoke agency option, negotiated per contract, never the default. Exact price points are an open decision (Section 20).
- **Inference cost in pricing:** A tiers carry no inference line (host pays). B tiers must price in per-active-user inference (Section 12) — if inference per workspace approaches the tier price, the tier is wrong, not the user. Meter it from B's first day; do not discover it in the margin.

## 18. Non-goals

- Not a full ad-platform replacement: campaign creation wizards and deep audience builders stay in Meta/Google until execution is proven.
- Not an autonomous spender: no unbounded automation, ever; pre-approved rules are bounded, simulated, and kill-switchable.
- Not a creative studio: MadRush briefs and judges creative; production stays with the user or their tools.
- Not a general analytics/BI tool: if it doesn't change a marketing decision, it doesn't ship.
- Not a CRM/ESP: retention modules recommend; sending stays in the user's systems.

## 19. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Bad recommendation spends real money | Evidence + confidence on every verdict, guardrails, approval for money moves, low-volume thresholds, revert paths |
| Platform API changes / app-review delays | Abstraction layer per provider, CSV/manual fallback, early app-review submission, read-only mode still valuable |
| Tracking gaps make verdicts wrong | Reconcile vs store truth, tracking health checks, provisional-data labelling |
| Users ignore digests | One next action, money impact first, channel choice, quiet hours, do-nothing outputs that earn trust |
| Agency data-mixing or leaks | Workspace isolation, scoped client roles, audit trail, pen test before enterprise push |
| Duplicate/legacy connector confusion | Single canonical connector, migration note, deprecated aliases with expiry |

## 20. Open decisions for Prashanth

1. **A-first sequencing:** confirmed in v1.1 (ship A, B funded by A revenue). Remaining trigger to set: what A revenue / paying-agency count opens the B gate?
2. **Execution stance:** confirm P1 execution with approval + bounded pre-approved rules, or stay manual-with-verification longer?
3. **First surface after Claude (B):** web app, Slack, or WhatsApp approvals first? (Spec assumes web + one chat channel in P1.)
4. **Pricing points** for Agency (A) and Starter/Growth (B), whether India-first pricing differs from global, and the bespoke %-of-spend agency terms.
5. **Layer 2 / skills boundary:** exactly which **MadRush-authored** skills stay free forever vs move behind hosted plans? (The Corey Haines MIT library is credited and free regardless — Section 11.1; it is not MadRush's to move behind a paywall.)
6. **Benchmarks consent model:** opt-in default off (spec assumption) vs opt-out with aggregation guarantees?
7. **Creative publishing:** in P1 scope or deferred until budget/pause execution is battle-tested?
8. **Duplicate connector:** delete outright or rename-and-deprecate with a migration window? (P0-A item A7 either way.)
9. **Licensing stance:** confirm the paid layer stays closed / source-available (Section 11.1), and the exact licence for Layer 2.
10. **Data residency / hosting region** for launch, given Meta/Google app-review and agency DPA needs.

---

*Grounding: current-state facts are from the MadRush connector review of 27 December 2026 (33 tools, Layer 1 hosted / Layer 2 self-hosted, manual execution by design, and the eight gaps in Section 4.2). v1.1 sequencing, the A-vs-B fork, inference-cost and skills/IP points follow Claude's review of v1.0 on 27 December 2026, accepted by Prashanth. v1.2 adds the A0 evidence gate, the Week-1 agency checkpoint, and the B-as-option reframe, from Claude's review of v1.1 on 27 December 2026, accepted by Prashanth. Targets, pricing structure, and sequencing are proposals for decision, not measured results.*
