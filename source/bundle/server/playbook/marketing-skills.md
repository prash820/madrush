# Marketing skills

Madrush started with ad money: break-even, scale, pause, budget. The skills library adds the rest of marketing.
It is a set of 41 playbooks that Claude loads when the work needs one.

## How to use it

1. Call `skills` to see the list. Pass `group` or `search` to narrow it.
2. Call `skill` with a name. The answer is the playbook, and the names of its reference files.
3. Call `skill` again with `file` to load a reference file the playbook points to.
4. Follow the playbook with the brand file and the connectors in the chat.

No brand file is needed to load a skill. It works on every link, also one that stores nothing.

## What is in it

| Group | Skills |
|---|---|
| Paid ads and measurement (`paid`) | ads, ad-creative, ab-testing, attribution, conversion-tracking, analytics |
| Site, offer and price (`site`) | cro, popups, offers, pricing |
| Search and AI search (`seo`) | seo-audit, ai-seo, schema, site-architecture, programmatic-seo, link-building |
| Copy, content and social (`content`) | copywriting, copy-editing, content-strategy, social, video, image |
| Email, SMS and keeping customers (`retention`) | emails, sms, referrals, churn-prevention, community-marketing |
| Creators, partners and press (`reach`) | influencer-marketing, co-marketing, public-relations, events, lead-magnets |
| Plan, research and launch (`strategy`) | marketing-plan, marketing-ideas, marketing-psychology, marketing-loops, product-marketing, customer-research, competitors, competitor-profiling, launch |

## The rules on top

1. **Ad money stays with the engine.** Scale, pause, budget, break-even and target cost come from `econ`, `lights`,
   `ads` and `change_check`. The `ads` skill in the library is good for structure, platforms and creative. It does not
   make the money call. If a skill and the engine disagree, the engine wins, and Claude says so.
2. **The brand file is the context.** Where a playbook asks for a product marketing context file, use the brand file
   and the project's files.
3. **Read through connectors.** A playbook may name a script or a tool list. Those are not here. Data comes through
   the connectors in the chat.
4. **Ask first.** Nothing is sent, published or changed in an account without the person's yes.

## Where the text comes from

The playbooks are Marketing Skills by Corey Haines, MIT licence, served as written. The licence, the source commit and
the list of what was left out are in `library/marketingskills/NOTICE.md`. Our rules sit in a short note above each
playbook. They are never mixed into the text.

## What we count

When a skill loads, the usage line holds the skill's name. It holds nothing about the brand or the request. This tells
us which parts of marketing people use, so we know what to build next.
