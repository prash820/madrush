# Operating modes: solo founder, agency, enterprise

Same engine, same gates, three ways of running it. There is nothing to switch on. The engine reads how the brand is run from the brand file, and `validate` reports it as `run_as`.

| Run as | The brand file has | Approvals | Structure |
|---|---|---|---|
| Solo | One person as owner and marketer | Recorded, approved on the spot | One brand, one cap |
| Agency | An owner and a different marketer | Wait for the owner | One file per client |
| Enterprise | Units, or a named team | Wait for an owner or approver of that unit | Markets, product lines or channels inside a brand |

`units-and-approvals` has the detail on units, roles and requests.

## Solo founder (self-serve)
For a founder running their own brand with little money and no team.

**Weekly time:** about 2 hours plus 10 minutes a day.

**Guided path**
1. Onboard: answer the intake questions; Claude fills the config and runs `validate`, `econ`, `stage`.
2. Follow the next actions for the current stage. Nothing else.
3. Daily (10 min): `lights` + `pacing` once ads run; check the daily hygiene items.
4. Weekly (90 min): `reconcile`, `creators`, refresh `growth.facts`, `stage`. Ship 2 new creatives.
5. Monthly (30 min): refresh economics, `audit`, `plan` for next month.

**Roles:** the founder is owner and marketer. Claude pulls data, runs the engine, drafts creatives, briefs and pages. Owner-only actions (offers, price, site publish, budget above cap) still get written down before they are done, so the log stays honest.

**Defaults:** `capital_tier: lean`, barter-first creators, AI-first content.

## Agency (managed service)
For a team running the system for many brands.

**Per client**
- One config file per brand in `brands/`. No shared numbers between clients.
- `people.owner` is the client's decision maker; `people.marketer` is the agency lead.
- Approval matrix agreed at kickoff and written in `approvals`.

**Portfolio**
- `pmos.py portfolio brands/*.yaml --md` daily: which brands fail Gate 0, need a reconcile, or sit at a stage the facts do not prove.
- Weekly: every brand gets the weekly report; any brand with an open blocker gets a fix owner and date.

**Onboarding SOP (2 weeks)**
| Day | Output |
|---|---|
| 1 | Kickoff, intake, access granted (ACC checks) |
| 2 to 3 | Config passes Gate 0; econ signed off by client |
| 3 to 5 | Full hygiene audit with evidence; blockers assigned |
| 5 | Reconcile; tracking status set |
| 6 to 7 | Stage diagnosis; 30-day plan from `plan`; client approves budget split |
| 8 to 14 | First creatives, creator seeding, first weekly report |

**Client report (monthly):** MER vs break-even, stage and exit criteria, hygiene grade with trend, creator and content-bank status, what we will do next month and what we need from the client.

**SLAs to agree:** incident response (P1 within 1 hour in working hours), approval turnaround (1 working day), report day.

## Enterprise (a team on one brand)
For a brand large enough to have several markets, product lines or channels, and several people with different jobs.

**Per brand**
- One brand file with `units`. Each unit has its own cap, economics where they differ, ad account and tracking status.
- `people.team` names who may change what, and who approves in which unit.
- The workspace is a shared folder. Each person sets their name in the extension settings.

**Daily:** each marketer runs `lights` and `pacing` for their own units. `list_brands` shows every unit, and the brand is as healthy as its weakest unit.

**Changes:** anything owner-only goes through `request_approval`. The person who asked cannot approve it.

**What is on record:** every config change, decision, request and approval, with the name and the time.

## Choosing
If one person owns the money and runs the ads: solo. If anyone runs it on someone else's money: agency, because approvals and reports protect both sides. If the brand has parts with different numbers or different owners: add units and a team. A brand can grow from one to the next by adding lines to its file. Nothing is migrated.
