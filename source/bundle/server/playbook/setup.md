# Setup

Setup runs once per brand, right after install, and again when a source changes. It is a checklist kept in the brand file. `setup_status` shows it. `record_connection` fills it.

## What is required and what is optional

| Step | Needed | What it gives |
|---|---|---|
| `brand_file` | Required | The owner's numbers. Done when `validate` passes. |
| `ads` | Required | One ad platform: Meta, Google or another. Spend, results, budgets. |
| `sales` | Required | The store or CRM that counts sales. This is the truth, not the ad platform. |
| `checkout` | Optional | Paid, failed and COD orders when checkout runs outside the store. |
| `email` | Optional | Email, WhatsApp or CRM messaging. Owned revenue, repeat buyers. |
| `analytics` | Optional | Sessions and funnel steps. |
| `reviews` | Optional | Proof for creative angles. |
| `social` | Optional | Organic content and video viewers. |
| `creative` | Optional | Tools that make the weekly new ads. |

A required step has two valid answers:

- **connected**: the source was read back through its connector.
- **manual**: there is no connector. The user exports by hand. Record where the export comes from and who pulls it.

A required step cannot be skipped. Until `ads` and `sales` are answered and Gate 0 passes, `lights`, `ads` and `change_check` refuse to run. Everything else still works, so a new user can fill the brand file and see `econ` first.

An optional step can be connected, manual, or skipped. Offer each one once. A skipped step can be recorded again later.

## The order

1. `setup_status` with no slug. It shows the workspace folder, the user's name and the brands.
2. No brand yet: ask the brand name, what it sells and the business model. `create_brand`.
3. `setup_status` with the slug. Work on the step it names as next.
4. `brand_file`: collect the numbers (`onboarding.md`, step 2). `update_brand` until `validate` passes. This can run alongside the connections.
5. `ads`, then `sales`. Then the optional steps.
6. Show `setup_status` one last time. Then carry on with `onboarding.md`.

## Numbers still missing

`missing_inputs` turns every empty number into a question with options. Required ones come first.

- **From the store:** discount, return rate, COD share, internal orders. Work the value out from the connected store, show it with the period and count behind it, and ask for a yes or a correction.
- **From the owner:** unit cost, return cost, RTO cost, gateway fee, the daily cap. Ask these.
- In Claude and ChatGPT, ask with the client's question widget when it has one, a few at a time. Never send one long list as text.
- An app asks for `format: "json"` and draws one form.
- "Does not apply" is saved as 0. "Not known yet" stays empty and `econ` names it as an assumption.

## Checking a source before recording it

Read only. Never create, edit, pause or publish anything during setup.

1. Find the source's tools in this session.
2. Read the account back: its name, currency, timezone, and the last 7 days.
3. Show the user what came back. Ask: is this the right account?
4. Compare currency and timezone with the brand file. A mismatch is a finding. Fix the brand file or pick the right account.
5. `record_connection` with the account id and, as evidence, what was read. Example: "Acme Footwear, INR, Asia/Kolkata, 7 days spend 21,400".

For `ads`, the account id is saved into `stack.ads`. For `sales` on Shopify or WooCommerce, the platform and handle are saved into `stack.store`.

If checkout runs outside the store (a one-click checkout, a payment page), also set `stack.checkout.hides_checkout_events: true`. The store's own funnel report will then undercount checkouts, and orders are the number to trust.

A connected source is read again after `setup.recheck_days` (30 by default). `setup_status` marks it `recheck`.

Never ask the user for a password, a token or an API key. Sign-in happens in the client's own connector screen.

## The same checklist on each surface

`setup_status` detects where it is running and prints the right instructions. An app can set `PMOS_SURFACE=app`, or pass `surface`.

### Claude
- Install the extension, pick the workspace folder, and (for a team) set the user's name in the extension settings.
- Start with the `setup` prompt, or just ask to set up a brand.
- Sources are Claude connectors: Settings, Connectors. The user signs in there. Then read the account back in the chat.
- Ask one step at a time. Use a choice question where the client has one.
- No connector for a source: the user exports a CSV and gives the file path.

### ChatGPT
- ChatGPT cannot start a local program. Run the server over HTTP (`python main.py --http 8765` with `PMOS_HTTP_TOKEN` set), put HTTPS in front of it, and add the URL as a custom connector.
- Sources are ChatGPT apps: Settings, Apps and connectors. Use one only if its tools show up in the chat.
- Expect more manual steps. The user uploads the Ads Manager export and the store's orders export to the chat.
- The server cannot see the user's disk. Read the upload and pass rows (`adsets`, `orders`). Never pass a file path.
- Ask one short question at a time.

### Your own app
- The app calls `setup_status` with `format: "json"` and draws the checklist as screens. Each step carries `status`, `how` and `actions` (`connect`, `manual`, `skip`).
- The app signs the user in to each source itself, runs the read-back, and calls `record_connection`.
- Chat is not used to collect anything a screen collects.
- The server is reached over stdio or over HTTP, the same as above.

## Manual exports

| Step | Export | Columns |
|---|---|---|
| `ads` | Ad sets by day from the ad platform | name, date, spend, results, revenue, impressions, clicks, frequency |
| `sales` | Orders from the store or CRM | order_id, created_at, customer, email, tags, status, total, units, utm_source, referrer_source, is_first_order |

Agree who pulls the export and how often before recording the step. Daily rows for `ads`. Weekly at least for `sales`.
