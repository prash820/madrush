# Madrush

A growth and performance-marketing operating system for any brand, run by a solo founder, an agency or an enterprise team.

One YAML config file per brand. A Python engine makes every number and every decision: break-even, caps, what to scale, what to pause, what needs sign-off. No guessing, no model doing the arithmetic. It ships two ways:

- a Claude desktop extension (a local MCP server), and
- a skill (the method Claude follows: gates, the growth ladder, routines, reports).

## Why it exists

Marketing tools either show you dashboards and leave the judgement to you, or they make decisions you cannot see inside. Madrush does the opposite: every call is a plain function with a number behind it, and the rules that protect the money (break-even, the daily cap, change control) are fixed and testable. You can read exactly why it said scale, pause or wait.

## How it works

- **One brand file.** Economics, caps, audiences, growth stage and setup all live in one YAML file per brand.
- **One engine.** `source/bundle/server/pmos.py` computes break-even, caps, lights (scale / pause / hold per ad set), change control, pacing, the growth stage and the plan.
- **One server.** `source/bundle/server/main.py` is a hand-written JSON-RPC MCP server (stdio, or HTTP with `--http`). Python 3.8+, no third-party runtime dependency (PyYAML is vendored).
- **One method, three sizes.** The brand file decides whether a brand is run solo, by an agency, or by an enterprise team with units and roles. There is no mode switch.

## Layout

```
source/bundle/                extension source (source of truth for the engine and playbook)
  manifest.json               mcpb manifest, Python server
  server/main.py              MCP server: tools, resources, prompts
  server/pmos.py              the engine
  server/lib/yaml/            vendored PyYAML (MIT, see THIRD_PARTY.md)
  server/checks/              hygiene checks
  server/templates/           brand config template
  server/playbook/*.md        the method, served as pmos://playbook/<name>
  server/examples/            three fictional brands (DTC, lead-gen, enterprise)
source/skill/perf-marketing-os/  the skill (the method for Claude)
source/tests/                 engine tests and MCP end-to-end tests
source/AGENCY-SETUP.md        install guide
docs/DEVELOPMENT.md           how to work on the engine and server
scripts/                      build and optional add-on fetch
```

## Run the tests

```
pip install pyyaml mcp                 # tests only; the server itself needs nothing
PYTHONPATH=source/bundle/server/lib python3 source/tests/test_pmos.py
python3 source/tests/test_server.py    # needs the mcp package
```

## Build the extension

```
scripts/build.sh                       # runs tests, syncs the skill, packs the .mcpb into dist/
```

## Marketing skills add-on (optional)

Beyond ad buying (email, SMS, SEO, CRO, copy, content, social, launches, pricing), Madrush can serve a library of marketing playbooks through its `skills` and `skill` tools. That library is third-party and is **not** included here. To add it:

```
scripts/fetch-skills.sh
```

See [THIRD_PARTY.md](THIRD_PARTY.md). The engine's money decisions never depend on it.

## Licence

Source-available. Copyright (c) 2026 StoryClicks Inc. All rights reserved. See [LICENSE](LICENSE).
