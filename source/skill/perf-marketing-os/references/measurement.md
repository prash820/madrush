# Measurement: which numbers to trust

## Counting rules (default, override per brand)
1. The store / CRM / app backend counts sales. The ad platform's number is a guide.
2. Count the unit the economics use (pairs, leads, bookings), not whatever the platform reports.
3. Skip test, internal and zero-value orders (list them in `exclusions`).
4. Skip orders that are not a main product sale. Set `exclusions.min_order_value` just under the cheapest main product, so an add-on order is not counted as a sale.
5. Judge on 7 days. One day is noise. Under 10 results a week, judge on 14.

## Reconciling ad platform vs source of truth
Run weekly, and before any SCALE or PAUSE if the last run is older than 7 days:
```
python scripts/pmos.py reconcile brands/<brand>.yaml orders.csv --platform-purchases <n> --spend <total ad spend> --md
```
orders.csv columns: `order_id, created_at, customer, email, tags, status, total, units, utm_source, referrer_source, is_first_order`.
The script applies the brand's exclusions itself, returns MER, and sets a tracking status:
- **broken**: platform claims more purchases than the store has clean orders.
- **degraded**: over half of orders have no UTM/referrer, platform vs UTM gap over tolerance, or checkout hides events.
- **ok**: within tolerance.
Write the status and date into `measurement.tracking_status` and `measurement.last_reconciled`. Lights read them (Gate 2).

What to check by hand:
- Platform purchases vs store orders in the same window and timezone.
- Store orders by referrer and UTM source. Many orders with no referrer means UTMs or redirects are breaking attribution.
- If the platform claims far more than the store shows: view-through attribution, duplicate events, or test orders counted.
- If the platform shows fewer: pixel missing on the thank-you page, checkout hosted on another domain, consent blocking, or no server-side events.

Report the gap as a number. Never pick the nicer one.

## Tracking audit checklist
Run on onboarding and whenever results jump with no reason.

**Pixel / tag**
- [ ] Pixel or tag on every page, firing once (no duplicates)
- [ ] Standard events fire: PageView, ViewContent, AddToCart, InitiateCheckout, Purchase (or Lead / CompleteRegistration / Schedule)
- [ ] Purchase value and currency passed and correct
- [ ] Server-side events (Conversions API) on, with event deduplication IDs
- [ ] Event match quality checked in the platform

**Checkout and forms**
- [ ] If checkout runs on a third-party flow (one-click checkouts, payment pages), confirm which steps still fire. Mark `hides_checkout_events: true` if they do not, and get abandoned-checkout data from the provider's own report.
- [ ] Thank-you page fires Purchase once, even on refresh

**Links**
- [ ] Every ad URL carries UTMs (source, medium, campaign, content)
- [ ] No redirect strips UTMs
- [ ] Domain verified with the ad platform

**Lead-gen extras**
- [ ] Leads land in the CRM with source and campaign
- [ ] Closed deals sent back as offline conversions

**Behaviour**
- [ ] Session recordings / heatmaps installed (e.g. Clarity). Note: Clarity's export API gives aggregates only; recordings need the dashboard or exported links.

## Exclusions in practice
Filter by customer name, tag, email domain or zero total before any sum. State in every report that exclusions were applied and how many orders were removed.
