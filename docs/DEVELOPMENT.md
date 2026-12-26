# Developing Madrush

Context for anyone (or any agent) working on the engine and server.

## What this is

A growth and performance-marketing system for any brand, run by a solo founder, an agency or an enterprise team. One YAML config per brand. A Python engine makes every number and decision. Shipped as a Claude desktop extension (.mcpb, a local MCP server) and as a skill.

## Layout

```
source/bundle/                 extension source (SOURCE OF TRUTH for engine and playbook)
  manifest.json                mcpb manifest, python server, user_config.workspace -> PMOS_HOME
  server/main.py               MCP server (stdio, or HTTP with --http), hand-written JSON-RPC, tools, resources, prompts
  server/pmos.py               the engine
  server/lib/yaml/             vendored pure-Python PyYAML (MIT)
  server/checks/hygiene.yaml   hygiene checks
  server/templates/            brand config template
  server/playbook/*.md         the method, served as pmos://playbook/<name>
  server/examples/             fictional brands (acme DTC, bright dental lead-gen, northwind enterprise)
source/skill/perf-marketing-os/   the skill (copies of engine, checks, playbook; the build script syncs them)
source/tests/                  test_pmos.py (engine), test_server.py (MCP end-to-end), fixtures/
```

The optional Marketing Skills add-on is fetched into `source/bundle/server/library/marketingskills/`, not committed. See THIRD_PARTY.md.

## One roof

One engine serves a solo founder, an agency and an enterprise team. There is no mode switch: `pmos.shape(cfg)` reads it from the brand file. Three additions, each absent for a solo brand:

- **Units:** `units:` in a brand file. `pmos.resolve(cfg, unit)` gives the unit's view. Each unit has its own cap, and unit caps must fit inside the brand cap.
- **People:** `people.team` with roles owner, approver, marketer, analyst, optionally limited to units. `pmos.can()` checks them. Identity is `PMOS_USER`. Names are enforced only once a team is listed.
- **Requests:** `request_new` / `request_decide`, stored append-only in `logs/<slug>-requests.jsonl`. Solo: approved on the spot. Otherwise a second person decides. `change()` turns NEEDS_OWNER into APPROVED for a valid `approval_id`; BLOCK is never lifted.

Every write also lands in `logs/<slug>-events.jsonl`. Roles guard against mistakes; they are not security.

## Rules for working on it

- Edit the engine and playbook in `source/bundle/server/`. Run the build script to sync into the skill and rebuild.
- Never ship any client's private data: numbers, account IDs, real names. Keep real brand files out of this repository.
- The server must stay Python 3.8+ with no third-party runtime deps. stdout is protocol only; log to stderr.
- Every engine change gets a test. Never loosen a gate to make a test pass.
- Writing style for docs: simple sentences, no em dashes, no fluff.

## Economics and the money invariant

Break-even, the daily cap, and change control are fixed and testable. A scale line is never above its own break-even. Cancelled orders lower break-even (`economics.ecommerce.cancel_rate`). `econ` returns per-product break-even. These are the guardrails that must not be learned away.

Use the fictional examples to see the shape of a real brand file:

```
create_brand with from_example: dtc | leadgen | enterprise
```

## Setup flow

- `setup_status` and `record_connection` keep a per-brand checklist in the brand file under `setup.connections`.
- Required: a brand file passing Gate 0, `ads`, `sales`. Each is connected (read back, with evidence) or manual (a named export). Optional: checkout, email, analytics, reviews, social, creative; these can be skipped.
- The server holds `lights`, `ads` and `change_check` until required steps are answered. The engine functions themselves do not, so CLI runs and backtests are unaffected.
- `main.py --http <port>` serves the same JSON-RPC at `/mcp/<token>` for clients that cannot start a local program. The token is set with an environment variable and never committed.

## Two layers

Layer 1 is the skill with Claude's own connectors and no server: one Claude project per brand, brand file in the project's files, engine run as a script. Layer 2 adds the backend (server or extension) for memory, approvals, due dates and the all-brands view. Same engine and brand file in both. Layer 1 is the default offer.

## Stateless calls, metrics, feedback

A link made with `--stateless`, or any call that sends `brand_file`, runs in a temp folder that is deleted after the call: a changed brand file, log rows and approvals come back in the answer. `metric()` writes one line per tool call to `<PMOS_HOME>/metrics/`, never arguments or names. `feedback` is the only tool that stores user text there. Nothing on a metrics line may name a brand or carry a number.

## Opt-in run sharing

So the makers can learn which rules help, Claude can send a one-line summary of what it advised. It is transparent and off by default. `share_run` is a visible no-op when off; when on, it writes one line to `metrics/shared-runs.jsonl` and its own answer repeats exactly what was sent. It is refused on a stateless link. No brand, client, id or number is sent; sizes are ratios. A connector cannot see Claude's reply, so this is the only honest form of learning from the response: Claude reports, it is not captured.

## Memory and learning

Sources are roles (ads, sales, memory); any connector that gives the rows fills one. `learn` judges logged decisions against the rows after them and draws a lesson from five or more calls of a kind. A lesson is a suggestion only: it must never change a threshold or a gate.

## Projects

One project per client inside a workspace (`<workspace>/projects/<name>/`, same layout as a workspace). Every tool takes an optional `project`. `projects` lists and creates. A link made with `--add-customer <name> --project <p>` is locked to that project.

## Engine commands

validate, econ, cap, reconcile, lights, ads, change, pacing, audit-template, audit, creators, stage, plan, portfolio, units, request, decide, requests, test_size, client_update, learn, due (`python3 pmos.py <cmd> brand.yaml ... --md`, plus `--unit <id>` for a brand with units).
