# Third-party software

Madrush is our own work. It uses two third-party components, each kept under its own licence.

## PyYAML (vendored)

- Where: `source/bundle/server/lib/yaml/`
- Licence: MIT. Full text in `source/bundle/server/lib/yaml/LICENSE`.
- Why: the server reads and writes YAML brand files with no third-party runtime dependency, so a pure-Python copy of PyYAML is vendored. Its code is unchanged.

## Marketing Skills add-on (not included)

Madrush can serve a library of marketing playbooks (email, SMS, SEO, CRO, copy, content, social, launch, pricing and more) through its `skills` and `skill` tools. That library is **not part of this repository**. It is an optional add-on fetched from its original source.

- Source: https://github.com/coreyhaines31/marketingskills (Marketing Skills by Corey Haines)
- Licence: MIT.
- Pinned commit: `913b9028f33948979784d5fe012f604d42eb9b7c` (14 December 2026)

To add it, run `scripts/fetch-skills.sh`. It clones that commit, keeps its `LICENSE`, and copies each skill's `SKILL.md` and `references/*.md` into `source/bundle/server/library/marketingskills/`, unchanged. When served, the text is shown exactly as written, with a short note of ours above it and the engine keeping every money decision.

Left out of the add-on on purpose: the `aso`, `cold-email`, `directory-submissions`, `free-tools`, `marketing-council`, `onboarding`, `paywalls`, `prospecting`, `revops`, `reverse-engineer-marketing`, `sales-enablement` and `signup` skills, and the `evals`, `scripts` and `assets` folders inside each skill.

The engine's money decisions (break-even, caps, scale, pause, budget, target cost) never depend on this add-on.
