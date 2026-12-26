---
name: perf-marketing-os
description: Growth and performance-marketing system for any brand, run by an agency or a solo founder from one config file per brand. Use for onboarding a brand, growth-stage diagnosis, budget plans, creator and ad-rights tracking, CRO gates, retargeting, scale or pause calls, graduating winning creatives, budget changes, tracking reconciliation, hygiene audits, and incidents.
---

# Performance Marketing OS

One method for every brand: product truth, a site that converts, AI-first content, creators with ad rights, audience building, single-angle retargeting, then scale (`references/growth-playbook.md`). Every number and decision comes from the engine. Never compute break-even, lights, caps, stage or plan in prose.

## Two ways to run it
1. **Extension connected (preferred, runs on this computer).** If tools named `list_brands`, `validate`, `stage`, `lights`, `ads` and so on are available from the Performance Marketing OS extension, use them. Brand files, data and logs live in the workspace folder chosen in the extension settings.
2. **No extension.** Run `python scripts/pmos.py <command> brands/<slug>.yaml ...` from the working folder. Keep brand files in `brands/` in the working folder, never inside this skill. Needs PyYAML (`pip install pyyaml`).

In a Claude project with no extension, one project is one brand and the brand file lives in the project's files: follow `references/claude-project.md`. It also says what is not remembered between chats.

| Job | Extension tool | Script command |
|---|---|---|
| See all brands | `list_brands` | `portfolio brands/*.yaml --md` |
| Setup (first use) | `setup_status`, `record_connection` | `setup brands/<slug>.yaml --md --surface claude`, then fill the `setup:` block |
| Numbers still missing | `missing_inputs` | `inputs brands/<slug>.yaml --md` |
| New brand | `create_brand`, then `update_brand` | copy `references/brand-config-template.yaml` to `brands/<slug>.yaml` |
| Gate 0 | `validate` | `validate` |
| Money math | `econ` | `econ` |
| Tracking (Gate 2) | `reconcile` (saves status) | `reconcile ... --platform-purchases N --spend X` |
| What is due today | `due` | `due brands/<slug>.yaml --last lights=<date>,reconcile=<date>,audit=<date> --md` |
| Learn from past decisions (weekly) | `learn` | `learn brands/<slug>.yaml rows.csv --decisions decisions.csv --md` |
| Many clients: one project each | `projects`, then `project` on every call | keep one workspace folder per client |
| Ad sets | `lights` (send `store_orders` when tracking is degraded) | `lights ... --store-orders orders.csv --platform meta` |
| Creatives inside ad sets | `ads` | `ads ... --audience <adset>=<size>` |
| Budget edit | `change_check` | `change` |
| Cap and month | `pacing` | `pacing` |
| Hygiene (Gate 1) | `audit_template`, `audit` | `audit-template`, `audit` |
| Creators and rights | `creators` | `creators` |
| Growth stage | `stage` | `stage --audit ... --creators ...` |
| Budget split | `plan` | `plan` |
| Decision log | `log_decision`, `read_log` | append to `logs/<slug>-decisions.csv` |
| Approvals | `request_approval`, `decide_request`, `list_requests` | `request`, `decide`, `requests` |
| Units | pass `unit` to the tool | `units`, and `--unit <id>` on any command |

## Non-negotiables
1. **Setup first, then a brand file.** On first use run `setup_status` and follow `references/setup.md`: a brand file that passes Gate 0, one ad platform and the store or CRM are required (connected, or manual with a named export); the rest is optional. Scale, pause and budget calls wait for the required steps. Then `list_brands`; for a new brand, onboard (`references/onboarding.md`).
2. **Gates before decisions.** A failed gate is the task. Do not work around it.
3. **The store or CRM counts sales.** Ad platforms are a guide. Exclusions are applied by the engine.
4. **Owner-only actions stay recommendations until approved.** Anything in `approvals.owner_must_approve` goes through `request_approval`. A pending request is a stop. Only an approved id, passed as `approval_id`, clears `change_check`.
5. **Every change is logged** with the gate status and a check-on date.
6. **Missing numbers are named, never guessed.** `econ` lists every assumption; report them.
7. **Client data stays separate.** One brand file per client. Never mix numbers across brands. Before reading orders or ad rows, check that the active store and the ad account are the ones saved in the brand file (`stack.store`, `stack.ads`). On a mismatch, switch the connector or stop.
8. **Any connector in, lessons out.** A source is a role (ads, sales, memory), not a product: any connector that gives the rows fills it (`references/memory.md`). Read the brand's memory at the start of a chat, write decisions and run dates at the end, and run `learn` weekly. A lesson is a suggestion to the owner. It never changes a rule, a threshold or a gate by itself.
9. **One system for every size.** `validate` reports `run_as` (solo, agency, enterprise). Do not ask the user to pick a mode. If the brand has units, name the unit on every money decision and never apply one unit's numbers to another.

## Gates
| Gate | Blocks |
|---|---|
| Setup (`setup_status`) | `lights`, `ads`, `change_check` until the required connections are answered |
| 0 Config (`validate`) | Everything |
| 1 Hygiene (`audit`) | Scaling and new tests while any blocker is failing or unanswered |
| 2 Tracking (`reconcile`, valid 7 days) | Scale and pause on platform data when broken or unknown; confirmation when degraded |
| 3 Maturity (inside `lights`/`ads`) | Judging the last attribution-lag days |
| Foundation (inside `stage`/`plan`) | Conversion spend held to a 5% test until CRO and tracking are proven |

## Growth ladder
G1 Foundation → G2 Proof → G3 Audience → G4 Convert → G5 Scale. `stage` places the brand from facts and lists the unmet exit criteria. When results stall, fix the first unmet criterion.

## Creatives inside ad sets
When one ad set holds many creatives, run `ads`. Proven winners get GRADUATE with a plan: own ad set, existing post ID, 5 to 9 iterations of the same concept. Small warm pools (under 50,000) are not split: iterate inside, graduate into a larger audience. Low-spend creatives are UNDERTESTED, not losers.

## Modes
| Request | Do |
|---|---|
| set up, install, connect Meta or Shopify, first use | `references/setup.md` |
| one Claude project per brand, no server, no extension | `references/claude-project.md` |
| a connector with no recipe, where to keep the log, what did we learn, are our calls working | `references/memory.md` + `learn` |
| email, SMS, SEO, site conversion, copy, content, social, pricing, launch, referrals: marketing beyond ad money | `references/marketing-skills.md`. The 41 playbooks load through the Madrush link (`skills`, then `skill`). Without the link, say they need it |
| planning a split test (two cities, audiences, offers) | script `testsize brands/<slug>.yaml --daily <per arm> --days <n>` first |
| a page or update for the client | script `update brands/<slug>.yaml decisions.csv` |
| onboard, new client, where do I start | `references/onboarding.md` |
| where is the brand, what next | `stage` + `references/growth-playbook.md` |
| daily check | `references/rhythm.md` daily |
| weekly review, client report | `references/rhythm.md` weekly; agency format in `references/operating-modes.md` |
| scale or pause | `lights`; then `ads` for the creatives inside |
| budget change | `change_check` first, then `log_decision` |
| creators, influencers, ad rights | `creators` + `references/creators.md` |
| retargeting | `references/audiences.md` |
| site not converting | audit `cro` checks + growth-playbook G1 |
| is this result good, why is it not working, compare with other brands | `references/evaluation.md`, then `references/reference-values.md` and `references/case-library.md` |
| something broke | `references/incidents.md` |
| markets, product lines, channels, team, roles, approvals | `references/units-and-approvals.md` |
| needs owner, get approval | `request_approval`, then `decide_request` by the owner or approver, then `change_check` with `approval_id` |
| new ads | `references/creative-testing.md` + `references/compliance.md` |

## Data shapes (rows inline to the extension, or CSV to the script)
- ad sets: `name,date,spend,results,revenue,impressions,clicks,frequency`
- creatives: `adset,ad,creator,angle,date,spend,results,revenue,impressions,clicks,frequency`
- orders: `order_id,created_at,customer,email,tags,status,total,units,utm_source,referrer_source,is_first_order`
- budget changes: `name,current_budget,new_budget,last_change_date,change_type`
- daily spend: `date,platform,spend`
- creators: `creator,handle,tier,deal,fee,product_cost,shipping_cost,post_date,views,views_75,ad_rights,rights_start,rights_end,in_ads`
- audit results: `id,status(pass|fail|na),evidence` (blank or missing = fail)

Pull live data with the agency's connectors (Meta Ads, Shopify, CRM) and pass it in. Confirm before any write to an ad account.

## Files
`references/`: growth-playbook, onboarding, operating-modes, rhythm, decision-rules, economics, measurement, audiences, creators, creative-testing, compliance, incidents, naming, connectors, roles, funnel-playbook, units-and-approvals, evaluation, reference-values, case-library, brand-config-template. `checks/hygiene.yaml`: 100+ checks. `examples/`: two fictional brands. `scripts/pmos.py`: the engine.
