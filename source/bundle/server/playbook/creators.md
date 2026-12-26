# Creator program and content bank

Creators give a small brand three things at once: content it cannot afford to produce, social proof that the brand is real, and videos that build retargeting audiences when run as ads.

## Seeding
- Start with nano (1k to 10k followers) and micro (10k to 100k) creators whose audience matches the buyer, in the brand's serviceable geography.
- Default deal: barter (product only). Pay a fee when the fit is strong or the format is proven; set a monthly cap.
- One-page agreement for every creator, even barter: deliverables, post date, disclosure label, ad usage rights (duration, platforms, partnership-ad permission), raw files, no edits that change meaning.
- Ask for raw footage. It becomes many ad cuts.

## Ad rights (non-negotiable)
- Never run a creator video in ads without written rights valid today. Expired rights = pause the ad (hygiene CRT-01, blocker).
- Record `rights_start` and `rights_end`. Renew or replace before expiry (`pmos.py creators` warns 7 days ahead).
- Partnership ads (running the ad from the creator's handle) need the creator's approval in the platform as well as the agreement.
- Footage the brand does not own (stock, reposts, a creator's old video) goes into `creative.no_rights`.

## Tracker: creators.csv
```
creator,handle,tier,deal,fee,product_cost,shipping_cost,post_date,views,views_75,ad_rights,rights_start,rights_end,in_ads
```
- `views_75`: people who watched at least 75% (from the creator's insights or, once run as an ad, from Ads Manager).
- `in_ads`: yes if any live ad uses this creator's content.

Run `pmos.py creators brands/<b>.yaml creators.csv --md`:
- cost per 1,000 views and cost per 75% viewer per creator
- rights status: active / expires in N days / expired / none
- BLOCKER when a live ad uses content without valid rights
- `rebook_first`: creators with the lowest cost per 75% viewer and live rights

## Content bank
One row per asset (creator or brand-made): asset id, source, angle, stage (prospecting / retargeting), format and ratio, rights expiry, where it ran, results. Lean brands make most brand assets with AI tools; check every product detail against real photos before use.

## Monthly loop
1. Rank creators by cost per 75% viewer.
2. Rebook the top ones; drop the bottom third.
3. Seed a new batch to replace them.
4. Move proven formats from barter to paid when the brand reaches G5.
