# Growth playbook: the ladder from zero to scale

Performance marketing is the last step, not the first. Ads multiply whatever already exists: a clear proposition, proof that the brand is real, an audience that has seen it, and a site that converts. When one of these is missing, ads burn money and everyone blames the ads.

This playbook comes from building an AI-first, capital-light D2C footwear brand from launch to profitable retargeting, and it is written so any brand, founder or agency can follow it.

## The core lesson
A good product does not sell itself online. When ads, content and creators are all running and nothing converts, check the site before the ads. Meta's algorithm does most of the ad work; most brands run ads in much the same way. The gap is usually the page the click lands on, down to the size of the text on the buy button. Fix conversion first, then spend.

## Two kinds of brand, one ladder
| | Capital-light (lean) | Capital-rich (funded) |
|---|---|---|
| Content | AI-first, founder-made, creator barter | Production house, studio shoots, paid creators |
| First spend | Site, propositions, seeding | Content and launch reach |
| Risk | Too little proof, spread too thin | Big reach with no conversion system; vanity metrics |
| Rule | Split small money by stage, never all in one place | Same gates apply: reach without conversion does not last |

Big content budgets buy attention. They do not replace the conversion system. Both kinds climb the same ladder; funded brands climb faster, not differently.

## The ladder
Run `pmos.py stage brands/<b>.yaml --md` to see where a brand is. A stage is done only when its exit criteria are met with numbers. The owner can place a brand higher (`stage_override`), but the engine keeps showing what the facts prove, and holds conversion spend to a test until the foundation is proven.

### G1 Foundation: make the product sellable online
**Do**
- Write 3 or more single-line propositions with proof (see "Angles" below).
- Fill the economics; pass Gate 0. Know your break-even cost per sale.
- Run the CRO audit on a phone (`cro` checks). Fix every blocker. Get 5 people outside the team to try to buy on their phone.
- Make sure the purchase (or lead) event fires once.
**Exit:** CRO + site score ≥ 80 with no open blockers · tracking ok or degraded · 3+ angles.
**Do not:** run conversion ads at scale. Reach and audience-building content is fine.

### G2 Proof: show the brand is real
**Do**
- Seed product to nano and micro creators on barter. Pay a few when the fit is strong. Get ad rights in writing on every post (`references/creators.md`).
- Post brand content weekly. Lean brands: AI-generated, founder-made. Check every AI image against the real product.
- Log every asset in the content bank with angle, rights and expiry.
- Collect photo reviews from first buyers and seeded creators.
**Exit:** 12+ assets with active ad rights · 10+ creator posts · 10+ reviews.

### G3 Audience: build people who have seen you
**Do**
- Run the best creator and brand videos as ads on a cheap video-view or engagement objective to cold audiences in your serviceable geography.
- Build warm pools: 75% video viewers, page and Instagram engagers, site visitors, add-to-cart non-buyers (`references/audiences.md`).
**Exit:** warm pool of 10,000+ people.
**Why:** cold conversion ads for an unknown brand are expensive. Video views are cheap, and people who watched most of a creator video are the best retargeting audience a small brand can have.

### G4 Convert: retarget with sharp angles
**Do**
- Most paid budget goes to retargeting the warm pools with conversion ads.
- Never show a pool the video it already watched. Show a different, single angle: "We make only one sneaker", "Leather inside and out", a full look at every side of the product.
- One angle per creative. Too much information does not sell; too little does not either. One clear line does.
- Run `pmos.py lights` daily and `reconcile` weekly. Keep a small prospecting conversion test.
**Exit:** retargeting MER at or above break-even over 14 days · 30+ orders in 30 days.

### G5 Scale: widen the top
**Do**
- Move budget into prospecting conversion campaigns in 20% steps while blended MER stays above break-even.
- Rebook the creators with the lowest cost per 75% viewer; move proven formats from barter to paid.
- Refresh angles monthly. Add retention: repeat purchase, referrals, win-back.
**Health:** prospecting MER at or above break-even while scaling.

## Budget by stage
`pmos.py plan` splits the monthly marketing budget (content, creators, ads, tools, site work) by stage and capital tier, and caps paid at the daily cap. Defaults (percent):

| Bucket | G1 | G2 | G3 | G4 | G5 |
|---|---|---|---|---|---|
| Site / CRO | 35 | 5 | | | |
| Content | 20 | 20 | 15 | 15 | 15 |
| Creators (product + fees) | 25 | 35 | 25 | 15 | 15 |
| Paid: audience building | | 20 | 35 | 15 | 5 |
| Paid: retargeting | | | 10 | 35 | 15 |
| Paid: prospecting conversion | | | | 10 | 40 |
| Tools | 10 | 10 | 5 | 5 | 5 |
| Reserve | 10 | 10 | 10 | 5 | 5 |

Growth and funded tiers move 5 to 10 points into produced content. Override per brand in `growth.budget_split`. If the foundation (G1) is not proven, retargeting and prospecting are held to a 5% test; the held money goes to site work first.

Worked example: a lean brand with about $1,000 a month cannot put it all into ads, creators or content. At G2 that is roughly $200 content, $350 creators, $200 audience ads, $100 tools, $50 site, $100 reserve.

## Angles: single-line propositions
An angle is one sentence a stranger understands in a second, backed by a fact.
- Uniqueness: "We make only one sneaker."
- Material truth: "Leather inside and out."
- Origin: "Leather from the Netherlands, lined with Indian leather."
- Value: "What [the price] gets you."
- Longevity: "One pair for at least 5 years."
- Show, don't claim: the product from every angle and every section.

Store them in `creative.angles` with proof and where they work best. Every angle passes the claims check in `compliance.md`.

## The repeatable pattern (any brand)
1. Product truth → 3+ angles with proof.
2. Site that converts on a phone → CRO gate.
3. Creators seeded on barter → content bank with ad rights + social proof.
4. Creator videos as cheap reach ads → warm pools of 75% viewers.
5. Retarget pools with a different single angle → sales.
6. Scale prospecting while MER holds → add retention.

When results stall, go back down the ladder to the first unmet exit criterion. That is the problem to fix.
