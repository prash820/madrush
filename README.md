<p align="center">
  <a href="assets/demo.mp4"><img src="assets/demo.gif" alt="MADRUSH — give it a brand, it runs the marketing" width="880"></a>
</p>
<p align="center"><sub>↑ a loop. <a href="assets/demo.mp4">Crisp MP4</a> · <a href="assets/banner.svg">static banner</a></sub></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.8+-0B0B0C?style=flat-square" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/interface-MCP_·_skill-0B0B0C?style=flat-square" alt="MCP and skill">
  <img src="https://img.shields.io/badge/runtime_deps-none-0B0B0C?style=flat-square" alt="No runtime dependencies">
  <img src="https://img.shields.io/badge/licence-source--available-FFE600?style=flat-square&labelColor=0B0B0C" alt="Source-available">
</p>

<p align="center"><b>A growth and performance-marketing operating system for any brand.</b><br>
One YAML config per brand. A Python engine behind every number and every decision.</p>

---

## The idea

Marketing tools either hand you a dashboard and leave the judgement to you, or they decide things you cannot see inside. Madrush does neither. Every call is a plain function with a number behind it, and the rules that protect the money (break-even, the daily cap, change control) are fixed and testable. You can read exactly why it said **scale**, **pause** or **wait**.

It ships two ways:

- a **Claude desktop extension** — a local MCP server that does every calculation on your machine, and
- a **skill** — the method Claude follows: the gates, the growth ladder, the routines, the reports.

<p align="center"><img src="assets/fig-flow.svg" alt="How it works: one brand file in, decisions out — brand.yaml, econ, lights, approvals, log" width="880"></p>

## What it does

| | |
|---|---|
| **One brand file** | Economics, caps, audiences, growth stage and setup live in one YAML file per brand. |
| **Break-even, honestly** | Per-product break-even, cancelled orders folded in. A scale line is never above its own break-even. |
| **Lights** | Scale / pause / hold per ad set, with the store (not the ad platform) counting sales. |
| **Change control** | A raise above 20%, a second change inside 72 hours, or going over the cap is blocked or sent for sign-off. |
| **One method, three sizes** | The brand file decides: solo founder, agency, or enterprise team with units and roles. No mode switch. |

<p align="center"><img src="assets/fig-lights.svg" alt="The five lights: scale and keep are go, hold and wait are watch, pause is stop" width="880"></p>

## The growth ladder

You climb it, you do not leap. Each stage has a gate the brand clears before the next one opens, so no budget goes into scale before the proof and the audience are there.

<p align="center"><img src="assets/fig-ladder.svg" alt="The growth ladder: Foundation, Proof, Audience, Convert, Scale, each with its own gate" width="880"></p>

## Layout

```
source/bundle/                extension source (source of truth for the engine and playbook)
  server/main.py              MCP server: tools, resources, prompts (stdio, or HTTP with --http)
  server/pmos.py              the engine
  server/lib/yaml/            vendored PyYAML (MIT, see THIRD_PARTY.md)
  server/checks/              hygiene checks
  server/templates/           brand config template
  server/playbook/*.md        the method, served as pmos://playbook/<name>
  server/examples/            three fictional brands (DTC, lead-gen, enterprise)
source/skill/perf-marketing-os/  the skill (the method for Claude)
source/tests/                 engine tests and MCP end-to-end tests
docs/DEVELOPMENT.md           how to work on the engine and server
scripts/                      build and the optional add-on fetch
```

## Quick start

```bash
# Run the tests
pip install pyyaml mcp                 # tests only; the server itself needs nothing
PYTHONPATH=source/bundle/server/lib python3 source/tests/test_pmos.py
python3 source/tests/test_server.py

# Build the extension (.mcpb) into dist/
scripts/build.sh
```

Then see **[source/AGENCY-SETUP.md](source/AGENCY-SETUP.md)** to install it in the Claude desktop app and onboard a first brand.

<details>
<summary><b>Marketing skills add-on (optional)</b></summary>

<br>

Beyond ad buying (email, SMS, SEO, CRO, copy, content, social, launches, pricing) Madrush can serve a library of marketing playbooks through its `skills` and `skill` tools. That library is third-party (MIT, [Corey Haines](https://github.com/coreyhaines31/marketingskills)) and is **not** committed here. Add it with:

```bash
scripts/fetch-skills.sh
```

The engine's money decisions never depend on it. See **[THIRD_PARTY.md](THIRD_PARTY.md)**.

</details>

## Licence

Source-available. Copyright &copy; 2026 StoryClicks Inc. All rights reserved. See **[LICENSE](LICENSE)**.

<p align="center"><sub>Ink · Rush · Paper — black, grey, and one yellow block.</sub></p>
