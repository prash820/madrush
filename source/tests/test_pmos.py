"""Run: python -I tests/test_pmos.py   (or pytest tests/)"""
import copy
import datetime as dt
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bundle", "server"))
import pmos  # noqa: E402

BASE = pmos.load(os.path.join(HERE, "fixtures", "brand.yaml"))
TODAY = str(dt.date.today())


def cfg(**over):
    c = copy.deepcopy(BASE)
    c["measurement"]["last_reconciled"] = TODAY
    c["measurement"]["tracking_status"] = "ok"
    for path, v in over.items():
        d = c
        keys = path.split("__")
        for k in keys[:-1]:
            d = d.setdefault(k, {})
        d[keys[-1]] = v
    return c


def gate_fails(c, contains):
    try:
        pmos.econ(c)
    except pmos.GateError as e:
        assert contains in str(e), str(e)
        return
    raise AssertionError("expected Gate 0 failure: " + contains)


def row(name, spend, results, **kw):
    r = {"name": name, "spend": str(spend), "results": str(results), "revenue": str(kw.get("revenue", "")),
         "impressions": str(kw.get("impressions", 20000)), "clicks": str(kw.get("clicks", 400)),
         "frequency": str(kw.get("frequency", 1.5)), "days": str(kw.get("days", 7))}
    return r


def action(res, name):
    return next(a for a in res["adsets"] if a["name"] == name)


# ---------------------------------------------------------------- economics
def test_reference_brand_numbers():
    e = pmos.econ(cfg())
    assert e["breakeven_cpa"] == 2261.02
    assert e["breakeven_roas"] == 2.43
    assert e["cap"]["total_daily_budget_max"] == 2250
    assert e["cap"]["worst_day_spend"] == 3937.5
    assert e["lights"]["scale_at_or_below"] == 1800


def test_cod_rto_cuts_breakeven():
    c = cfg(economics__ecommerce__payment={"gateway_fee_rate": 0.02, "cod_share": 0.5, "cod_fee_per_order": 40,
                                           "rto_rate": 0.25, "rto_cost_per_order": 300})
    c["economics"]["ecommerce"]["returned_goods_writeoff_rate"] = 0.1
    e = pmos.econ(c)
    assert e["breakeven_cpa"] < 2261 * 0.9, e["breakeven_cpa"]
    assert e["leakage"]["rto_orders_share"] == 0.125


def test_ltv_basis_raises_breakeven_and_warns():
    c = cfg(economics__ecommerce__payback_basis="ltv", economics__ecommerce__repeat_orders_in_window=0.2)
    e = pmos.econ(c)
    assert abs(e["breakeven_cpa"] - 2261.02 * 1.2) < 0.1
    assert any("repeat orders" in w for w in e["warnings"])


def test_lead_gen_model():
    c = cfg(business_model="lead_gen")
    c["economics"]["lead_gen"] = {"value_per_customer": 50000, "lead_to_customer_rate": 0.05, "qualified_rate": 0.5}
    e = pmos.econ(c)
    assert e["breakeven_cpa"] == 2500 and e["breakeven_cost_per_qualified_lead"] == 5000


# ---------------------------------------------------------------- Gate 0
def test_gate0_missing_cap():
    gate_fails(cfg(guardrails__daily_cap=None), "daily_cap")


def test_gate0_cost_above_price():
    c = cfg(); c["economics"]["ecommerce"]["products"][0]["unit_cost_all_in"] = 5000
    gate_fails(c, "loses money before ads")


def test_gate0_cod_without_rto():
    gate_fails(cfg(economics__ecommerce__payment={"cod_share": 0.4}), "rto_rate")


def test_gate0_shares_sum():
    c = cfg(); c["economics"]["ecommerce"]["products"].append({"name": "B", "price": 3000, "unit_cost_all_in": 1000, "share_of_sales": 0.5})
    gate_fails(c, "sum to 1")


def test_gate0_expired_offer():
    c = cfg(); c["offers"]["active"] = [{"name": "Diwali", "end": "2026-11-15"}]
    gate_fails(c, "ended")


def test_gate0_owner_required():
    gate_fails(cfg(people__owner=""), "owner")


def test_gate0_fees_wipe_margin():
    c = cfg(economics__ecommerce__payment={"cod_share": 1.0, "rto_rate": 0.9, "rto_cost_per_order": 800})
    gate_fails(c, "zero or negative")


# ---------------------------------------------------------------- statistics
def test_poisson_bounds():
    assert abs(pmos.pois_upper(0, 0.85) + math.log(0.15)) < 1e-6
    assert pmos.pois_lower(0, 0.7) == 0
    assert pmos.pois_lower(6, 0.7) < 6 < pmos.pois_upper(6, 0.85)


# ---------------------------------------------------------------- lights
def test_one_lucky_sale_is_not_scale():
    r = pmos.lights(cfg(), [row("A", 1500, 1)])
    assert action(r, "A")["action"] == "KEEP"


def test_marginal_keep_not_proven_downgrades_to_hold():
    # Cost under break-even (2000) but above the scale line (1800) and not proven:
    # worst case (3135) clears break-even, so hold and watch, not a confident KEEP.
    a = action(pmos.lights(cfg(), [row("A", 6000, 3)]), "A")
    assert a["action"] == "HOLD", a
    assert "not proven" in a["why"]
    # A comfortably cheap but unproven set (at/under the scale line) still KEEPs.
    assert action(pmos.lights(cfg(), [row("A", 1500, 1)]), "A")["action"] == "KEEP"


def test_proven_winner_scales():
    r = pmos.lights(cfg(), [row("A", 9000, 6)])
    assert action(r, "A")["action"] == "SCALE"


def test_zero_sales_pause_line():
    r = pmos.lights(cfg(), [row("A", 4500, 0), row("B", 2000, 0)])
    assert action(r, "A")["action"] == "PAUSE"
    assert action(r, "B")["action"] == "WAIT"


def test_inconclusive_bleeder_paused_at_test_limit():
    r = pmos.lights(cfg(), [row("A", 7000, 2)])
    assert action(r, "A")["action"] == "PAUSE"


def test_far_above_breakeven_paused_early():
    r = pmos.lights(cfg(), [row("A", 6300, 1), row("B", 3000, 1)])
    assert action(r, "A")["action"] == "PAUSE"      # 6,300 per sale after real spend
    assert action(r, "B")["action"] == "HOLD"       # 3,000 per sale: above break-even, under 1.5x


def test_tracking_unknown_blocks_scale_and_pause():
    c = cfg(); c["measurement"]["last_reconciled"] = "2026-01-01"
    r = pmos.lights(c, [row("A", 9000, 6), row("B", 4500, 0)])
    assert action(r, "A")["action"] == "VERIFY TRACKING"
    assert action(r, "B")["action"] == "VERIFY TRACKING"


def test_tracking_degraded_needs_confirmation():
    r = pmos.lights(cfg(), [row("B", 4500, 0)], tracking="degraded")
    assert action(r, "B")["action"] == "CONFIRM PAUSE"


def test_flags_ctr_frequency_starved():
    r = pmos.lights(cfg(), [row("A", 9000, 6, clicks=100, frequency=3.6), row("B", 200, 0)])
    flags = " ".join(action(r, "A")["flags"])
    assert "RETIRE AD" in flags and "NEW CREATIVE" in flags
    assert any("STARVED" in f for f in action(r, "B")["flags"])


def test_bad_data_caught():
    r = pmos.lights(cfg(), [row("A", 1000, 1, impressions=100, clicks=500)])
    assert action(r, "A")["action"] == "BAD DATA"


def test_immature_days_held_back():
    rows = []
    for i in range(10):
        d = dt.date(2026, 12, 1) + dt.timedelta(days=i)
        rows.append({"name": "A", "date": str(d), "spend": "1000", "results": "0" if i >= 8 else "1",
                     "impressions": "5000", "clicks": "100", "frequency": "1.2"})
    r = pmos.lights(cfg(measurement__low_volume_results_per_week=0), rows, as_of="2026-12-10")   # 7-day window only
    a = action(r, "A")
    assert a["results"] == 7 and a["spend"] == 7000           # 2 to 8 Dec judged
    assert any("immature" in f for f in a["flags"])


# ---------------------------------------------------------------- reconcile
ORDERS = [
    {"order_id": "1", "customer": "Test Buyer", "total": "5500", "units": "1", "utm_source": "facebook"},
    {"order_id": "2", "customer": "A", "total": "0", "units": "1", "utm_source": "facebook"},
    {"order_id": "3", "customer": "B", "total": "5500", "units": "1", "utm_source": "facebook"},
    {"order_id": "4", "customer": "C", "total": "5500", "units": "1", "utm_source": "instagram"},
    {"order_id": "5", "customer": "D", "total": "11000", "units": "2", "utm_source": "google"},
    {"order_id": "6", "customer": "E", "total": "5500", "units": "1", "status": "cancelled"},
]


def test_reconcile_exclusions_and_mer():
    c = cfg(); c["stack"]["checkout"]["hides_checkout_events"] = False
    r = pmos.reconcile(c, ORDERS, platform_purchases=2, spend=10000)
    assert r["clean_orders"] == 3 and r["clean_units"] == 4 and r["clean_revenue"] == 22000
    assert len(r["excluded"]) == 3
    assert r["tracking_status"] == "ok" and r["mer"] == 2.2 and r["mer_verdict"] == "below break-even"


def test_reconcile_platform_overclaims_is_broken():
    r = pmos.reconcile(cfg(), ORDERS, platform_purchases=9)
    assert r["tracking_status"] == "broken"


def test_reconcile_no_referrer_degraded():
    rows = [{"order_id": str(i), "customer": "x", "total": "5500"} for i in range(10)]
    c = cfg(); c["stack"]["checkout"]["hides_checkout_events"] = False
    assert pmos.reconcile(c, rows, platform_purchases=5)["tracking_status"] == "degraded"


def test_reconcile_hidden_checkout_degraded():
    r = pmos.reconcile(cfg(), ORDERS, platform_purchases=2)
    assert r["tracking_status"] == "degraded"


# ---------------------------------------------------------------- change control
def test_change_control():
    rows = [
        {"name": "A", "current_budget": "1000", "new_budget": "1300"},
        {"name": "B", "current_budget": "800", "new_budget": "900", "last_change_date": "2026-12-07"},
        {"name": "C", "current_budget": "400", "new_budget": "400", "change_type": "offer"},
    ]
    r = pmos.change(cfg(), rows, as_of="2026-12-08")
    st = {x["name"]: x["status"] for x in r["changes"]}
    assert st["A"] == "BLOCK" and st["B"] == "BLOCK" and st["C"] == "NEEDS_OWNER"


def test_change_total_over_cap_needs_owner():
    rows = [{"name": "A", "current_budget": "2000", "new_budget": "2400"}]
    r = pmos.change(cfg(), rows, as_of="2026-12-08")
    assert r["total"]["status"] == "NEEDS_OWNER" and r["changes"][0]["status"] == "NEEDS_OWNER"


# ---------------------------------------------------------------- pacing
def test_pacing_breach():
    rows = [{"date": "2026-12-01", "spend": "3000"}, {"date": "2026-12-02", "spend": "2500"},
            {"date": "2026-12-02", "spend": "1800"}]
    r = pmos.pacing(cfg(), rows)
    assert r["status"] == "BREACH" and r["breaches"][0]["date"] == "2026-12-02"


# ---------------------------------------------------------------- audit
def test_audit_unknown_blocker_fails_gate():
    r = pmos.audit(cfg(), [])
    assert r["gate1"] == "FAIL" and r["grade"] == "BLOCKED"


def test_audit_all_pass():
    checks = pmos.audit_template(cfg())
    r = pmos.audit(cfg(), [{"id": c["id"], "status": "pass"} for c in checks])
    assert r["gate1"] == "PASS" and r["score"] == 100 and r["grade"] == "A"


def test_audit_filters_by_model_and_stack():
    ids = {c["id"] for c in pmos.audit_template(cfg())}
    assert "OPS-03" not in ids          # no COD
    assert "TRK-08" in ids              # hidden checkout
    assert "OPS-04" not in ids          # lead-gen only
    assert "TRK-09" not in ids          # no Google account


# ---------------------------------------------------------------- growth ladder
def facts(**f):
    c = cfg()
    c["growth"]["stage_override"] = None
    c["growth"]["facts"] = dict({"as_of": TODAY}, **f)
    return c


FOUNDATION = {"cro_score": 85}
PROOF = {"content_bank_with_rights": 12, "creator_posts": 10, "reviews_count": 10}


def test_stage_unmeasured_is_g1():
    assert pmos.stage(facts())["computed_stage"] == "G1"


def test_stage_climbs_with_facts():
    assert pmos.stage(facts(**FOUNDATION))["computed_stage"] == "G2"
    assert pmos.stage(facts(**FOUNDATION, **PROOF))["computed_stage"] == "G3"
    assert pmos.stage(facts(**FOUNDATION, **PROOF, warm_pool_size=12000))["computed_stage"] == "G4"
    s = pmos.stage(facts(**FOUNDATION, **PROOF, warm_pool_size=12000, retargeting_mer_14d=2.6, orders_last_30d=40))
    assert s["computed_stage"] == "G5"


def test_stage_mer_below_breakeven_stays_g4():
    s = pmos.stage(facts(**FOUNDATION, **PROOF, warm_pool_size=12000, retargeting_mer_14d=2.0, orders_last_30d=40))
    assert s["computed_stage"] == "G4"


def test_stale_tracking_blocks_foundation():
    c = facts(**FOUNDATION); c["measurement"]["last_reconciled"] = "2026-01-01"
    assert pmos.stage(c)["computed_stage"] == "G1"


def test_override_warns_and_holds_conversion_spend():
    c = facts(); c["growth"]["stage_override"] = "G4"; c["growth"]["monthly_marketing_budget"] = 100000
    s = pmos.stage(c)
    assert s["stage"] == "G4" and s["computed_stage"] == "G1" and s["warnings"] and s["paid_limits"]
    a = s["plan"]["allocation"]
    assert a["paid_retargeting"] == 5000 and a["paid_prospecting"] == 5000 and a["site_cro"] == 20000
    assert abs(sum(a.values()) - 100000) < 1


def test_plan_sums_and_caps_paid():
    c = facts(**FOUNDATION); c["growth"]["monthly_marketing_budget"] = 1000000
    p = pmos.plan(c, "G5", _skip_gate=True)
    paid = sum(v for k, v in p["allocation"].items() if k.startswith("paid_"))
    assert paid <= 2250 * 30.4 + 1 and abs(sum(p["allocation"].values()) - 1000000) < 1
    assert any("capped" in n for n in p["notes"])


def test_plan_tier_shift():
    c = facts(); c["growth"]["capital_tier"] = "funded"
    p = pmos.plan(c, "G2", budget=100000, _skip_gate=True)
    assert p["allocation"]["content"] == 30000 and abs(sum(p["allocation"].values()) - 100000) < 1


# ---------------------------------------------------------------- creators
CREATORS = [
    {"creator": "A", "fee": "0", "product_cost": "2400", "post_date": "2026-11-02", "views": "18000", "views_75": "4200",
     "ad_rights": "yes", "rights_end": "2026-12-31", "in_ads": "yes"},
    {"creator": "B", "fee": "20000", "product_cost": "2400", "post_date": "2026-11-10", "views": "90000", "views_75": "9000",
     "ad_rights": "yes", "rights_end": "2026-11-30", "in_ads": "yes"},
    {"creator": "C", "fee": "0", "product_cost": "2400", "post_date": "2026-11-20", "views": "6000", "views_75": "2500",
     "ad_rights": "no", "in_ads": "yes"},
    {"creator": "D", "fee": "15000", "product_cost": "2400", "post_date": "2026-12-01", "views": "40000", "views_75": "8000",
     "ad_rights": "yes", "rights_end": "2026-12-15", "in_ads": "no"},
]


def test_creators_rights_and_ranking():
    r = pmos.creators(cfg(), CREATORS, as_of="2026-12-11")
    by = {c["creator"]: c for c in r["creators"]}
    assert r["summary"]["blockers"] == 2                       # B expired, C never had rights
    assert by["B"]["rights"] == "expired" and by["D"]["rights"].startswith("expires in 4")
    assert r["summary"]["assets_with_active_rights"] == 2
    assert r["rebook_first"][0] == "A"


def test_stage_reads_creators_and_audit():
    cr = pmos.creators(cfg(), CREATORS, as_of="2026-12-11")
    checks = pmos.audit_template(cfg())
    au = pmos.audit(cfg(), [{"id": c["id"], "status": "pass"} for c in checks])
    s = pmos.stage(facts(), au, cr)
    assert s["exit_criteria"]["G1"][1]["status"] == "met"     # CRO from audit
    assert s["computed_stage"] == "G2"                        # only 2 rights assets, 4 posts


# ---------------------------------------------------------------- audit areas and portfolio
def test_audit_site_ready_needs_cro_blockers_closed():
    checks = pmos.audit_template(cfg())
    res = [{"id": c["id"], "status": "pass"} for c in checks]
    assert pmos.audit(cfg(), res)["site_ready"] is True
    res = [{"id": c["id"], "status": "fail" if c["id"] == "CRO-01" else "pass"} for c in checks]
    r = pmos.audit(cfg(), res)
    assert r["site_ready"] is False and "CRO-01" in r["by_area"]["cro"]["open_blockers"]


def test_portfolio():
    root = os.path.join(HERE, "fixtures")
    r = pmos.portfolio([os.path.join(root, f) for f in sorted(os.listdir(root)) if f.endswith(".yaml")])
    by = {b["file"]: b for b in r["brands"]}
    assert by["broken-app.yaml"]["gate0"] == "FAIL" and by["broken-app.yaml"]["attention"] == "fix config"
    assert by["brand.yaml"]["gate0"] == "PASS" and by["brand.yaml"]["breakeven_cpa"] == 2261.02


def test_portfolio_fresh_reconcile_is_ok(tmp=None):
    import tempfile, yaml as y
    c = cfg()
    d = tempfile.mkdtemp()
    p = os.path.join(d, "fresh.yaml")
    with open(p, "w") as f:
        y.safe_dump(c, f)
    b = pmos.portfolio([p])["brands"][0]
    assert b["reconciled_days_ago"] == 0 and b["attention"] == "ok", b


def test_examples_pass_gate0():
    ex = os.path.join(HERE, "..", "bundle", "server", "examples")
    for f in os.listdir(ex):
        assert pmos.validate(pmos.load(os.path.join(ex, f)))[0] == [], f


# ---------------------------------------------------------------- creatives inside ad sets
ADS = [{"adset": "RT", "ad": f"C{i + 1}", "spend": str(sp), "results": str(r), "impressions": "20000",
        "clicks": str(cl), "frequency": "1.5", "days": "7"}
       for i, (sp, r, cl) in enumerate([(9000, 6, 600), (8500, 5, 500), (6000, 5, 400), (3000, 1, 300), (2500, 1, 300),
                                        (2200, 1, 300), (2000, 1, 300), (1800, 1, 300), (4200, 0, 90), (400, 0, 20)])]


def creative(res, ad):
    return next(c for g_ in res["adsets"] for c in g_["creatives"] if c["ad"] == ad)


def test_ads_graduation_scenario():
    r = pmos.ads(cfg(), ADS, tracking="ok", audience_sizes={"RT": 12000})
    assert creative(r, "C1")["creative_action"] == "GRADUATE"
    assert creative(r, "C3")["creative_action"] == "GRADUATE"       # cheapest proven winner
    assert creative(r, "C2")["creative_action"] == "KEEP"           # under break-even, not proven
    assert creative(r, "C9")["creative_action"] == "RETIRE AD"      # weak CTR, no sales
    assert creative(r, "C10")["creative_action"] == "UNDERTESTED"   # Meta barely spent: not a loser
    plans = r["adsets"][0]["graduation_plans"]
    assert len(plans) == 2 and "do NOT split" in plans[0]["steps"][2]


def test_ads_big_audience_allows_same_audience_split():
    r = pmos.ads(cfg(), ADS, tracking="ok", audience_sizes={"RT": 400000})
    assert "fine" in r["adsets"][0]["graduation_plans"][0]["steps"][2]


def test_ads_zero_sales_after_real_spend_is_killed():
    rows = ADS + [{"adset": "RT", "ad": "C11", "spend": "5000", "results": "0", "impressions": "20000", "clicks": "400", "days": "7"}]
    assert creative(pmos.ads(cfg(), rows, tracking="ok"), "C11")["creative_action"] == "KILL AD"


def test_ads_respect_tracking_gate():
    r = pmos.ads(cfg(), ADS, tracking="degraded")
    assert creative(r, "C1")["creative_action"] == "CONFIRM GRADUATE"


# ---------------------------------------------------------------- one roof: units, people, approvals
def units_cfg(**over):
    c = cfg(guardrails__daily_cap=10000, **over)
    c["units"] = [
        {"id": "in-meta", "name": "India Meta", "guardrails": {"daily_cap": 6000}},
        {"id": "in-google", "name": "India Google", "guardrails": {"daily_cap": 3000},
         "economics": {"target_margin_after_ads": 0.3}},
    ]
    return c


def team_cfg():
    c = units_cfg()
    c["people"]["owner"] = "Maya"
    c["people"]["marketer"] = "Arjun"
    c["people"]["team"] = [{"name": "Arjun", "role": "marketer"}, {"name": "Lena", "role": "approver", "units": ["in-google"]},
                           {"name": "Sam", "role": "marketer", "units": ["in-google"]}, {"name": "Nia", "role": "analyst"}]
    return c


def test_shape_is_read_from_the_config():
    assert pmos.shape(cfg())["shape"] == "agency" and pmos.shape(cfg())["four_eyes"]
    solo = cfg(people__marketer="Owner")
    assert pmos.shape(solo) == {"shape": "solo", "units": 0, "team": 0, "four_eyes": False}
    assert pmos.shape(team_cfg())["shape"] == "enterprise" and pmos.shape(team_cfg())["units"] == 2


def test_brand_without_units_is_untouched():
    c = cfg()
    assert pmos.resolve(c) is c and pmos.unit_ids(c) == []
    assert pmos.validate(c)[0] == []


def test_unit_inherits_and_overrides():
    c = units_cfg()
    a, b = pmos.resolve(c, "in-meta"), pmos.resolve(c, "in-google")
    assert a["guardrails"]["daily_cap"] == 6000 and b["guardrails"]["daily_cap"] == 3000
    assert a["economics"]["ecommerce"] == c["economics"]["ecommerce"]           # inherited whole
    assert b["economics"]["target_margin_after_ads"] == 0.3                      # overridden
    assert b["economics"]["tax_rate"] == c["economics"]["tax_rate"]              # sibling keys kept
    assert "units" not in a and a["_unit"]["id"] == "in-meta"
    assert c["guardrails"]["daily_cap"] == 10000                                 # brand not mutated
    assert pmos.cap(a)["total_daily_budget_max"] < pmos.cap(c)["total_daily_budget_max"]


def test_unknown_unit_is_refused():
    try:
        pmos.resolve(units_cfg(), "nope")
    except pmos.GateError as e:
        assert "in-meta" in str(e)
        return
    raise AssertionError("expected refusal")


def test_unit_caps_must_fit_inside_brand_cap():
    c = units_cfg()
    c["units"][0]["guardrails"]["daily_cap"] = 8000
    assert any("add up to 11000" in e for e in pmos.validate(c)[0])


def test_unit_needs_its_own_cap():
    c = units_cfg()
    c["units"].append({"id": "eu-meta"})
    assert any("unit eu-meta: guardrails.daily_cap missing" in e for e in pmos.validate(c)[0])


def test_unit_in_other_currency_is_not_summed():
    c = units_cfg()
    c["units"].append({"id": "eu-meta", "brand": {"currency": "EUR"}, "guardrails": {"daily_cap": 9000}})
    errors, warnings = pmos.validate(c)
    assert not any("add up to" in e for e in errors) and any("runs in EUR" in w for w in warnings)


def test_broken_unit_does_not_block_a_healthy_one():
    c = units_cfg()
    c["units"][1]["economics"] = {"tax_rate": 5}
    assert any(e.startswith("unit in-google:") for e in pmos.validate(c)[0])
    assert pmos.econ(pmos.resolve(c, "in-meta"))["breakeven_cpa"] > 0
    gate_fails(pmos.resolve(c, "in-google"), "tax_rate")


def test_duplicate_and_bad_unit_ids():
    c = units_cfg()
    c["units"].append({"id": "in-meta", "guardrails": {"daily_cap": 1}})
    c["units"].append({"id": "Bad Id", "guardrails": {"daily_cap": 1}})
    errors = pmos.validate(c)[0]
    assert any("used twice" in e for e in errors) and any("'Bad Id'" in e for e in errors)


def test_names_are_not_enforced_until_a_team_is_listed():
    assert pmos.can(cfg(), "", "write")[0] and pmos.can(cfg(), "anyone", "write")[0]
    assert not pmos.can(cfg(), "anyone", "approve")[0] and pmos.can(cfg(), "owner", "approve")[0]


def test_team_roles_and_unit_scope():
    c = team_cfg()
    assert pmos.validate(c)[0] == []
    assert not pmos.can(c, "", "write")[0]                       # a team needs names
    assert not pmos.can(c, "Stranger", "write")[0]
    assert not pmos.can(c, "Nia", "write")[0]                    # analyst reads only
    assert pmos.can(c, "sam", "write", "in-google")[0]           # case-insensitive
    assert not pmos.can(c, "Sam", "write", "in-meta")[0]         # outside his units
    assert not pmos.can(c, "Arjun", "approve")[0]                # marketer cannot approve
    assert pmos.can(c, "Lena", "approve", "in-google")[0] and not pmos.can(c, "Lena", "approve", "in-meta")[0]
    assert pmos.can(c, "Maya", "approve", "in-meta")[0]          # owner covers everything


def test_team_errors_are_caught():
    c = team_cfg()
    c["people"]["team"] += [{"name": "Zed", "role": "boss"}, {"name": "Sam", "role": "marketer"},
                            {"name": "Ola", "role": "marketer", "units": ["mars"]}]
    errors = pmos.validate(c)[0]
    assert any("Zed needs a role" in e for e in errors) and any("Sam is listed twice" in e for e in errors)
    assert any("unit 'mars'" in e for e in errors)


def test_second_person_rule_needs_a_second_person():
    c = cfg(people__marketer="Owner", approvals__self_approval=False)
    assert any("approvals need a second person" in e for e in pmos.validate(c)[0])


def test_solo_owner_request_is_approved_on_the_spot_and_recorded():
    c = cfg(people__marketer="Owner")
    r = pmos.request_new(c, {}, "", "budget above cap", "A", amount=2400, today="2026-12-08")
    assert r["status"] == "approved" and r["decided_by"] == "Owner" and r["id"] == "R0001"
    assert "self-approved" in r["note"] and r["expires"] == "2026-12-15"


def test_agency_request_waits_for_a_second_person():
    c = cfg()
    try:
        pmos.request_new(c, {}, "", "offer", "A")
        raise AssertionError("expected a name to be required")
    except pmos.GateError as e:
        assert "second person" in str(e)
    r = pmos.request_new(c, {}, "Performance marketer (external)", "offer", "A", today="2026-12-08")
    assert r["status"] == "pending"
    for who, msg in (("Performance marketer (external)", "not the owner"), ("", "set your name")):
        try:
            pmos.request_decide(c, r, who, "approve", today="2026-12-08")
            raise AssertionError("expected refusal for " + repr(who))
        except pmos.GateError as e:
            assert msg in str(e), str(e)
    done = pmos.request_decide(c, r, "Owner", "approve", "ok for this week", today="2026-12-09")
    assert done["status"] == "approved" and done["decided_by"] == "Owner" and r["status"] == "pending"


def test_requester_cannot_approve_their_own_request():
    c = team_cfg()
    r = pmos.request_new(c, {}, "Maya", "offer", "A", unit="in-meta", today="2026-12-08")
    assert r["status"] == "pending"               # even the owner waits when a second person is required
    try:
        pmos.request_decide(c, r, "Maya", "approve", today="2026-12-08")
        raise AssertionError("expected refusal")
    except pmos.GateError as e:
        assert "second person" in str(e)


def test_request_expires_and_cannot_be_decided_twice():
    c = cfg()
    r = pmos.request_new(c, {}, "Performance marketer (external)", "offer", "A", today="2026-12-01")
    assert pmos.request_status(r, "2026-12-09") == "expired"
    try:
        pmos.request_decide(c, r, "Owner", "approve", today="2026-12-09")
        raise AssertionError("expected expiry")
    except pmos.GateError as e:
        assert "expired" in str(e)
    done = pmos.request_decide(c, r, "Owner", "reject", today="2026-12-02")
    try:
        pmos.request_decide(c, done, "Owner", "approve", today="2026-12-02")
        raise AssertionError("expected refusal")
    except pmos.GateError as e:
        assert "rejected" in str(e)


def _approved(c, item="A", amount=2400, unit=None, day="2026-12-07"):
    r = pmos.request_new(c, {}, "Performance marketer (external)", "budget above 2,250 total", item, amount=amount,
                         unit=unit, today=day)
    return {r["id"]: pmos.request_decide(c, r, "Owner", "approve", today=day)}


def test_approved_request_lifts_needs_owner():
    c = cfg()
    row = {"name": "A", "current_budget": "2000", "new_budget": "2400", "approval_id": "R0001"}
    r = pmos.change(c, [row], as_of="2026-12-08", approved=_approved(c))
    assert r["changes"][0]["status"] == "APPROVED" and r["total"]["status"] == "APPROVED"
    assert "approved by Owner" in r["changes"][0]["why"][-1]


def test_approval_must_match_item_amount_unit_and_date():
    c = cfg()
    row = {"name": "A", "current_budget": "2000", "new_budget": "2400", "approval_id": "R0001"}
    for store, msg in ((_approved(c, item="B"), "is for 'B'"), (_approved(c, amount=2300), "covers up to 2300"),
                       (_approved(c, day="2026-11-20"), "is expired"), ({}, "not found")):
        r = pmos.change(c, [row], as_of="2026-12-08", approved=store)
        assert r["changes"][0]["status"] == "NEEDS_OWNER" and r["total"]["status"] == "NEEDS_OWNER", msg
        assert any(msg in w for w in r["changes"][0]["why"]), r["changes"][0]["why"]
    pending = pmos.request_new(c, {}, "Performance marketer (external)", "budget", "A", today="2026-12-07")
    r = pmos.change(c, [row], as_of="2026-12-08", approved={pending["id"]: pending})
    assert r["changes"][0]["status"] == "NEEDS_OWNER" and any("is pending" in w for w in r["changes"][0]["why"])


def test_approval_never_lifts_a_block():
    c = cfg()
    row = {"name": "A", "current_budget": "1000", "new_budget": "1500", "approval_id": "R0001"}
    r = pmos.change(c, [row], as_of="2026-12-08", approved=_approved(c, amount=1500))
    assert r["changes"][0]["status"] == "BLOCK"


def test_approval_is_tied_to_its_unit():
    c = units_cfg()
    store = _approved(c, amount=6000, unit="in-meta")
    row = {"name": "A", "current_budget": "3000", "new_budget": "3600", "approval_id": "R0001"}
    ok = pmos.change(pmos.resolve(c, "in-meta"), [row], as_of="2026-12-08", approved=store)
    other = pmos.change(pmos.resolve(c, "in-google"), [row], as_of="2026-12-08", approved=store)
    assert ok["changes"][0]["status"] == "APPROVED" and other["changes"][0]["status"] != "APPROVED"


def test_requests_file_keeps_history_and_latest_state():
    import tempfile
    c = cfg()
    p = os.path.join(tempfile.mkdtemp(), "requests.jsonl")
    r = pmos.request_new(c, pmos.requests_load(p), "Performance marketer (external)", "offer", "A", today=TODAY)
    pmos.requests_append(p, r)
    pmos.requests_append(p, pmos.request_decide(c, r, "Owner", "approve", today=TODAY))
    r2 = pmos.request_new(c, pmos.requests_load(p), "Performance marketer (external)", "offer", "B", today=TODAY)
    pmos.requests_append(p, r2)
    state = pmos.requests_load(p)
    assert list(state) == ["R0001", "R0002"] and state["R0001"]["status"] == "approved"
    assert len(open(p).read().strip().splitlines()) == 3


def test_portfolio_lists_units_and_takes_the_weakest():
    import tempfile
    import yaml
    c = units_cfg()
    c["units"][0]["measurement"] = {"tracking_status": "broken", "last_reconciled": TODAY}
    p = os.path.join(tempfile.mkdtemp(), "b.yaml")
    with open(p, "w") as f:
        yaml.safe_dump(c, f)
    rows = pmos.portfolio([p])["brands"]
    assert [r.get("unit") for r in rows] == [None, "in-meta", "in-google"]
    assert rows[0]["attention"] == "reconcile" and rows[1]["attention"] == "reconcile" and rows[2]["attention"] == "ok"
    assert rows[0]["cap_allocated"] == 9000 and "2 units" in pmos.md_portfolio({"brands": rows})


def test_setup_required_steps_block_until_answered():
    c = cfg()
    r = pmos.setup(c)
    assert not r["ready"] and r["required_open"] == ["ads", "sales"] and r["next"] == "ads"
    assert [s["id"] for s in r["steps"] if s["required"]] == ["brand_file", "ads", "sales"]
    try:
        pmos.setup_gate(c)
    except pmos.GateError as e:
        assert "SETUP INCOMPLETE" in str(e) and "ads, sales" in str(e)
    else:
        raise AssertionError("gate should hold")
    pmos.setup_record(c, "ads", "Meta", "connected", account="act_1", evidence="Acme, INR, 7 days spend 9100")
    assert pmos.setup(c)["required_open"] == ["sales"]
    pmos.setup_record(c, "sales", "sheet", "manual", evidence="orders export, pulled weekly by the owner")
    r = pmos.setup_gate(c)
    assert r["ready"] and r["next"] == "checkout" and c["setup"]["connections"]["ads"]["meta"]["account"] == "act_1"


def test_setup_brand_file_step_follows_gate0():
    c = cfg(economics__tax_rate=None)
    s = pmos.setup(c)["steps"][0]
    assert s["id"] == "brand_file" and s["status"] == "todo" and "Gate 0" in s["note"]
    assert pmos.setup(cfg())["steps"][0]["status"] == "done"


def test_setup_record_rules():
    c = cfg()
    for args, msg in [(("sales", None, "skipped"), "cannot be skipped"), (("ads", "meta", "connected"), "evidence"),
                      (("brand_file", "x", "connected"), "not recorded by hand"), (("nope", "x", "manual"), "unknown setup step"),
                      (("ads", "meta", "linked"), "status must be"), (("ads", "", "manual"), "provider is needed")]:
        try:
            pmos.setup_record(c, *args)
        except pmos.GateError as e:
            assert msg in str(e), str(e)
        else:
            raise AssertionError("expected refusal: " + msg)
    pmos.setup_record(c, "email", None, "skipped")
    assert [s["status"] for s in pmos.setup(c)["steps"] if s["id"] == "email"] == ["skipped"]
    pmos.setup_record(c, "email", "klaviyo", "connected", evidence="account read, 3 flows live")
    assert "none" not in c["setup"]["connections"]["email"]
    assert [s["status"] for s in pmos.setup(c)["steps"] if s["id"] == "email"] == ["done"]


def test_setup_connected_goes_stale_manual_does_not():
    c = cfg()
    pmos.setup_record(c, "ads", "meta", "connected", evidence="read", today="2026-01-01")
    pmos.setup_record(c, "sales", "sheet", "manual", evidence="export", today="2026-01-01")
    r = pmos.setup(c, today="2026-03-01")
    st = {s["id"]: s["status"] for s in r["steps"]}
    assert st["ads"] == "recheck" and st["sales"] == "done" and r["ready"] and r["next"] == "ads"
    c["setup"]["recheck_days"] = 90
    assert {s["id"]: s["status"] for s in pmos.setup(c, today="2026-03-01")["steps"]}["ads"] == "done"


def test_setup_view_differs_by_surface():
    assert [pmos.surface_of(n) for n in ("claude-ai", "Claude Desktop", "openai-mcp", "ChatGPT", "pmos-app", "cursor", "app", "")] == \
        ["claude", "claude", "chatgpt", "chatgpt", "app", "other", "app", "other"]
    c = cfg()
    v = {s: pmos.setup_view(c, s) for s in pmos.SURFACES}
    assert len({v[s]["how"]["connect"] for s in v}) == 4
    assert "never a file path" in v["chatgpt"]["how"]["files"] and "Connectors" in v["claude"]["how"]["connect"]
    ads = {s["id"]: s for s in v["app"]["steps"]}
    assert ads["ads"]["actions"] == ["connect", "manual"] and ads["email"]["actions"] == ["connect", "manual", "skip"]
    assert ads["brand_file"]["actions"] == []
    md = pmos.md_setup(v["chatgpt"], "Acme")
    assert "How to do it in ChatGPT" in md and "| ads: Ad platform | required | TO DO |" in md


def test_setup_inherited_by_units():
    c = units_cfg()
    pmos.setup_record(c, "ads", "meta", "connected", evidence="read")
    pmos.setup_record(c, "sales", "crm", "manual", evidence="export")
    assert pmos.setup_gate(pmos.resolve(c, "in-meta"))["ready"]


def test_inputs_lists_missing_numbers_store_first():
    c = cfg(economics__ecommerce__return_rate=None, economics__ecommerce__payment__gateway_fee_rate=None,
            guardrails__daily_cap=None)
    r = pmos.inputs(c, "claude")
    q = {x["path"]: x for x in r["inputs"]}
    assert q["guardrails.daily_cap"]["required"] and r["inputs"][0]["path"] == "guardrails.daily_cap"
    rr = q["economics.ecommerce.return_rate"]
    assert rr["from"] == "store" and rr["options"][0].startswith("Use the value worked out from the store")
    assert "Does not apply (save 0)" in rr["options"] and "fraction" in rr["save_as"] and rr["question"].endswith("(%)")
    gf = q["economics.ecommerce.payment.gateway_fee_rate"]
    assert gf["from"] == "owner" and gf["options"][0] == "Type the number"
    assert "question widget" in r["ask"] and "one form" in pmos.inputs(c, "app")["ask"]
    assert "| required |" in pmos.md_inputs(r, "Acme")


def test_inputs_shrinks_as_numbers_are_filled():
    c = cfg(economics__ecommerce__return_rate=None)
    before = pmos.inputs(c)["open"]
    c["economics"]["ecommerce"]["return_rate"] = 0.04
    after = pmos.inputs(c)
    assert after["open"] == before - 1 and "economics.ecommerce.return_rate" not in [x["path"] for x in after["inputs"]]
    blank = pmos.load(pmos.TEMPLATE)
    b = pmos.inputs(blank)
    assert b["required_open"] >= 2 and any("Unit cost" in x["question"] for x in b["inputs"])


# ---------------------------------------------------------------- v4.2: backtest fixes, platforms, due
def daily(name, start, days, spend, results, **kw):
    out = []
    for i in range(days):
        r = {"name": name, "date": str(dt.date.fromisoformat(start) + dt.timedelta(days=i)), "spend": str(spend),
             "results": str(results[i] if isinstance(results, list) else results), "impressions": "5000", "clicks": "100"}
        r.update({k: str(v) for k, v in kw.items()})
        out.append(r)
    return out


def test_low_volume_is_judged_on_the_longer_window():
    rows = daily("slow", "2026-11-25", 16, 1000, [1, 0] * 8) + daily("busy", "2026-11-25", 16, 4000, 2)
    r = pmos.lights(cfg(), rows, as_of="2026-12-10")
    slow, busy = action(r, "slow"), action(r, "busy")
    assert slow["window_days"] == 14 and slow["spend"] == 14000 and slow["results"] == 7     # 25 Nov to 8 Dec
    assert busy["window_days"] == 7 and busy["spend"] == 28000 and busy["results"] == 14     # 2 to 8 Dec
    assert any("14 days" in n for n in r["notes"])


def test_longer_window_changes_its_mind_less():
    # a good ad set whose sales come in clumps: 6 sales every 14 days at 500 a day, well under break-even
    rows = daily("A", "2026-10-20", 56, 500, [2, 0, 0, 0, 0, 0, 1, 0, 0, 3, 0, 0, 0, 0] * 4)

    def calls(c):
        return [action(pmos.lights(c, rows, as_of=str(dt.date(2026, 11, 20) + dt.timedelta(days=i))), "A")["action"]
                for i in range(20)]

    def flips(xs):
        return sum(1 for x, y in zip(xs, xs[1:]) if x != y)

    short, long_ = calls(cfg(measurement__low_volume_results_per_week=0)), calls(cfg())
    assert flips(short) >= 4 and flips(long_) == 0 and set(long_) == {"SCALE"}, (short, long_)


def test_budget_cut_passes_inside_the_wait_but_a_raise_does_not():
    rows = [{"name": "cut", "current_budget": "3000", "new_budget": "2250", "last_change_date": "2026-12-07"},
            {"name": "raise", "current_budget": "500", "new_budget": "550", "last_change_date": "2026-12-07"}]
    r = pmos.change(cfg(), rows, as_of="2026-12-08")
    st = {x["name"]: x for x in r["changes"]}
    assert st["cut"]["status"] == "PASS" and any("cut" in w for w in st["cut"]["why"])
    assert st["raise"]["status"] == "BLOCK"


def test_small_orders_are_not_sales():
    orders = ORDERS + [{"order_id": "7", "customer": "F", "total": "649", "units": "1", "utm_source": "facebook"}]
    c = cfg(exclusions__min_order_value=2000); c["stack"]["checkout"]["hides_checkout_events"] = False
    r = pmos.reconcile(c, orders, platform_purchases=2, spend=10000)
    assert r["clean_orders"] == 3 and any("main product" in x["reason"] for x in r["excluded"])
    assert pmos.reconcile(cfg(), orders, platform_purchases=2, spend=10000)["clean_orders"] == 4   # no floor set
    a = action(pmos.lights(c, [row("A", 3000, 4, revenue=2600)]), "A")
    assert any(f.startswith("SMALL PURCHASES") for f in a["flags"])


def store(n, start="2026-12-02", total=5500):
    return [{"order_id": str(i), "customer": f"c{i}", "total": str(total), "units": "1",
             "created_at": str(dt.date.fromisoformat(start) + dt.timedelta(days=i % 7)) + "T10:00:00"} for i in range(n)]


def test_store_overrules_a_platform_pause_when_the_platform_misses_sales():
    rows = daily("A", "2026-11-25", 14, 2000, 0)                       # platform sees nothing: PAUSE on its own numbers
    assert action(pmos.lights(cfg(), rows, tracking="degraded", as_of="2026-12-08"), "A")["action"] == "CONFIRM PAUSE"
    r = pmos.lights(cfg(), rows, tracking="degraded", as_of="2026-12-08", store_rows=store(20, "2026-11-28"))
    a = action(r, "A")
    assert r["store_check"]["verdict"] == "earning" and r["store_check"]["store_results"] == 20
    assert a["action"] == "HOLD" and any(f.startswith("STORE OVERRULES PAUSE") for f in a["flags"])


def test_store_confirms_a_pause_and_overrules_a_scale():
    lose = daily("A", "2026-11-25", 14, 2000, 0)
    r = pmos.lights(cfg(), lose, tracking="degraded", as_of="2026-12-08", store_rows=store(2, "2026-11-28"))
    a = action(r, "A")
    assert r["store_check"]["verdict"] == "losing" and a["action"] == "PAUSE"
    assert any(f.startswith("STORE CONFIRMS PAUSE") for f in a["flags"])
    win = daily("B", "2026-11-25", 14, 2000, 2)                        # platform claims 28 sales at 1000 each
    assert action(pmos.lights(cfg(), win, tracking="degraded", as_of="2026-12-08"), "B")["action"] == "CONFIRM SCALE"
    r = pmos.lights(cfg(), win, tracking="degraded", as_of="2026-12-08", store_rows=store(3, "2026-11-28"))
    b = action(r, "B")
    assert b["action"] == "HOLD" and any(f.startswith("STORE OVERRULES SCALE") for f in b["flags"])


def test_store_never_proves_a_scale_and_stays_out_when_tracking_is_ok():
    win = daily("B", "2026-11-25", 14, 2000, 2)
    r = pmos.lights(cfg(), win, tracking="degraded", as_of="2026-12-08", store_rows=store(40, "2026-11-28"))
    assert action(r, "B")["action"] == "CONFIRM SCALE"                 # store sales include organic: a person confirms
    lose = daily("A", "2026-11-25", 14, 2000, 0)
    r = pmos.lights(cfg(), lose, tracking="ok", as_of="2026-12-08", store_rows=store(20, "2026-11-28"))
    assert action(r, "A")["action"] == "PAUSE" and r["store_check"]["verdict"] == "earning"


def test_store_check_uses_the_brand_exclusions():
    lose = daily("A", "2026-11-25", 14, 2000, 0)
    c = cfg(exclusions__min_order_value=2000)
    r = pmos.lights(c, lose, tracking="degraded", as_of="2026-12-08", store_rows=store(20, "2026-11-28", total=649))
    assert r["store_check"]["store_results"] == 0 and action(r, "A")["action"] == "PAUSE"


def test_empty_share_of_sales_does_not_crash():
    c = cfg()
    prods = c["economics"]["ecommerce"]["products"]
    prods[0]["share_of_sales"] = None
    if len(prods) == 1:
        assert not pmos.validate(c)[0] and pmos.econ(c)["lights"]["keep_at_or_below"] > 0
    prods.append(dict(prods[0], name="second", share_of_sales=None))
    errors, _ = pmos.validate(c)
    assert any("share_of_sales must sum to 1" in e for e in errors), errors


def decided(date, item, action, check_on="", outcome=""):
    return {"date": date, "item": item, "action": action, "check_on": check_on, "outcome": outcome}


def test_learn_judges_a_scale_that_held_and_one_that_did_not():
    c = cfg()
    be = pmos.econ(c)["lights"]["keep_at_or_below"]
    rows = (daily("winner", "2026-03-01", 14, be * 2, 4) + daily("loser", "2026-03-01", 14, be * 2, 0))
    r = pmos.learn(c, [decided("2026-03-05", "winner", "SCALE +20%", "2026-03-12"),
                       decided("2026-03-05", "[in] loser", "scale", "2026-03-12")], rows, as_of="2026-03-14")
    v = {j["item"]: j["verdict"] for j in r["judged"]}
    assert v == {"winner": "held", "loser": "did not hold"}, v
    assert r["summary"]["scale"] == {"good": 1, "bad": 1, "unclear": 0}
    assert len(r["outcome_rows"]) == 2 and r["outcome_rows"][0]["outcome_on"] == "2026-03-14"
    assert "too few" in r["lessons"][0]["lesson"] and r["lessons"][0]["suggest"] is None   # 2 calls teach nothing


def test_learn_waits_for_the_check_date_and_for_counted_days():
    c = cfg()
    rows = daily("a", "2026-03-01", 14, 500, 2)
    r = pmos.learn(c, [decided("2026-03-10", "a", "scale", "2026-03-20"),     # check date not reached
                       decided("2026-03-12", "a", "scale", "2026-03-13"),     # lag leaves under 3 counted days
                       decided("2026-03-05", "ghost", "scale", "2026-03-08"),  # no rows for it
                       decided("2026-03-05", "a", "new creative brief")], rows, as_of="2026-03-14")
    assert not r["judged"] and len(r["pending"]) == 3 and len(r["skipped"]) == 1, r
    assert "counted days" in r["pending"][1]["why"] and "no rows named" in r["pending"][2]["why"]


def test_learn_pause_followed_or_not_and_hold_outcomes():
    c = cfg()
    be = pmos.econ(c)["lights"]["keep_at_or_below"]
    stopped = daily("stopped", "2026-03-01", 5, 900, 0)                                  # no spend after 5 Mar
    running = daily("running", "2026-03-01", 14, 900, 0)
    better = daily("better", "2026-03-01", 5, be * 2, 0) + daily("better", "2026-03-06", 9, be * 2, 4)
    r = pmos.learn(c, [decided("2026-03-05", "stopped", "PAUSE"), decided("2026-03-05", "running", "pause"),
                       decided("2026-03-05", "better", "HOLD"), decided("2026-03-05", "running", "hold")],
                   stopped + running + better, as_of="2026-03-14")
    v = [(j["item"], j["kind"], j["verdict"]) for j in r["judged"]]
    assert v == [("stopped", "pause", "followed"), ("running", "pause", "not followed"),
                 ("better", "hold", "recovered"), ("running", "hold", "still losing")], v


def test_learn_draws_a_lesson_only_from_enough_calls_and_never_judges_twice():
    c = cfg()
    be = pmos.econ(c)["lights"]["keep_at_or_below"]
    rows, dec = [], []
    for i in range(5):
        rows += daily(f"s{i}", "2026-03-01", 14, be * 2, 0 if i < 3 else 4)
        dec.append(decided("2026-03-05", f"s{i}", "scale"))
    r = pmos.learn(c, dec, rows, as_of="2026-03-14")
    les = r["lessons"][0]
    assert "3 of 5 scale calls did not hold" in les["lesson"] and "scale_step_max" in les["suggest"], les
    assert "never changes a rule" in r["note"]
    for d_, o in zip(dec, r["outcome_rows"]):                 # outcomes written back to the log
        d_["outcome"] = o["outcome"]
    again = pmos.learn(c, dec, rows, as_of="2026-03-20")
    assert not again["outcome_rows"] and again["summary"]["scale"] == {"good": 2, "bad": 3, "unclear": 0}
    assert again["lessons"][0]["lesson"] == les["lesson"]     # the score is kept, nothing is counted twice
    assert pmos.econ(c) == pmos.econ(cfg())                    # learning changed no rule


# ---- notes adapted from the open-source Marketing Skills (MIT). Each is a note: none may change a call.
def test_trend_note_compares_with_earlier_windows_and_changes_no_call():
    now = daily("T", "2026-12-02", 9, 4000, 2)                       # this window: cost 2000
    past = daily("T", "2026-10-07", 56, 4000, 4)                     # eight windows before: cost 1000
    with_past = action(pmos.lights(cfg(), past + now, as_of="2026-12-10"), "T")
    alone = action(pmos.lights(cfg(), now, as_of="2026-12-10"), "T")
    assert with_past["trend"] == {"periods": 8, "usual_cpa": 1000.0, "change": 1.0}, with_past["trend"]
    assert any(f.startswith("TREND:") and "above" in f for f in with_past["flags"])
    assert alone["trend"]["usual_cpa"] is None and not any(f.startswith("TREND") for f in alone["flags"])
    assert with_past["action"] == alone["action"] and with_past["why"] == alone["why"]
    steady = action(pmos.lights(cfg(), daily("T", "2026-10-07", 65, 4000, 4), as_of="2026-12-10"), "T")
    assert steady["trend"]["change"] == 0 and not any(f.startswith("TREND") for f in steady["flags"])
    few = action(pmos.lights(cfg(), daily("T", "2026-11-11", 21, 4000, 4) + now, as_of="2026-12-10"), "T")
    assert few["trend"] == {"periods": 3, "usual_cpa": None, "change": None}                  # 3 windows is not enough


def test_too_many_for_the_budget_is_a_note_only():
    many = [r for i in range(10) for r in daily(f"a{i}", "2026-12-02", 9, 200, 0)]
    r = pmos.lights(cfg(), many, as_of="2026-12-10")
    assert r["account"]["can_feed"] == {"running": 10, "ceiling": 7, "daily_spend": 2000.0}, r["account"]["can_feed"]
    assert any(n.startswith("TOO MANY FOR THE BUDGET") for n in r["notes"])
    fed = [r for i in range(3) for r in daily(f"a{i}", "2026-12-02", 9, 2000, 0)]
    few = pmos.lights(cfg(), fed, as_of="2026-12-10")
    assert few["account"]["can_feed"]["running"] == 3 and not any("TOO MANY" in n for n in few["notes"])
    solo = pmos.lights(cfg(), many[:9], as_of="2026-12-10")            # the same item judged alone gets the same call
    assert action(r, "a0")["action"] == action(solo, "a0")["action"]


def test_frequency_limit_follows_the_audience_and_cold_keeps_its_limit():
    def flags(freq, c=None, **kw):
        r = pmos.lights(c or cfg(), [dict(row("A", 3000, 3, frequency=freq), **kw)])
        return action(r, "A")
    assert any("NEW CREATIVE" in f for f in flags(5)["flags"])                                # no audience given: cold, 3
    assert any("NEW CREATIVE" in f for f in flags(5, audience="Prospecting")["flags"])
    assert not any("NEW CREATIVE" in f for f in flags(5, audience="Retargeting 30d")["flags"])
    warm = flags(7, audience="warm")
    assert warm["audience"] == "warm" and any("over 6 (warm audience limit)" in f for f in warm["flags"])
    assert not any("NEW CREATIVE" in f for f in flags(7, audience="customer list")["flags"])   # small: 8
    own = cfg(guardrails__kill_rules__max_frequency_warm=4)
    assert any("over 4" in f for f in flags(5, own, audience="warm")["flags"])
    assert flags(5)["action"] == flags(5, audience="warm")["action"]
    assert pmos.frequency_limits(cfg(guardrails__kill_rules__max_frequency=9))["warm"] == 9    # never under cold


def test_rollback_warns_before_the_check_date_and_judges_nothing():
    c = cfg()
    target = pmos.econ(c)["lights"]["scale_at_or_below"]
    rows = (daily("winner", "2026-03-01", 14, target, 2) + daily("loser", "2026-03-01", 14, target, 0)
            + daily("dear", "2026-03-01", 14, target * 2, 1))
    r = pmos.learn(c, [decided("2026-03-05", n, "scale", "2026-03-19") for n in ("winner", "loser", "dear")],
                   rows, as_of="2026-03-12")
    assert r["judged"] == [] and len(r["pending"]) == 3                 # nothing is judged before its check date
    back = {x["item"]: x for x in r["rollbacks"]}
    assert set(back) == {"loser", "dear"}, back
    assert back["dear"]["cost_per_result"] == target * 2 and back["dear"]["limit"] == target * 1.5
    assert back["loser"]["cost_per_result"] is None and "20 to 30 percent" in back["loser"]["do"]
    assert "ROLL BACK loser" in pmos.md_learn(r) and "Owner decides" in pmos.md_learn(r)
    early = pmos.learn(c, [decided("2026-03-05", "loser", "scale", "2026-03-19")], rows, as_of="2026-03-08")
    assert early["rollbacks"] == []                                                           # too few counted days
    hold = pmos.learn(c, [decided("2026-03-05", "loser", "hold", "2026-03-19")], rows, as_of="2026-03-12")
    assert hold["rollbacks"] == []                                                            # only a raise is rolled back


def test_audit_keeps_coverage_and_health_apart():
    checks = pmos.audit_template(cfg())
    none = pmos.audit(cfg(), [])
    assert none["coverage"] == 0 and none["health"] is None and none["score"] == 0 and none["gate1"] == "FAIL"
    assert "too little" in pmos.md_audit(none)
    full = pmos.audit(cfg(), [{"id": c["id"], "status": "pass"} for c in checks])
    assert full["coverage"] == 100 and full["health"] == 100 and full["score"] == 100
    low = [c for c in checks if c["severity"] == "low"]
    part = pmos.audit(cfg(), [{"id": c["id"], "status": "pass"} for c in checks if c["severity"] != "low"])
    assert low and part["health"] == 100 and part["coverage"] == part["score"] < 100          # unknown is not a fail in health
    assert part["gate1"] == "PASS"
    bad = pmos.audit(cfg(), [{"id": c["id"], "status": "fail" if c["severity"] == "low" else "pass"} for c in checks])
    assert bad["coverage"] == 100 and bad["health"] == bad["score"] == part["score"]          # a real fail lowers health
    thin = pmos.audit(cfg(), [{"id": c["id"], "status": "pass"} for c in checks[:5]])
    assert thin["coverage"] < pmos.AUDIT_MIN_COVERAGE and thin["health"] is None


# ---- lessons from a real first month of a small brand
TWO = [{"name": "Soap", "price": 1000, "unit_cost_all_in": 500, "share_of_sales": 0.7},
       {"name": "Festive Pack", "price": 3000, "unit_cost_all_in": 1200, "share_of_sales": 0.3}]


def test_cancelled_orders_lower_break_even():
    base = pmos.econ(cfg())["breakeven_cpa"]
    half = pmos.econ(cfg(economics__ecommerce__cancel_rate=0.5))
    assert abs(half["breakeven_cpa"] - base * 0.5) < 0.02, (half["breakeven_cpa"], base)
    assert half["leakage"]["cancelled_orders_share"] == 0.5 and half["leakage"]["kept_orders_share"] == 0.5
    cost = pmos.econ(cfg(economics__ecommerce__cancel_rate=0.5, economics__ecommerce__cancel_cost_per_order=100))
    assert abs(cost["breakeven_cpa"] - (base * 0.5 - 50)) < 0.02
    assert pmos.econ(cfg())["leakage"]["cancelled_orders_share"] == 0                      # nothing set: nothing changes
    assert any("cancel_rate" in x for x in pmos.validate(cfg(economics__ecommerce__cancel_rate=1.5))[0])


def test_reconcile_reports_cancelled_share_and_warns_when_the_brand_file_misses_it():
    rows = [{"order_id": str(i), "total": "5500", "status": "cancelled" if i < 6 else "paid", "utm_source": "facebook"}
            for i in range(12)]
    r = pmos.reconcile(cfg(), rows, platform_purchases=6)
    assert r["clean_orders"] == 6 and r["cancelled_orders"] == 6 and r["cancelled_share"] == 0.5
    assert "6 of 12 orders were cancelled" in r["warnings"][0] and "cancel_rate" in r["warnings"][0]
    known = pmos.reconcile(cfg(economics__ecommerce__cancel_rate=0.5), rows, platform_purchases=6)
    assert known["cancelled_share"] == 0.5 and "warnings" not in known
    assert "cancelled_share" not in pmos.reconcile(cfg(), rows[6:], platform_purchases=6)


def test_each_product_has_its_own_break_even_and_is_judged_on_it():
    one = pmos.econ(cfg())
    assert len(one["by_product"]) == 1 and one["by_product"][0]["keep_at_or_below"] == one["lights"]["keep_at_or_below"]
    c = cfg(economics__ecommerce__products=TWO, guardrails__target_cpa=None)
    e = pmos.econ(c)
    soap, pack = e["by_product"]
    assert soap["keep_at_or_below"] < e["lights"]["keep_at_or_below"] < pack["keep_at_or_below"]
    assert abs(0.7 * soap["breakeven_cpa"] + 0.3 * pack["breakeven_cpa"] - e["breakeven_cpa"]) < 0.05
    assert abs(soap["scale_at_or_below"] / soap["keep_at_or_below"] - 0.8) < 0.001         # same margin rule per product
    spend = round(soap["keep_at_or_below"] * 4.5)                                           # 3 results: cost 1.5 x soap line

    def call(**kw):
        return action(pmos.lights(c, [dict(row("A", spend, 3), **kw)]), "A")
    as_soap, as_pack, plain, odd = call(product="soap"), call(product="NIV festive pack ad"), call(), call(product="Oil")
    assert as_soap["action"] in ("HOLD", "PAUSE") and as_pack["action"] == "SCALE", (as_soap["action"], as_pack["action"])
    assert as_soap["breakeven"] == soap["keep_at_or_below"] and as_pack["breakeven"] == pack["keep_at_or_below"]
    assert any("judged as Festive Pack" in f for f in as_pack["flags"])
    assert plain["breakeven"] == e["lights"]["keep_at_or_below"] and plain["product"] is None
    assert odd["action"] == plain["action"] and any("not in the brand file" in f for f in odd["flags"])
    r = pmos.lights(c, [dict(row("A", spend, 3), product="soap")])
    assert r["account"]["breakeven_cpa"] == e["lights"]["keep_at_or_below"]                 # the account stays blended
    loose = pmos.econ(cfg(economics__ecommerce__products=TWO, guardrails__target_cpa=5000))  # an owner target above break-even
    assert all(p["scale_at_or_below"] <= p["keep_at_or_below"] for p in loose["by_product"])  # never lifts a product's scale line


def test_a_product_that_loses_money_is_never_scaled():
    bad = [dict(TWO[0], unit_cost_all_in=300), dict(TWO[1], unit_cost_all_in=2400)]
    c = cfg(economics__ecommerce__products=bad, economics__ecommerce__shipping_cost_per_order=300)
    e = pmos.econ(c)
    assert e["breakeven_cpa"] > 0 and e["by_product"][1].get("loses_money_before_ads") and "keep_at_or_below" not in e["by_product"][1]
    a = action(pmos.lights(c, [dict(row("A", 100, 5), product="Festive Pack")]), "A")
    assert a["action"] == "PAUSE" and any("loses money before ads" in f for f in a["flags"])
    assert action(pmos.lights(c, [dict(row("A", 100, 5), product="Soap")]), "A")["action"] in ("SCALE", "KEEP")


def test_new_items_show_early_signals_without_a_call():
    c = cfg()
    line = pmos.econ(c)["lights"]["pause_if_no_result_after_spend"]
    old = daily("old", "2026-12-01", 10, 3000, 2)
    new = daily("new", "2026-12-10", 1, line + 100, 0, add_to_cart=0, landing_page_views=22)
    r = pmos.lights(c, old + new, as_of="2026-12-10")
    n = action(r, "new")
    assert n["action"] == "TOO NEW" and n["spend"] == line + 100 and "held back" in n["why"]
    assert any(f.startswith("EARLY STOP") and "owner may stop" in f for f in n["flags"])
    assert any(f.startswith("TOO FEW VISITS") and "22 visits" in f and "about 38" in f for f in n["flags"])
    assert action(r, "old")["action"] == action(pmos.lights(c, old, as_of="2026-12-10"), "old")["action"]
    busy = daily("new", "2026-12-10", 1, 500, 0, add_to_cart=0, landing_page_views=60)
    b = action(pmos.lights(c, old + busy, as_of="2026-12-10"), "new")
    assert any(f.startswith("NO CART ADDS") and "60 visits" in f for f in b["flags"])
    assert not any(f.startswith("EARLY STOP") for f in b["flags"])                          # under the spend line
    sold = daily("new", "2026-12-10", 1, line + 100, 1, add_to_cart=0, landing_page_views=60)
    assert action(pmos.lights(c, old + sold, as_of="2026-12-10"), "new")["flags"] == []     # a sale ends the worry
    nocol = daily("new", "2026-12-10", 1, 500, 0)
    assert action(pmos.lights(c, old + nocol, as_of="2026-12-10"), "new")["flags"] == []    # no cart column: no cart flag
    assert "TOO NEW" in pmos.md_lights(r)


def test_test_size_says_when_a_split_test_cannot_tell():
    c = cfg()
    be = pmos.econ(c)["lights"]["keep_at_or_below"]
    small = pmos.test_size(c, daily_budget=be, days=5)                                     # about 5 results an arm
    assert small["verdict"] == "too small" and small["expected_results_per_arm"] == 5.0
    assert small["smallest_difference_it_can_see"] > 1 and "tie or like luck" in small["why"]
    big = pmos.test_size(c, daily_budget=be * 10, days=14)
    assert big["verdict"] == "can read" and big["smallest_difference_it_can_see"] <= 0.5
    d = small["days_needed_to_see"]
    assert d["30%"] > d["50%"] > d["100%"] > 5
    assert small["total_spend"] == round(be * 5 * 2, 2)
    two = cfg(economics__ecommerce__products=TWO)
    assert (pmos.test_size(two, 1000, 5, product="Festive Pack")["cost_per_result_used"]
            > pmos.test_size(two, 1000, 5, product="Soap")["cost_per_result_used"])


def test_client_update_is_built_from_the_log():
    c = cfg()
    log = [decided("2026-12-18", "Soap", "launched at 600 a day"),
           dict(decided("2026-12-19", "[in] Scalp oil", "PAUSE", "2026-12-26"), number_behind_it="904 spent, no sale"),
           decided("2026-12-19", "Soap", "raise to 750", "2026-12-22", outcome="held")]
    t = pmos.client_update(c, log, today="2026-12-21")
    assert f"{pmos.econ(c)['lights']['keep_at_or_below']:.0f}" in t and "**2026-12-19**" in t
    assert "- Scalp oil: PAUSE (904 spent, no sale)" in t and "[in]" not in t
    assert "## Coming up" in t and "| 2026-12-26 | Scalp oil" in t and "2026-12-22 |" not in t   # judged calls are not waiting
    assert "raise to 750 -> held" in t
    assert "Nothing is logged yet" in pmos.client_update(c, [], today="2026-12-21")


def test_a_recording_tool_fills_the_analytics_step():
    c = cfg()
    pmos.setup_record(c, "analytics", "Clarity", "connected", account="proj", evidence="93% phone")
    step = [x for x in pmos.setup(c)["steps"] if x["id"] == "analytics"][0]
    assert step["status"] == "done" and step["providers"][0]["provider"] == "clarity"


def test_memory_is_an_optional_setup_step():
    c = cfg()
    assert "memory" in pmos.SETUP_IDS and "memory" in pmos.setup(c)["optional_open"]
    pmos.setup_record(c, "memory", "Google Sheets", "connected", account="sheet-id", evidence="tabs decisions, runs")
    s = [x for x in pmos.setup(c)["steps"] if x["id"] == "memory"][0]
    assert s["status"] == "done" and not s["required"]


def test_google_rule_set_differs_from_meta():
    assert pmos.platform_of("Google Ads") == "google" and pmos.platform_of(None, [{"platform": "google"}]) == "google"
    assert pmos.platform_of(None, [{"platform": "google"}, {"platform": "meta"}]) == "meta"
    assert pmos.decision_cfg(cfg())["min_hours_between_budget_changes"] == 72
    assert pmos.decision_cfg(cfg(), "google")["min_hours_between_budget_changes"] == 168
    assert pmos.measure_cfg(cfg(), "google")["attribution_lag_days"] == 3
    c = cfg(decision__platforms={"google": {"min_hours_between_budget_changes": 96}})
    assert pmos.decision_cfg(c, "google")["min_hours_between_budget_changes"] == 96
    rows = [{"name": "G", "platform": "google", "current_budget": "500", "new_budget": "550", "last_change_date": "2026-12-04"},
            {"name": "M", "platform": "meta", "current_budget": "500", "new_budget": "550", "last_change_date": "2026-12-04"}]
    st = {x["name"]: x["status"] for x in pmos.change(cfg(), rows, as_of="2026-12-08")["changes"]}
    assert st["G"] == "BLOCK" and st["M"] == "PASS"                    # 96h: past Meta's wait, inside Google's


def test_google_lights_lag_learning_and_budget_limited():
    rows = daily("Search", "2026-11-20", 21, 1500, 2, platform="google", lost_impression_share_budget="0.35")
    r = pmos.lights(cfg(), rows, as_of="2026-12-10")
    a = action(r, "Search")
    assert r["platform"] == "google" and any("last 3 days" in n for n in r["notes"])
    assert a["action"] == "SCALE" and any(f.startswith("BUDGET LIMITED") for f in a["flags"])
    assert not any(f.startswith("LEARNING LIMITED") for f in a["flags"])          # 14 a week clears Google's 7
    m = action(pmos.lights(cfg(), [dict(x, platform="meta") for x in rows], as_of="2026-12-10"), "Search")
    assert any(f.startswith("LEARNING LIMITED") for f in m["flags"]) and not any(f.startswith("BUDGET") for f in m["flags"])
    assert "| Campaign |" in pmos.md_lights(r)


def test_enterprise_example_passes_gate0():
    c = pmos.load(os.path.join(HERE, "..", "bundle", "server", "examples", "example-enterprise.yaml"))
    assert pmos.validate(c)[0] == [] and pmos.shape(c)["shape"] == "enterprise"
    assert pmos.econ(pmos.resolve(c, "eu-meta"))["breakeven_cpa"] < 100 < pmos.econ(pmos.resolve(c, "india-meta"))["breakeven_cpa"]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for f in fns:
        try:
            f()
            print("PASS", f.__name__)
        except Exception as ex:  # noqa: BLE001
            failed += 1
            print("FAIL", f.__name__, "->", repr(ex))
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)
