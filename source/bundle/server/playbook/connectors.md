# Connector recipes and known failure modes

Which sources are required, which are optional, and how a connection is checked and recorded: `setup.md`.

Any connector can fill a role if it can give the rows that role needs: the roles and row shapes are in `memory.md`. The recipes below are for the common ones. For a connector not listed here, follow "Roles, not products" in `memory.md`.

Use whatever the brand config lists under `stack`. If a needed connector is not connected, say which one and suggest connecting it. Do not estimate data you could pull.

## Meta Ads (mcp__Meta_ADs__*)
- Find the account: `ads_get_ad_accounts` (paginate with cursor). Store the ID in the brand config.
- Verify fields first: `ads_get_field_context` with the fields you plan to pull.
- Ad-level performance: `ads_get_ad_entities` with `level: ad` (or `adset`), `date_preset: last_7d` / `last_30d`, filter `amount_spent GREATER_THAN 0`. The `ad_entities` field comes back as a JSON string: parse it twice (`json.loads`) in Python.
- Useful fields: name, effective_status, campaign_name, adset_name, amount_spent, impressions, reach, frequency, cpm, ctr, link_click, cpc, landing_page_view, omni_add_to_cart, omni_initiated_checkout, omni_purchase, omni_purchase_values, purchase_roas, results, cost_per_result.
- Benchmarks: `ads_insights_performance_vs_peers` (e.g. `analysis_metric: CPC`), `ads_insights_industry_benchmark`.
- Changes over time: `ads_account_get_activity_logs` to see who changed budgets and when.
- Pixel health: `ads_get_datasets`, `ads_get_dataset_quality`. The dataset may sit under a different business portfolio than the default; pass the right `business_id`.
- Competitors: `ads_library_search` with `countries` and specific `search_terms`.
- Known failure: dataset tools can hang in a silent loop when authorization is stale. If a call does not return, stop and ask the owner to reconnect.
- Writes (`ads_update_entity`, `ads_create_*`): only inside `approvals.marketer_decides_alone`, and only when the user asked Claude to execute. Confirm before every write.

## Shopify (mcp__Shopify__*)
- Confirm the store: `store_info` (backend handle can differ from the custom domain).
- Analytics via ShopifyQL (`graphql_query` or the shopifyql skill), e.g.
  `FROM sessions SHOW sessions, sessions_with_cart_additions, sessions_that_reached_checkout, sessions_that_completed_checkout, conversion_rate GROUP BY session_device_type SINCE -30d UNTIL today`
  Useful GROUP BY: referrer_source, referrer_name, landing_page_path, utm_source.
- Orders: query orders with customer name, tags, total, created_at, then apply exclusions in Python.
- Theme edits: duplicate the live theme, edit the copy, leave unpublished, ask the owner.

## Google Ads / GA4
- If not connected, search the connector registry. Without it, ask for an export (campaign, cost, conversions, conversion value by day).

## Klaviyo / email / WhatsApp
- Pull flow performance (abandoned cart, browse abandon, post-purchase). Never turn a flow off without owner approval.
- If checkout is third-party, abandoned-checkout events may need the checkout provider's integration.

## Microsoft Clarity
- No MCP connector. Export API gives aggregates only. For recordings, use a browser on the dashboard or ask for exported links.

## Creative tools (ShopOS, Sloosh, Higgsfield, Canva)
- Quote credits before generating. Confirm palette and product reference images with the owner first.

## Data handling
- Save pulled data to CSV/JSON files and compute in Python. Do not page large results through chat or estimate in prose.
- Timezone: report in the brand's timezone. Note when the owner's clock differs.
