# Audience ladder and retargeting

## Warm pools (build in G3, use in G4)
| Pool | Definition (Meta custom audience) | Window | Use |
|---|---|---|---|
| VV75 | People who watched at least 75% of the brand's or creators' ad videos | up to 365 days | Main retargeting pool |
| Engagers | Instagram account and Facebook page engagers | 365 days | Retargeting |
| Visitors | Website visitors | 30 and 180 days | Retargeting |
| Cart | Added to cart or started checkout, did not buy | 30 days | Bottom retargeting, offer or proof |
| Buyers | Purchasers / customer list | 180 to 365 days | Exclude from prospecting; cross-sell, referral |

Meta's video audiences use fixed watch thresholds (3 seconds, ThruPlay, 25%, 50%, 75%, 95%). "Watched 70%" maps to the 75% audience. Check the current options in Ads Manager when building.

Warm pool size (for `growth.facts.warm_pool_size`) = VV75 + engagers + visitors, minus obvious overlap. Log it weekly.

## Building pools cheaply
- Run the best creator videos on a video-view or ThruPlay objective to broad audiences in the serviceable geography.
- Judge these ads on cost per 75% viewer, not sales.
- Keep running brand content organically; engagers join the pool for free.

## Retargeting rules
1. **Never repeat the video.** A pool that watched creator video A gets a different single angle, not video A again.
2. **One angle per ad.** Rotate angles so each person sees a new reason over time: uniqueness, material, origin, value, every-angle product look, reviews.
3. **Sequence by depth.** VV75 and engagers get proposition and product-truth angles; visitors get proof and objection killers (size, delivery, returns); cart abandoners get reassurance and the bundle.
4. **Frequency cap.** Above 3 on a pool, add a new angle; do not raise budget.
5. **Exclude buyers** from prospecting and from cart retargeting.
6. **Stop when a pool stops converting.** If cost per sale on a pool stays above break-even for 7 days with fresh angles, the pool is exhausted; feed it from G3 again.

## Map pools to ad sets
Name ad sets by pool (`naming.md`), e.g. `RT-VV75-365_ALL_FEED_PURCH`. Keep a small table in the brand's notes: pool → angles shown → angle next.
