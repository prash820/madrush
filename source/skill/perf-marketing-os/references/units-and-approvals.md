# Units, people and approvals

One system runs a solo founder, an agency and an enterprise team. There is no mode to pick. The brand file says how the brand is run, and the engine reads it. Three things can be added to a brand file. A brand that adds none of them works exactly as before.

| Added to the brand file | What it gives | Who needs it |
|---|---|---|
| Nothing | One brand, one cap, one person | Solo founder |
| A second person (`people.marketer`) | Owner-only actions wait for the owner | Agency |
| `units` | Markets, product lines or channels with their own numbers | Enterprise |
| `people.team` | Named roles, limited to units | Enterprise |

`validate` reports the result as `run_as`: solo, agency or enterprise.

## Units
A unit is one slice of a brand that needs its own numbers: a market, a product line or a channel.

A unit inherits everything from the brand. It overrides only what differs.

```yaml
guardrails: { daily_cap: 100000 }        # the brand ceiling
units:
  - id: india-meta
    name: India · Meta
    market: IN
    channel: meta
    guardrails: { daily_cap: 60000 }     # this unit's own ceiling
  - id: eu-meta
    name: Europe · Meta
    brand: { currency: EUR }
    economics: { tax_rate: 0.19, ecommerce: { products: [...] } }
    guardrails: { daily_cap: 700 }
```

Rules the engine enforces:
- Every unit sets its own `guardrails.daily_cap`.
- Unit caps in the brand's currency cannot add up to more than the brand cap.
- A unit in another currency is left out of that sum, with a warning to check it by hand.
- A broken unit blocks only itself. The other units keep working.
- Tracking status is kept per unit. A reconcile on one unit says nothing about the others.
- `lights`, `ads`, `change_check`, `reconcile`, `plan` and `request_approval` need the unit named. `econ`, `validate` and `pacing` also work on the whole brand.

Set a unit field with `update_brand` and the unit's id: `units.india-meta.guardrails.daily_cap`. A new id creates the unit.

When to split into units: when two parts of the brand have different prices, costs, currencies, caps, ad accounts or owners. Do not split for reporting only.

## People
```yaml
people:
  owner: Maya Rao
  marketer: Arjun Shah
  team:
    - { name: Arjun Shah, role: marketer }
    - { name: Lena Fischer, role: approver, units: [eu-meta] }
    - { name: Nia Okafor, role: analyst }
```

| Role | Reads | Changes | Approves |
|---|---|---|---|
| owner | yes | yes | yes, every unit |
| approver | yes | yes | yes, own units |
| marketer | yes | yes, own units | no |
| analyst | yes | no | no |

A person with no `units` listed covers every unit.

Names are only checked once a brand lists a team. Each person sets their name once, in the extension settings. It is written on every change, request and approval.

## Approvals
Anything in `approvals.owner_must_approve` goes through a request: an offer, a price, a site publish, a budget above the cap budget.

1. `change_check` marks the change NEEDS_OWNER.
2. `request_approval` records who asked, for what, and the most it covers.
3. An owner or approver decides with `decide_request`.
4. `change_check` with the request id as `approval_id` now returns APPROVED.

How the same flow fits each size:

| Run as | What happens at step 2 |
|---|---|
| Solo | Approved on the spot, and still recorded. One person owns the money |
| Agency | Waits for the owner. The person who asked cannot approve |
| Enterprise | Waits for an owner or an approver of that unit. The person who asked cannot approve |

Limits on an approval:
- It covers one item, in one unit, up to one amount.
- It expires after `approvals.request_valid_days` (default 7).
- It never lifts a BLOCK. A raise above 20% or a second change within 72 hours stays blocked, because those rules protect learning, not money.

To require a second person on a solo brand, set `approvals.self_approval: false` and name a second person. To let owners approve their own requests on a team, set it to `true`.

## Working as a team on one workspace
Choose a shared folder as the workspace: Google Drive, Dropbox, OneDrive or SharePoint. Everyone installs the extension, points it at that folder and sets their own name.

What is kept, per brand:
- `brands/<brand>.yaml`, with every earlier version in `brands/.history/`.
- `logs/<brand>-decisions.csv`: the decision log.
- `logs/<brand>-requests.jsonl`: every request and decision. Lines are only added, never changed.
- `logs/<brand>-events.jsonl`: who did what and when.

## What this is not
- **It is not access control.** Roles stop mistakes between colleagues. Anyone who can edit the files can get around them. Use the shared folder's own permissions to decide who can open a client's files.
- **It is not live.** Two people editing the same brand file in the same minute can overwrite each other. The earlier version is in `.history`.
- **It does not message anyone.** The approver sees a pending request when they ask Claude for it.
