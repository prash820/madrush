# Creative testing

Making ads is cheap now. The edge is knowing which ones to test and killing losers fast.

## Cadence
- Launch `creative.weekly_new_ads` (default 2) new ads every week. Retire the bottom 2.
- One idea per ad. If two things change, you learn nothing.

## Test structure
- Test the angle first (why buy), then the format (static, video, carousel), then the hook (first line / first second).
- Put new ads into the existing winning ad set or a dedicated testing ad set with equal budget per ad. Give each ad enough spend to reach the kill line before judging.
- Winner = lower cost per result over 7 days with at least 3 results. Under 3 results is not a winner yet.

## Angle bank (adapt per brand)
| Angle | What it says | Fits |
|---|---|---|
| Product truth | Close-up of the real material / outcome | Physical goods |
| Maker / founder | Who makes it and how | Craft, D2C, services |
| Proof | Reviews, before/after, numbers | All |
| Objection killer | Sizing, price per use, guarantee, delivery time | High-ticket |
| Comparison | Us vs the default choice | Category challengers |
| Aging / longevity | Day 1 vs month 12 | Durable goods |
| Unboxing / phone-shot UGC | Real customer view | D2C, apps |
| Offer | Bundle, limited run | BOFU retargeting |

## Brief template
```
Ad name: <BRAND>_<STAGE>_<ANGLE>_<FORMAT>_<v1>
Stage: TOFU / MOFU / BOFU
Angle: <one idea>
Hook (first 1s or first line): <...>
Proof shown: <what makes it believable>
CTA: <...>
Formats: 4:5 feed, 9:16 reels/stories
Claims check: every claim provable? Not in banned_claims? Y/N
Rights check: every asset owned or licensed? Not in no_rights? Y/N
Product accuracy: matches real product photos (logo placement, colour, details)? Y/N
Kill line: <from pmos.py econ>
```

## Hard checks before any ad goes live
1. **Claims.** No claim the brand cannot prove. Prefer modest, specific promises over big ones.
2. **Rights.** Never use assets in `creative.no_rights`. Ask about rights for any footage not made in-house.
3. **Accuracy.** AI-generated product images must match real product photos. Check logo placement, colour, stitching.
4. **Offer accuracy.** The ad's offer must match `offers.rules` exactly. "Included free" must say with what.
5. **Owner approval** for any new offer or price shown in an ad.

## Competitor research
Use the Meta Ad Library for active competitor ads in the brand's country (`ads_library_search` with targeted search terms). Use web search for global brand strategy. Note angles, not copy. Never copy a competitor's ad.

## Retargeting creatives
A warm pool must never see the video it already watched. Give it a different single angle from `creative.angles`, and rotate per pool (`audiences.md`). Formats that have worked for a single-product brand: one-product still with one line, material close-up, the product shown from every angle and section, creator clips with written rights.

## Graduate winners, iterate the concept
A creative that is proven to sell is the best brief you will get. When `ads` marks a creative GRADUATE, do not add budget to the whole ad set. Give the winner its own ad set and make 5 to 9 versions of the same concept (`decision-rules.md`, "Creatives inside an ad set"). Most of the upside is in variants of a proven concept, not in new concepts.
