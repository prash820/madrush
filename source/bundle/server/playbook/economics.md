# Economics (v2)

Every brand has a **break-even cost per result**: the most you can pay in ads for one result and not lose money. Targets, lights, kill lines and break-even ROAS/MER all come from it. `pmos.py econ` computes it and lists every assumption it had to make. An assumption is a missing number; fill it.

## ecommerce: contribution per order
```
customer pays    = list price × (1 − average discount)
net revenue      = customer pays / (1 + tax)               if tax is inside the price
RTO share        = COD share × RTO rate                     (never delivered)
kept share       = (1 − RTO share) × (1 − return rate)     (stays sold)

contribution = net revenue × kept share
             − unit cost × (kept share + not-kept × write-off rate)
             − shipping per order (if not inside unit cost)
             − customer pays × gateway fee × (1 − COD share)
             − COD share × COD fee
             − RTO share × RTO cost
             − delivered × return rate × return cost
```
Break-even CPA = contribution (per order, or per unit if `count_unit: units`).
Break-even ROAS = customer pays / break-even CPA. Break-even MER is the same number at account level.

**Why this matters in India:** with 40% COD and 20% RTO, 8% of orders never pay but still cost two-way shipping. In the example brand (`examples/example-dtc.yaml`) that cuts break-even from ₹1,614 to ₹1,454 per order, about 10%. Ignore RTO and you scale losing ads.

### First order vs LTV
- `payback_basis: first_order` (default, safe): ads must pay back on the first order.
- `payback_basis: ltv`: break-even × (1 + repeat orders in the window). Only if the owner can fund the wait and the repeat rate comes from real cohort data. `econ` shows both numbers.

### Cancelled orders

A paid order that is cancelled before it ships brings no money, but the ad platform has already counted it as a sale.
Set `economics.ecommerce.cancel_rate` to the share of placed orders that get cancelled. Break-even falls by that share.
`reconcile` counts cancelled orders and warns when the share is more than 5 points above the rate in the brand file.
Ask the owner why orders are cancelled before any scale call.

### One break-even per product

`econ` also returns `by_product`: the break-even and lines for one order of each product. A pack and a single item are
not the same. Send a `product` column to `lights` and each campaign is judged on what it sells. To see what a new pack
price would allow, add the pack as a product and read its line.

## Other models
| Model | Break-even per result |
|---|---|
| lead_gen | value per customer × lead-to-customer rate; per qualified lead = that / qualified rate |
| app | gross profit per install over the payback window |
| local_service | value per booking × enquiry-to-booking rate |
| subscription | monthly gross profit × expected months × trial-to-paid rate |

Lead-gen with long sales cycles: cost per lead is a leading signal. Confirm monthly with closed deals (offline conversions).

## The scoreboard: MER first, platform ROAS second
- **MER** = clean store revenue / total ad spend (all platforms). It cannot be gamed by attribution.
- **New-customer MER** = first-order revenue / ad spend. The honest measure of acquisition.
- **Platform ROAS** is useful for ranking ad sets inside one platform, not for deciding whether marketing makes money.
`pmos.py reconcile --spend X` returns MER and its verdict against break-even.

## Lights (cost per result)
| Line | Default |
|---|---|
| Scale at or below | `target_cpa`, or break-even × (1 − target margin) |
| Keep at or below | break-even |
| Hold at or below | break-even × 1.5 |
| Pause, zero results | break-even × −ln(1 − pause confidence) ≈ 1.9× |
| Pause, inconclusive | break-even × 3 |
The statistical rules on top of these lines are in `decision-rules.md`.

## Spend cap
```
total daily budgets = hard cap / (1 + worst platform overspend), rounded down to 50
```
Meta can go up to 75% over a daily budget on a day; Google up to 2×.

## Monthly true profit
```
true profit = Σ contribution of clean orders − ad spend − fixed marketing costs (tools, agency, creative, salaries)
```

## Refresh rule
Update unit cost, fees, discount, return and RTO rates from last month's actuals on the first working day of every month. Hygiene check DAT-03 tracks this.
