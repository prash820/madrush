# Naming and UTM standard

Names are data. A consistent name lets the engine and any report group by stage, audience and angle without guessing.

## Campaign
`<BRAND>_<STAGE>_<GOAL>_<GEO>_<YYMM>`
e.g. `ACME_TOFU_PURCH_IN-METRO_2612`

- STAGE: TOFU | MOFU | BOFU | TEST
- GOAL: PURCH | LEAD | INSTALL | ATC | TRAFFIC | VIEWS

## Ad set
`<AUDIENCE>_<GENDER/SEGMENT>_<PLACEMENT>_<OPT>`
e.g. `BROAD_MEN_ADV+_PURCH`, `RT-30D-VISIT_ALL_FEED_PURCH`

## Ad
`<ANGLE>_<FORMAT>_<HOOK>_v<N>`
e.g. `LEATHER-SOFTENS_VID9x16_CLOSEUP_v2`

- FORMAT: IMG4x5 | VID9x16 | VID4x5 | CAR | COLL
- Never reuse a name for a different creative. Bump the version.

## UTM parameters (on every ad)
```
utm_source={{site_source_name}}
utm_medium=paid_social
utm_campaign={{campaign.name}}
utm_content={{ad.name}}
utm_term={{adset.name}}
```
Google Ads: auto-tagging on, plus `utm_source=google&utm_medium=cpc`.
Email: `utm_source=<platform>&utm_medium=email&utm_campaign=<flow-or-campaign>`.
WhatsApp: `utm_source=whatsapp&utm_medium=<broadcast|flow>`.

## Files and exports
`<brand>_<what>_<YYYY-MM-DD>.csv`, e.g. `acme_adsets-daily_2026-12-08.csv`.
