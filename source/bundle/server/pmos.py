#!/usr/bin/env python3
"""Performance Marketing OS engine (v4.2).

Every command runs Gate 0 (config validation) first and refuses to compute on a broken config.

Commands
  validate  <brand.yaml>                         Gate 0: errors block everything, warnings are listed
  econ      <brand.yaml>                         Contribution, break-even, lights, cap, and every assumption made
  cap       <brand.yaml>                         Safe total daily budget under the hard cap
  reconcile <brand.yaml> <orders.csv> [--platform-purchases N] [--spend X] [--channel meta]
                                                 Clean store orders with exclusions, MER, tracking status
  lights    <brand.yaml> <adsets.csv> [--tracking ok|degraded|broken] [--as-of YYYY-MM-DD]
                                                 Decide per ad set with confidence bounds and gates
  change    <brand.yaml> <changes.csv> [--as-of YYYY-MM-DD]
                                                 Change control for budget edits: PASS / BLOCK / NEEDS_OWNER
  pacing    <brand.yaml> <daily_spend.csv>       Cap breaches and month projection
  audit-template <brand.yaml> [out.csv]          Hygiene checklist filtered to this brand's model and stack
  audit     <brand.yaml> <results.csv>           Hygiene score by area; any failing or unknown blocker fails Gate 1
  stage     <brand.yaml> [--audit results.csv] [--creators creators.csv]
                                                 Growth ladder G1-G5: where the brand is, what is unmet, budget plan
  plan      <brand.yaml> [--stage G1..G5] [--budget X]
                                                 Monthly budget split by stage and capital tier, capped by the daily cap
  creators  <brand.yaml> <creators.csv> [--as-of YYYY-MM-DD]
                                                 Creator program: cost per 75% viewer, ad-rights status, rights blockers
  portfolio <brand1.yaml> [brand2.yaml ...]      Agency view across brands
  ads       <brand.yaml> <ads.csv> [--tracking ..] [--as-of ..] [--audience adset=size ...]
                                                 Creatives inside ad sets: GRADUATE / KEEP / UNDERTESTED / RETIRE / KILL

  setup     <brand.yaml> [--surface claude|chatgpt|app]
                                                 Setup checklist: required and optional connections, what is open
  inputs    <brand.yaml> [--surface ..]          Numbers still missing, as questions with options; store-readable ones marked
  units     <brand.yaml>                         How the brand is run (solo, agency, enterprise) and its units
  request   <brand.yaml> <requests.jsonl> --actor NAME --kind "..." --item "..." [--amount X] [--detail "..."]
                                                 Ask for an owner-only action; approved on the spot for a solo owner
  decide    <brand.yaml> <requests.jsonl> --actor NAME --id R0001 --decision approve|reject [--note "..."]
  requests  <brand.yaml> <requests.jsonl>        Every request and its status

Brands with units: add --unit <id> to any command. lights, ads, change, reconcile, plan and request need it.
change takes --approvals <requests.jsonl>; a row's approval_id then turns NEEDS_OWNER into APPROVED.
Add --md to setup, lights, reconcile, audit, change, pacing, stage, creators, portfolio for a markdown report.
Needs PyYAML (pip install pyyaml --break-system-packages).
"""
import copy
import csv
import datetime as dt
import json
import math
import os
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML missing: pip install pyyaml --break-system-packages")

HERE = os.path.dirname(os.path.abspath(__file__))


def _find(*parts):
    for base in (HERE, os.path.join(HERE, "..")):
        p = os.path.join(base, *parts)
        if os.path.exists(p):
            return os.path.normpath(p)
    return os.path.normpath(os.path.join(HERE, *parts))


CHECKS = os.environ.get("PMOS_CHECKS") or _find("checks", "hygiene.yaml")
TEMPLATE = _find("templates", "brand-config-template.yaml") if os.path.exists(_find("templates", "brand-config-template.yaml")) \
    else _find("references", "brand-config-template.yaml")

RESULT_NAME = {"ecommerce": "sale", "lead_gen": "lead", "app": "install",
               "local_service": "enquiry", "subscription": "trial"}
MODELS = set(RESULT_NAME)
TRACKING = ("ok", "degraded", "broken", "unknown")

DEFAULT_DECISION = {
    "scale_confidence": 0.70,      # how sure we must be that an ad set is at or below break-even to scale
    "pause_confidence": 0.85,      # how sure we must be that it is above break-even to pause
    "min_results_to_scale": 3,
    "max_test_spend_multiple": 3.0,  # inconclusive and above break-even after this spend -> pause
    "hold_multiple": 1.5,
    "scale_step_max": 0.20,
    "graduate_min_results": 5,       # creative-level: proven winner needs at least this many results
    "graduate_min_share": 0.25,      # and at least min(this, 2 / number of ads) of its ad set's results
    "graduate_min_audience": 50000,  # below this, iterate inside the same ad set instead of splitting the audience
    "undertested_spend_multiple": 0.5,  # ad spend below this x break-even = Meta never really tested it
    "min_hours_between_budget_changes": 72,
    "min_budget_share": 0.05,
    "learning_events_per_week": 50,
}
DEFAULT_MEASUREMENT = {
    "attribution_lag_days": 2,
    "judge_window_days": 7,
    "reconcile_tolerance": 0.25,
    "reconcile_max_age_days": 7,
    "max_no_referrer_share": 0.5,
    "low_volume_results_per_week": 10,   # under this, 7 days is too noisy: judge on the longer window
    "low_volume_window_days": 14,
}
# What differs by ad platform. A brand overrides any of it under decision.platforms.<name> or
# measurement.platforms.<name>. Meta is the base set.
PLATFORMS = ("meta", "google")
PLATFORM_DECISION = {
    "meta": {},
    "google": {
        "learning_events_per_week": 7,              # Smart Bidding wants about 30 conversions in 30 days
        "min_hours_between_budget_changes": 168,    # a budget change restarts about a week of learning
    },
}
PLATFORM_MEASUREMENT = {
    "meta": {},
    "google": {"attribution_lag_days": 3},          # conversions are dated to the click and arrive later
}
PLATFORM_WORDS = {
    "meta": {"learning": "consolidate ad sets or optimise one step higher", "unit": "ad set"},
    "google": {"learning": "merge campaigns, or bid on a step that happens more often, until there are about 30 conversions in 30 days",
               "unit": "campaign"},
}


class GateError(SystemExit):
    pass


# ----------------------------------------------------------------------------- helpers
def load(path):
    with open(path) as f:
        return yaml.safe_load(f) or {}


def g(d, *keys, default=None):
    for k in keys:
        if not isinstance(d, dict) or d.get(k) is None:
            return default
        d = d[k]
    return d


def num(row, key, default=0.0):
    v = row.get(key)
    if v is None:
        return default
    v = str(v).strip().replace(",", "").replace("₹", "").replace("$", "")
    if v == "" or v.lower() in ("na", "n/a", "-", "none", "null"):
        return default
    return float(v)


def parse_date(s):
    s = str(s).strip()[:10]
    return dt.date.fromisoformat(s)


def platform_of(platform=None, rows=None, cfg=None):
    """The ad platform a call is about: the argument, then a 'platform' column that agrees on every row, then the
    unit's channel, then meta."""
    p = _norm(platform) if platform else ""
    if not p and rows:
        seen = {_norm(r.get("platform")) for r in rows if r.get("platform")}
        if len(seen) == 1:
            p = seen.pop()
    if not p and cfg:
        p = _norm(g(cfg, "_unit", "channel"))
    p = {"facebook": "meta", "instagram": "meta", "fb": "meta", "adwords": "google", "google ads": "google",
         "google_ads": "google", "gads": "google"}.get(p, p)
    return p if p in PLATFORMS else "meta"


def _with_platform(base, own, defaults, platform):
    d = dict(base)
    d.update({k: v for k, v in (own or {}).items() if v is not None and k != "platforms"})
    if platform:
        d.update(defaults.get(platform, {}))
        d.update({k: v for k, v in (g(own or {}, "platforms", platform) or {}).items() if v is not None})
    return d


def decision_cfg(cfg, platform=None):
    return _with_platform(DEFAULT_DECISION, cfg.get("decision"), PLATFORM_DECISION, platform)


def effective_tracking(cfg):
    """Tracking status as the gates see it: a reconcile older than the max age counts as unknown."""
    ts = g(cfg, "measurement", "tracking_status", default="unknown")
    lr = g(cfg, "measurement", "last_reconciled")
    if not lr or (dt.date.today() - parse_date(lr)).days > measure_cfg(cfg)["reconcile_max_age_days"]:
        return "unknown"
    return ts


def measure_cfg(cfg, platform=None):
    return _with_platform(DEFAULT_MEASUREMENT, cfg.get("measurement"), PLATFORM_MEASUREMENT, platform)


# ----------------------------------------------------------------------------- scale: units, people, approvals
# One system for a solo founder, an agency and an enterprise team. Nothing here is a mode switch:
# a brand with no units, no team and one person behaves exactly as before.
UNIT_META = ("id", "name", "market", "channel", "notes")
UNIT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
ROLES = ("owner", "approver", "marketer", "analyst")


def _merge(base, over):
    """Deep-merge dicts. Lists and scalars in `over` replace the base value."""
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            out[k] = _merge(base.get(k), v)
        return out
    return copy.deepcopy(over)


def units_of(cfg):
    us = cfg.get("units")
    return [u for u in us if isinstance(u, dict)] if isinstance(us, list) else []


def unit_ids(cfg):
    return [str(u.get("id")) for u in units_of(cfg)]


def resolve(cfg, unit=None):
    """The config one unit runs on: everything from the brand, with the unit's own sections on top."""
    if not unit:
        return cfg
    u = next((x for x in units_of(cfg) if str(x.get("id")) == str(unit)), None)
    if u is None:
        raise GateError(f"no unit '{unit}' in this brand. Units: {', '.join(unit_ids(cfg)) or 'none'}")
    out = copy.deepcopy({k: v for k, v in cfg.items() if k != "units"})
    for k, v in u.items():
        if k not in UNIT_META:
            out[k] = _merge(out.get(k), v)
    out["_unit"] = {k: u.get(k) for k in UNIT_META if u.get(k) is not None}
    return out


def _norm(s):
    return str(s or "").strip().lower()


def shape(cfg):
    """How the brand is run, read from the config: solo, agency or enterprise."""
    p = cfg.get("people") or {}
    team = [t for t in (p.get("team") or []) if isinstance(t, dict)]
    n_units = len(units_of(cfg))
    owner, marketer = _norm(p.get("owner")), _norm(p.get("marketer"))
    one_person = bool(owner) and marketer in ("", owner) and not team
    kind = "enterprise" if (n_units or team) else "solo" if one_person else "agency"
    sa = g(cfg, "approvals", "self_approval")
    four_eyes = (kind != "solo") if sa is None else (not sa)
    return {"shape": kind, "units": n_units, "team": len(team), "four_eyes": four_eyes}


def role_of(cfg, actor):
    """(role, unit scope) for a named person. Scope None means every unit."""
    a = _norm(actor)
    if not a:
        return None, None
    p = cfg.get("people") or {}
    if a == _norm(p.get("owner")):
        return "owner", None
    for t in p.get("team") or []:
        if isinstance(t, dict) and a == _norm(t.get("name")):
            return t.get("role"), (t.get("units") or None)
    if a == _norm(p.get("marketer")):
        return "marketer", None
    return None, None


def can(cfg, actor, action, unit=None):
    """May this person do this? action: write | approve. Returns (allowed, reason).

    Names are only enforced once the brand lists a team, so a solo founder never has to set one up.
    This guards against mistakes between colleagues. It is not security: anyone who can edit the files can bypass it."""
    team = g(cfg, "people", "team") or []
    role, scope = role_of(cfg, actor)
    if not team:
        if action == "approve" and _norm(actor) and role not in ("owner", "approver"):
            return False, f"{actor} is not the owner; only people.owner approves for this brand"
        return True, role or "unlisted"
    if not _norm(actor):
        return False, "this brand lists a team: set your name in the extension settings (PMOS_USER) so the record shows who did what"
    if role is None:
        return False, f"{actor} is not in people.team for this brand"
    if scope and unit and str(unit) not in [str(s) for s in scope]:
        return False, f"{actor} works on {', '.join(str(s) for s in scope)}, not on unit {unit}"
    if action == "approve" and role not in ("owner", "approver"):
        return False, f"{actor} is a {role}; approving needs an owner or approver"
    if action == "write" and role == "analyst":
        return False, f"{actor} is an analyst (read only)"
    return True, role


def requests_load(path):
    """Requests keyed by id, in order. The file is append-only: the last line for an id is its current state."""
    out = {}
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    r = json.loads(line)
                    out[r["id"]] = r
    return out


def requests_append(path, rec):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def request_status(rec, today=None):
    today = parse_date(today) if today else dt.date.today()
    if rec.get("status") in ("pending", "approved") and rec.get("expires") and parse_date(rec["expires"]) < today:
        return "expired"
    return rec.get("status")


def request_new(cfg, existing, actor, kind, item, detail="", amount=None, unit=None, today=None):
    """Ask for an owner-only action. Where one person owns the money and runs the ads it is approved on the spot
    and still recorded; everywhere else it waits for a second person."""
    today = parse_date(today) if today else dt.date.today()
    allowed, why = can(cfg, actor, "write", unit)
    if not allowed:
        raise GateError(why)
    if not str(kind or "").strip() or not str(item or "").strip():
        raise GateError("a request needs a kind (what sort of change) and an item (what it applies to)")
    sh = shape(cfg)
    if sh["four_eyes"] and not _norm(actor):
        raise GateError("this brand needs a second person to approve: set your name in the extension settings "
                        "(PMOS_USER) so the request shows who asked")
    valid = int(g(cfg, "approvals", "request_valid_days", default=7))
    rec = {"id": "R%04d" % (len(existing) + 1), "date": str(today), "requested_by": str(actor or "").strip(),
           "unit": unit or None, "kind": str(kind).strip(), "item": str(item).strip(), "detail": detail or "",
           "amount": None if amount in (None, "") else float(amount), "status": "pending",
           "expires": str(today + dt.timedelta(days=valid)), "decided_by": None, "decided_on": None, "note": ""}
    role, _ = role_of(cfg, actor)
    if not sh["four_eyes"] and (sh["shape"] == "solo" or role in ("owner", "approver")):
        rec.update({"status": "approved", "decided_by": rec["requested_by"] or g(cfg, "people", "owner"),
                    "decided_on": str(today), "note": "self-approved: this person owns the money"})
    return rec


def request_decide(cfg, rec, actor, decision, note="", today=None):
    today = parse_date(today) if today else dt.date.today()
    decision = _norm(decision)
    if decision not in ("approve", "reject"):
        raise GateError("decision must be approve or reject")
    st = request_status(rec, today)
    if st != "pending":
        raise GateError(f"request {rec['id']} is {st}, not pending" + ("; open a new one" if st == "expired" else ""))
    if not _norm(actor):
        raise GateError("set your name in the extension settings (PMOS_USER) before approving")
    allowed, why = can(cfg, actor, "approve", rec.get("unit"))
    if not allowed:
        raise GateError(why)
    if shape(cfg)["four_eyes"] and _norm(actor) == _norm(rec.get("requested_by")):
        raise GateError(f"{actor} asked for this; a second person has to decide it")
    out = dict(rec)
    out.update({"status": "approved" if decision == "approve" else "rejected", "decided_by": str(actor).strip(),
                "decided_on": str(today), "note": note or ""})
    return out


def _approval_for(row, approved, unit, today):
    """The approved request a budget row points at, or (None, reason)."""
    rid = (row.get("approval_id") or "").strip()
    if not rid:
        return None, None
    rec = (approved or {}).get(rid)
    if not rec:
        return None, f"approval {rid} not found"
    st = request_status(rec, today)
    if st != "approved":
        return None, f"approval {rid} is {st}"
    if (rec.get("unit") or None) != (unit or None):
        return None, f"approval {rid} is for unit {rec.get('unit') or 'brand'}, not {unit or 'brand'}"
    if _norm(rec.get("item")) not in ("*", _norm(row.get("name"))):
        return None, f"approval {rid} is for '{rec.get('item')}', not '{row.get('name')}'"
    if rec.get("amount") is not None and num(row, "new_budget") > float(rec["amount"]) + 0.01:
        return None, f"approval {rid} covers up to {float(rec['amount']):.0f}, not {num(row, 'new_budget'):.0f}"
    return rec, None


# ----------------------------------------------------------------------------- Poisson bounds
def _pois_cdf(k, lam):
    if lam <= 0:
        return 1.0
    total, logp = 0.0, -lam
    for i in range(0, int(k) + 1):
        if i > 0:
            logp += math.log(lam) - math.log(i)
        total += math.exp(logp)
    return min(total, 1.0)


def _bisect(f, lo, hi, target, increasing):
    for _ in range(200):
        mid = (lo + hi) / 2
        v = f(mid)
        if (v < target) == increasing:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def share_of(p, prods):
    """A product's share of sales. Empty or missing: the whole of it for a single product, none otherwise."""
    v = p.get("share_of_sales")
    return float(v) if v not in (None, "") else (1.0 if len(prods) == 1 else 0.0)


def pois_upper(k, conf):
    """Largest plausible mean given k observed: P(X <= k | lam) = 1 - conf."""
    hi = k + 20 + 10 * math.sqrt(k + 1)
    return _bisect(lambda lam: _pois_cdf(k, lam), 0.0, hi, 1 - conf, increasing=False)


def pois_lower(k, conf):
    """Smallest plausible mean given k observed: P(X >= k | lam) = 1 - conf."""
    if k <= 0:
        return 0.0
    hi = k + 20 + 10 * math.sqrt(k + 1)
    return _bisect(lambda lam: 1 - _pois_cdf(k - 1, lam), 0.0, hi, 1 - conf, increasing=True)


# ----------------------------------------------------------------------------- Gate 0: validate
def validate(cfg):
    errors, warnings = [], []
    brand = cfg.get("brand") or {}
    model = cfg.get("business_model")
    if not brand.get("name"):
        errors.append("brand.name is empty")
    if not brand.get("currency"):
        errors.append("brand.currency is empty")
    if not brand.get("timezone"):
        warnings.append("brand.timezone not set; daily numbers may be shifted by a day")
    if model not in MODELS:
        errors.append(f"business_model must be one of {sorted(MODELS)}")
        return errors, warnings
    e = cfg.get("economics") or {}
    tr = e.get("tax_rate")
    if tr is None:
        errors.append("economics.tax_rate missing (use 0 if prices are ex-tax)")
    elif not 0 <= float(tr) < 1:
        errors.append("economics.tax_rate must be a fraction like 0.18")

    def rate(path, required=False):
        v = g(e, *path)
        label = "economics." + ".".join(path)
        if v is None:
            (errors if required else warnings).append(
                f"{label} is missing" + ("" if required else ", assumed 0"))
            return
        if not 0 <= float(v) <= 1:
            errors.append(f"{label} must be between 0 and 1, got {v}")

    if model == "ecommerce":
        prods = g(e, "ecommerce", "products") or []
        if not prods:
            errors.append("economics.ecommerce.products is empty")
        share = 0.0
        for p in prods:
            n = p.get("name") or "?"
            if p.get("price") is None:
                errors.append(f"price missing for {n}")
            if p.get("unit_cost_all_in") is None:
                errors.append(f"unit_cost_all_in missing for {n}")
            if p.get("price") is not None and p.get("unit_cost_all_in") is not None:
                net = float(p["price"]) / (1 + float(tr or 0)) if e.get("tax_included_in_price", True) else float(p["price"])
                if float(p["unit_cost_all_in"]) >= net:
                    errors.append(f"{n}: cost {p['unit_cost_all_in']} is not below net price {net:.0f}; it loses money before ads")
            share += share_of(p, prods)
        if prods and abs(share - 1) > 0.01:
            errors.append(f"product share_of_sales must sum to 1, got {share:.2f}")
        for path in (["ecommerce", "return_rate"], ["ecommerce", "avg_discount_rate"],
                     ["ecommerce", "payment", "gateway_fee_rate"], ["ecommerce", "payment", "cod_share"],
                     ["ecommerce", "payment", "rto_rate"], ["ecommerce", "cancel_rate"]):
            rate(path)
        if (g(e, "ecommerce", "payment", "cod_share") or 0) > 0 and g(e, "ecommerce", "payment", "rto_rate") is None:
            errors.append("COD is on but economics.ecommerce.payment.rto_rate is missing; RTO decides COD profit")
        if g(e, "ecommerce", "payback_basis", default="first_order") == "ltv" and g(e, "ecommerce", "repeat_orders_in_window") is None:
            errors.append("payback_basis is ltv but repeat_orders_in_window is missing")
    elif model == "lead_gen":
        if g(e, "lead_gen", "value_per_customer") is None:
            errors.append("economics.lead_gen.value_per_customer missing")
        rate(["lead_gen", "lead_to_customer_rate"], required=True)
        rate(["lead_gen", "qualified_rate"])
    elif model == "app":
        if g(e, "app", "ltv_per_install") is None:
            errors.append("economics.app.ltv_per_install missing")
    elif model == "local_service":
        if g(e, "local_service", "value_per_booking") is None:
            errors.append("economics.local_service.value_per_booking missing")
        rate(["local_service", "enquiry_to_booking_rate"], required=True)
    elif model == "subscription":
        for k in ("monthly_gross_profit", "expected_months"):
            if g(e, "subscription", k) is None:
                errors.append(f"economics.subscription.{k} missing")
        rate(["subscription", "trial_to_paid_rate"], required=True)

    gr = cfg.get("guardrails") or {}
    if gr.get("daily_cap") is None:
        errors.append("guardrails.daily_cap missing; no brand runs without a hard spend ceiling")
    if gr.get("monthly_budget") is None:
        warnings.append("guardrails.monthly_budget missing; pacing cannot project the month")
    tc = gr.get("target_cpa")
    if tc is not None and float(tc) <= 0:
        errors.append("guardrails.target_cpa must be positive")
    m = cfg.get("measurement") or {}
    if not m.get("source_of_truth"):
        errors.append("measurement.source_of_truth missing (store, crm, app_backend)")
    ts = m.get("tracking_status", "unknown")
    if ts not in TRACKING:
        errors.append(f"measurement.tracking_status must be one of {TRACKING}")
    if ts == "unknown":
        warnings.append("tracking_status unknown: run reconcile before any scale or pause")
    lr = m.get("last_reconciled")
    if lr:
        age = (dt.date.today() - parse_date(lr)).days
        if age > measure_cfg(cfg)["reconcile_max_age_days"]:
            warnings.append(f"last reconcile is {age} days old; tracking status is treated as unknown")
    ex = cfg.get("exclusions") or {}
    if not any(ex.get(k) for k in ("customer_names", "emails", "email_domains", "order_tags")):
        warnings.append("no test/internal exclusions listed; confirm there are truly none")
    people = cfg.get("people") or {}
    if not people.get("owner"):
        errors.append("people.owner missing; someone must approve money and offers")
    if not people.get("marketer"):
        warnings.append("people.marketer missing")
    ads = g(cfg, "stack", "ads") or {}
    if not any(v and any(x for x in v.values()) for v in ads.values()):
        warnings.append("no ad account IDs in stack.ads")
    cr = cfg.get("creative") or {}
    if cr.get("banned_claims") is None:
        warnings.append("creative.banned_claims not set; list claims the brand cannot prove")
    if cr.get("no_rights") is None:
        warnings.append("creative.no_rights not set; list assets without ad usage rights")
    for o in g(cfg, "offers", "active") or []:
        end = o.get("end") if isinstance(o, dict) else None
        if end and parse_date(end) < dt.date.today():
            errors.append(f"offer '{o.get('name')}' ended {end} but is still listed as active; remove it from ads, site and config")
    _validate_people(cfg, errors, warnings)
    _validate_units(cfg, errors, warnings)
    return errors, warnings


def _validate_people(cfg, errors, warnings):
    people = cfg.get("people") or {}
    team = people.get("team")
    names = {_norm(people.get("owner")), _norm(people.get("marketer"))} - {""}
    if team is not None:
        if not isinstance(team, list):
            errors.append("people.team must be a list of {name, role, units}")
            team = []
        known = set(unit_ids(cfg))
        seen = set()
        for t in team:
            if not isinstance(t, dict) or not _norm(t.get("name")):
                errors.append("people.team: every entry needs a name")
                continue
            n = _norm(t["name"])
            if n in seen:
                errors.append(f"people.team: {t['name']} is listed twice")
            seen.add(n)
            names.add(n)
            if t.get("role") not in ROLES:
                errors.append(f"people.team: {t['name']} needs a role, one of {list(ROLES)}")
            if "_unit" not in cfg:
                for u in t.get("units") or []:
                    if str(u) not in known:
                        errors.append(f"people.team: {t['name']} is assigned to unit '{u}', which does not exist")
    sa = g(cfg, "approvals", "self_approval")
    if sa is not None and not isinstance(sa, bool):
        errors.append("approvals.self_approval must be true, false or left empty")
    if shape(cfg)["four_eyes"] and len(names) < 2:
        errors.append("approvals need a second person: name a people.marketer or a people.team member other than "
                      "the owner, or set approvals.self_approval: true")


def _validate_units(cfg, errors, warnings):
    us = cfg.get("units")
    if us is None or "_unit" in cfg:
        return
    if not isinstance(us, list) or any(not isinstance(u, dict) for u in us):
        errors.append("units must be a list of {id, name, ...}")
        return
    seen, cap_sum, month_sum = set(), 0.0, 0.0
    for u in us:
        uid = str(u.get("id") or "")
        if not UNIT_ID_RE.match(uid):
            errors.append(f"unit id '{uid}' must be lowercase letters, digits and dashes, e.g. 'india-meta'")
            continue
        if uid in seen:
            errors.append(f"unit id '{uid}' is used twice")
            continue
        seen.add(uid)
        own_cap = g(u, "guardrails", "daily_cap")
        same_money = g(u, "brand", "currency", default=g(cfg, "brand", "currency")) == g(cfg, "brand", "currency")
        if own_cap is None:
            errors.append(f"unit {uid}: guardrails.daily_cap missing; each unit needs its own ceiling inside the brand cap")
        elif same_money:
            cap_sum += float(own_cap)
        else:
            warnings.append(f"unit {uid} runs in {g(u, 'brand', 'currency')}: its cap is not counted against the brand cap; "
                            f"check the total by hand")
        if same_money:
            month_sum += float(g(u, "guardrails", "monthly_budget", default=0) or 0)
        ue, uw = validate(resolve(cfg, uid))
        errors.extend(f"unit {uid}: {x}" for x in ue if x not in errors)
        warnings.extend(f"unit {uid}: {x}" for x in uw if x not in warnings)
    brand_cap = g(cfg, "guardrails", "daily_cap")
    if brand_cap is not None and cap_sum > float(brand_cap) + 0.01:
        errors.append(f"unit daily caps add up to {cap_sum:.0f}, above the brand cap {float(brand_cap):.0f}")
    brand_month = g(cfg, "guardrails", "monthly_budget")
    if brand_month is not None and month_sum > float(brand_month) + 0.01:
        warnings.append(f"unit monthly budgets add up to {month_sum:.0f}, above the brand budget {float(brand_month):.0f}")


def gate0(cfg):
    errors, warnings = validate(cfg)
    if errors:
        msg = "GATE 0 FAILED: fix the brand config first\n" + "\n".join(f"  - {x}" for x in errors)
        raise GateError(msg)
    return warnings


# ----------------------------------------------------------------------------- economics
def econ(cfg):
    warnings = gate0(cfg)
    model = cfg["business_model"]
    e = cfg["economics"]
    gr = cfg.get("guardrails") or {}
    tax_rate = float(e.get("tax_rate") or 0)
    tax_in = bool(e.get("tax_included_in_price", True))
    assumptions = []
    out = {"brand": cfg["brand"]["name"], "business_model": model, "result": RESULT_NAME[model],
           "currency": cfg["brand"].get("currency")}

    def opt(path, default, label):
        v = g(e, *path)
        if v is None:
            assumptions.append(f"{label} assumed {default}")
            return default
        return float(v)

    if model == "ecommerce":
        ec = e["ecommerce"]
        units = opt(["ecommerce", "avg_units_per_order"], 1.0, "units per order")
        disc = opt(["ecommerce", "avg_discount_rate"], 0.0, "average discount")
        rr = opt(["ecommerce", "return_rate"], 0.0, "return rate")
        ret_cost = opt(["ecommerce", "return_cost_per_order"], 0.0, "return cost per order")
        writeoff = opt(["ecommerce", "returned_goods_writeoff_rate"], 0.0, "returned goods write-off")
        ship = opt(["ecommerce", "shipping_cost_per_order"], 0.0, "shipping per order (if not inside unit cost)")
        gw = opt(["ecommerce", "payment", "gateway_fee_rate"], 0.0, "gateway fee")
        cod = opt(["ecommerce", "payment", "cod_share"], 0.0, "COD share")
        cod_fee = opt(["ecommerce", "payment", "cod_fee_per_order"], 0.0, "COD fee per order")
        rto = float(g(e, "ecommerce", "payment", "rto_rate") or 0)
        rto_cost = opt(["ecommerce", "payment", "rto_cost_per_order"], 0.0, "RTO cost per order") if cod else 0.0

        # Orders the platform counts as a sale but that are cancelled before they ship: no money, no goods out.
        cancel = float(g(e, "ecommerce", "cancel_rate") or 0)
        cancel_cost = float(g(e, "ecommerce", "cancel_cost_per_order") or 0)
        rto_share = cod * rto                                # orders that never get delivered
        delivered = 1 - rto_share
        kept = delivered * (1 - rr)                          # orders that stay sold

        def contrib(list_price, unit_cost):
            paid = list_price * (1 - disc)                   # what the customer pays per order
            net = paid / (1 + tax_rate) if tax_in else paid
            shipped = (net * kept
                       - unit_cost * (kept + (1 - kept) * writeoff)
                       - ship
                       - paid * gw * (1 - cod)
                       - cod * cod_fee
                       - rto_share * rto_cost
                       - delivered * rr * ret_cost)
            return shipped * (1 - cancel) - cancel * cancel_cost, paid, paid - net

        list_price = sum(share_of(p, ec["products"]) * float(p["price"]) for p in ec["products"]) * units
        unit_cost = sum(share_of(p, ec["products"]) * float(p["unit_cost_all_in"]) for p in ec["products"]) * units
        contribution, paid, tax = contrib(list_price, unit_cost)
        first_order_be = contribution if g(cfg, "exclusions", "count_unit") != "units" else contribution / units
        basis = g(e, "ecommerce", "payback_basis", default="first_order")
        be = first_order_be
        if basis == "ltv":
            be = first_order_be * (1 + float(g(e, "ecommerce", "repeat_orders_in_window")))
        per = units if g(cfg, "exclusions", "count_unit") == "units" else 1
        out.update({
            "per": g(cfg, "exclusions", "count_unit", default="orders"),
            "list_price": round(list_price / per, 2),
            "customer_pays": round(paid / per, 2),
            "tax": round(tax / per, 2),
            "unit_cost": round(unit_cost / per, 2),
            "leakage": {
                "rto_orders_share": round(rto_share, 4),
                "cancelled_orders_share": round(cancel, 4),
                "kept_orders_share": round(kept * (1 - cancel), 4),
                "gateway_and_cod_fees": round((paid * gw * (1 - cod) + cod * cod_fee) / per, 2),
                "rto_and_return_costs": round((rto_share * rto_cost + delivered * rr * ret_cost) / per, 2),
            },
            "payback_basis": basis,
            "first_order_breakeven_cpa": round(first_order_be, 2),
            "breakeven_cpa": round(be, 2),
            "breakeven_roas": round((paid / per) / be, 2) if be > 0 else None,
        })
        # One order of one product: a pack and a single item do not share a break-even.
        repeat = (1 + float(g(e, "ecommerce", "repeat_orders_in_window"))) if basis == "ltv" else 1
        out["_by_product"] = [(str(p.get("name") or ""), float(p["price"]), contrib(float(p["price"]), float(p["unit_cost_all_in"]))[0] * repeat)
                              for p in ec["products"]]
        if basis == "ltv":
            warnings.append("break-even uses repeat orders; needs cash to wait for payback. First-order break-even is also shown.")
    elif model == "lead_gen":
        lg = e["lead_gen"]
        v = float(lg["value_per_customer"]); r = float(lg["lead_to_customer_rate"])
        q = g(lg, "qualified_rate")
        out.update({"breakeven_cost_per_customer": v, "breakeven_cpa": round(v * r, 2)})
        if q:
            out["breakeven_cost_per_qualified_lead"] = round(v * r / float(q), 2)
        lag = g(lg, "days_to_close")
        if lag:
            warnings.append(f"leads close in about {lag} days; lead cost is a leading indicator, confirm with closed deals monthly")
    elif model == "app":
        out.update({"breakeven_cpa": float(e["app"]["ltv_per_install"])})
    elif model == "local_service":
        ls = e["local_service"]
        v = float(ls["value_per_booking"]); r = float(ls["enquiry_to_booking_rate"])
        out.update({"breakeven_cost_per_booking": v, "breakeven_cpa": round(v * r, 2)})
    elif model == "subscription":
        s = e["subscription"]
        cac = float(s["monthly_gross_profit"]) * float(s["expected_months"])
        out.update({"breakeven_cac": round(cac, 2), "breakeven_cpa": round(cac * float(s["trial_to_paid_rate"]), 2)})

    be = out["breakeven_cpa"]
    if be <= 0:
        raise GateError("GATE 0 FAILED: break-even is zero or negative after fees, returns and RTO. "
                        "The product loses money before ads. Fix price, cost or COD policy first.")
    d = decision_cfg(cfg)
    tm = float(e.get("target_margin_after_ads", 0.2))
    target = float(gr.get("target_cpa") or be * (1 - tm))
    if target > be:
        warnings.append(f"target_cpa {target:.0f} is above break-even {be:.0f}; scaling would lose money")
    out["lights"] = _lines(be, target, d)
    by = out.pop("_by_product", None)
    if by:
        out["by_product"] = [dict({"name": n, "price": price, "breakeven_cpa": round(b, 2)},
                                  **(_lines(b, b * min(target / be, 1.0), d) if b > 0 else {"loses_money_before_ads": True}))
                             for n, price, b in by]
    if out.get("breakeven_roas"):
        out["target_roas"] = round(out["customer_pays"] / target, 2)
        out["breakeven_mer"] = out["breakeven_roas"]
    out["cap"] = cap(cfg, _skip_gate=True)
    out["assumptions"] = assumptions
    out["warnings"] = warnings
    return out


def _lines(be, target, d):
    return {"scale_at_or_below": round(target, 2),
            "keep_at_or_below": round(be, 2),
            "hold_at_or_below": round(be * d["hold_multiple"], 2),
            "pause_if_no_result_after_spend": round(be * pois_upper(0, d["pause_confidence"]), 2),
            "pause_if_inconclusive_after_spend": round(be * d["max_test_spend_multiple"], 2)}


def product_lines(e, name):
    """The lines of one product from econ's by_product, matched on its name. None when there is no clear match."""
    n = _norm(name)
    prods = e.get("by_product") or []
    hit = [p for p in prods if _norm(p["name"]) == n] or [p for p in prods if n and (n in _norm(p["name"]) or _norm(p["name"]) in n)]
    return hit[0] if len(hit) == 1 else None


def cap(cfg, _skip_gate=False):
    if not _skip_gate:
        gate0(cfg)
    gr = cfg.get("guardrails") or {}
    hard = float(gr["daily_cap"])
    ads = g(cfg, "stack", "ads") or {}
    used = [p for p, v in ads.items() if v and any(x for x in v.values())] or ["meta"]
    over = gr.get("platform_overspend") or {}
    defaults = {"meta": 0.75, "google": 1.0, "tiktok": 0.5}
    worst = max(float(over.get(p, defaults.get(p, 1.0))) for p in used)
    safe = math.floor(hard / (1 + worst) / 50) * 50
    res = {"daily_cap": hard, "platforms": used, "worst_overspend": worst,
           "total_daily_budget_max": safe, "worst_day_spend": round(safe * (1 + worst), 2)}
    if gr.get("monthly_budget"):
        res["monthly_budget"] = float(gr["monthly_budget"])
        res["monthly_budget_daily_avg"] = round(float(gr["monthly_budget"]) / 30.4, 2)
    return res


# ----------------------------------------------------------------------------- reconcile
def clean_orders(cfg, rows):
    """Split store orders into real sales and the rest, by the brand's exclusions. -> (kept, removed) as (row, why)."""
    ex = cfg.get("exclusions") or {}
    names = {s.lower().strip() for s in ex.get("customer_names") or []}
    emails = {s.lower().strip() for s in ex.get("emails") or []}
    domains = {s.lower().strip().lstrip("@") for s in ex.get("email_domains") or []}
    tags = {s.lower().strip() for s in ex.get("order_tags") or []}
    statuses = {s.lower() for s in (ex.get("statuses") or ["cancelled", "canceled", "voided", "test", "refunded"])}
    floor = float(ex.get("min_order_value") or 0)
    kept, removed = [], []
    for r in rows:
        why = None
        cust = (r.get("customer") or "").lower().strip()
        email = (r.get("email") or "").lower().strip()
        rtags = {t.strip().lower() for t in (r.get("tags") or "").split(",") if t.strip()}
        status = (r.get("status") or "").lower().strip()
        total = num(r, "total")
        if cust and any(n in cust for n in names):
            why = "internal customer"
        elif email and (email in emails or email.split("@")[-1] in domains):
            why = "internal email"
        elif rtags & tags:
            why = "excluded tag"
        elif status in statuses:
            why = f"status {status}"
        elif ex.get("zero_value_orders", True) and total <= 0:
            why = "zero value"
        elif floor and total < floor:
            why = f"under {floor:.0f}: not a main product sale"
        (removed if why else kept).append((r, why))
    return kept, removed


def reconcile(cfg, rows, platform_purchases=None, spend=None, channel="meta"):
    gate0(cfg)
    m = measure_cfg(cfg)
    kept, removed = clean_orders(cfg, rows)
    units = sum(num(r, "units", 1) for r, _ in kept)
    revenue = sum(num(r, "total") for r, _ in kept)
    orders = len(kept)
    by_src = {}
    no_ref = 0
    for r, _ in kept:
        src = (r.get("utm_source") or r.get("referrer_source") or "").strip().lower()
        if not src or src in ("unknown", "direct", "(direct)", "none"):
            no_ref += 1
            src = "no referrer"
        by_src[src] = by_src.get(src, 0) + 1
    chan_aliases = {"meta": ("facebook", "instagram", "fb", "ig", "meta"), "google": ("google", "adwords", "gads")}
    chan_orders = sum(c for s, c in by_src.items() if any(a in s for a in chan_aliases.get(channel, (channel,))))
    no_ref_share = no_ref / orders if orders else 0
    status, reasons = "ok", []
    if orders == 0:
        status, reasons = "unknown", ["no clean orders in the window"]
    if platform_purchases is not None and orders:
        if platform_purchases > orders * (1 + m["reconcile_tolerance"]):
            status = "broken"
            reasons.append(f"{channel} claims {platform_purchases:.0f} purchases but the store has {orders} clean orders in total: duplicate events, test orders or view-through inflation")
        elif no_ref_share > m["max_no_referrer_share"]:
            status = "degraded"
            reasons.append(f"{no_ref_share:.0%} of orders have no referrer or UTM; the store cannot confirm which channel sold")
        elif chan_orders and abs(platform_purchases - chan_orders) / chan_orders > m["reconcile_tolerance"]:
            status = "degraded"
            reasons.append(f"{channel} says {platform_purchases:.0f}, store UTMs say {chan_orders}: gap over {m['reconcile_tolerance']:.0%}")
        elif chan_orders == 0 and platform_purchases > 0:
            status = "degraded"
            reasons.append(f"store shows no {channel}-tagged orders while {channel} claims {platform_purchases:.0f}; check UTMs")
    elif platform_purchases is None:
        status = "unknown"
        reasons.append("pass --platform-purchases to judge tracking")
    if g(cfg, "stack", "checkout", "hides_checkout_events") and status == "ok":
        status = "degraded"
        reasons.append("checkout provider hides checkout steps; funnel events after cart are not reliable")
    out = {
        "clean_orders": orders, "clean_units": units, "clean_revenue": round(revenue, 2),
        "excluded": [{"order": r.get("order_id") or r.get("name") or "?", "reason": w} for r, w in removed],
        "orders_by_source": dict(sorted(by_src.items(), key=lambda x: -x[1])),
        "no_referrer_share": round(no_ref_share, 3),
        f"{channel}_tagged_orders": chan_orders,
        "platform_purchases": platform_purchases,
        "tracking_status": status, "tracking_reasons": reasons,
        "next_step": f"set measurement.tracking_status: {status} and measurement.last_reconciled: {dt.date.today()} in the brand config",
    }
    cancelled = sum(1 for _, w in removed if w and w.startswith("status cancel"))
    if cancelled:
        placed = orders + cancelled
        share, known = cancelled / placed, float(g(cfg, "economics", "ecommerce", "cancel_rate") or 0)
        out["cancelled_orders"], out["cancelled_share"] = cancelled, round(share, 3)
        if placed >= 10 and share > known + 0.05:
            out["warnings"] = [f"{cancelled} of {placed} orders were cancelled ({share:.0%}), but the brand file allows for "
                               f"{known:.0%} (economics.ecommerce.cancel_rate). The ad platform counted them as sales, so "
                               f"break-even is too generous. Ask the owner why, then set the rate"]
    if spend:
        out["ad_spend"] = spend
        out["mer"] = round(revenue / spend, 2) if spend else None
        new_rev = sum(num(r, "total") for r, _ in kept if str(r.get("is_first_order", "")).strip().lower() in ("1", "true", "yes"))
        if any("is_first_order" in r for r, _ in kept):
            out["new_customer_revenue"] = round(new_rev, 2)
            out["new_customer_mer"] = round(new_rev / spend, 2)
        try:
            e = econ(cfg)
            if e.get("breakeven_mer"):
                out["breakeven_mer"] = e["breakeven_mer"]
                out["mer_verdict"] = "above break-even" if out["mer"] >= e["breakeven_mer"] else "below break-even"
        except GateError:
            pass
    return out


# ----------------------------------------------------------------------------- lights
def _aggregate(rows, window, lag, as_of, long_window=None, low_per_week=0):
    """Sum daily rows per name over the judging window. A name that makes fewer than `low_per_week` results a week
    in that window is judged on `long_window` days instead: at low volume 7 days changes its mind too often.
    -> (rows, immature, notes, span) where span is (first day, as_of, days) of the longest window used, or None."""
    has_date = any(r.get("date") for r in rows)
    notes = []
    if not has_date:
        notes.append("no date column: cannot hold back immature days; export daily rows (name,date,...) for attribution-safe decisions")
        return rows, {}, notes, None
    dates = [parse_date(r["date"]) for r in rows if r.get("date")]
    as_of = as_of or max(dates)
    mature_end = as_of - dt.timedelta(days=lag)
    start = mature_end - dt.timedelta(days=window - 1)
    long_window = int(long_window) if long_window and int(long_window) > window else None
    long_start = mature_end - dt.timedelta(days=long_window - 1) if long_window else start
    agg, wide, immature = {}, {}, {}

    def add(bucket, r, d):
        name = r.get("name", "")
        a = bucket.setdefault(name, {"name": name, "spend": 0, "results": 0, "revenue": 0,
                                     "impressions": 0, "clicks": 0, "frequency": 0,
                                     "lost_impression_share_budget": 0, "_days": set()})
        for k in ("spend", "results", "revenue", "impressions", "clicks"):
            a[k] += num(r, k)
        for k in ("frequency", "lost_impression_share_budget"):
            a[k] = max(a[k], num(r, k))
        a["_days"].add(d)
        for k in ("audience", "product"):
            if r.get(k):
                a[k] = r[k]

    for r in rows:
        d = parse_date(r["date"])
        if d > mature_end:
            add(immature, r, d)
            continue
        if start <= d:
            add(agg, r, d)
        if long_start <= d:
            add(wide, r, d)
    out, slow = [], []
    for name, a in wide.items():
        short = agg.get(name)
        use_long = bool(long_window) and (short["results"] if short else 0) / window * 7 < low_per_week
        if not use_long and not short:
            continue                                    # busy enough for the short window but silent inside it
        a = dict(a if use_long else short)
        a["days"] = len(a.pop("_days"))
        a["window_days"] = long_window if use_long else window
        if use_long:
            slow.append(name)
        out.append({k: str(v) for k, v in a.items()})
    imm = {n: {"spend": round(v["spend"], 2), "results": v["results"]} for n, v in immature.items()}
    notes.append(f"judged {start} to {mature_end}; last {lag} days held back as immature")
    if slow:
        notes.append(f"{len(slow)} of {len(out)} judged on {long_window} days from {long_start}: under "
                     f"{low_per_week:g} results a week, so 7 days is too noisy")
    days = long_window if slow else window
    return out, imm, notes, (as_of - dt.timedelta(days=days - 1), as_of, days)


def _store_check(cfg, d, be, raw_rows, store_rows, span, platform_results):
    """Ad spend against what the store really sold over the same days. The store cannot say which ad sold, so it
    never proves a scale. It can confirm a pause, or overrule a pause or scale made on platform numbers alone."""
    kept, removed = clean_orders(cfg, store_rows)

    def day(r):
        v = r.get("date") or r.get("created_at") or r.get("processed_at")
        return parse_date(v) if v else None

    if span:
        a, b, days = span
        dated = [(r, day(r)) for r, _ in kept]
        undated = sum(1 for _, dd in dated if dd is None)
        sold = sum(num(r, "units", 1) for r, dd in dated if dd and a <= dd <= b)
        spend = sum(num(r, "spend") for r in raw_rows if r.get("date") and a <= parse_date(r["date"]) <= b)
        plat = sum(num(r, "results") for r in raw_rows if r.get("date") and a <= parse_date(r["date"]) <= b)
        window = f"{a} to {b}"
    else:
        undated = 0
        sold = sum(num(r, "units", 1) for r, _ in kept)
        spend = sum(num(r, "spend") for r in raw_rows)
        plat, window = platform_results, "all rows given (no dates)"
    k = round(sold)
    best = spend / pois_upper(k, d["pause_confidence"]) if spend else 0
    cost = spend / k if k else None
    if spend and best > be:
        verdict = "losing"
        why = (f"even if every store sale came from ads, cost is above break-even {be:.0f} "
               f"(best case {best:.0f})")
    elif k and cost <= be and k > plat:
        verdict = "earning"
        why = (f"store counted {k} against the platform's {plat:.0f}, and spend per store sale is {cost:.0f}, "
               f"under break-even {be:.0f}: the platform is missing sales")
    elif k and cost <= be:
        verdict = "under break-even"
        why = f"spend per store sale is {cost:.0f}, under break-even {be:.0f}, but the store does not show more sales than the platform"
    else:
        verdict = "unclear"
        why = "store sales neither clear nor fail break-even with confidence"
    out = {"window": window, "ad_spend": round(spend, 2), "store_results": k, "platform_results": plat,
           "spend_per_store_result": round(cost, 2) if cost else None, "excluded_orders": len(removed),
           "verdict": verdict, "why": why}
    if undated:
        out["warning"] = f"{undated} orders have no date and were left out"
    return out


# The five notes below (trend, ad count, frequency by audience, rollback, audit coverage) are adapted from the
# open-source Marketing Skills by Corey Haines (MIT). They are notes for the reader. None of them changes a call.
TREND_MIN_PERIODS = 4       # earlier windows with spend before a trend is drawn
TREND_MAX_PERIODS = 8
TREND_GAP = 0.30            # how far from usual before it is worth a flag
AUDIENCE_WORDS = (("small", ("small", "list", "narrow", "abm")),
                  ("warm", ("warm", "retarget", "remarket", "engaged", "visitor", "cart")))
ROLLBACK_AT = 1.5           # times the scale target


def audience_of(v):
    a = _norm(v)
    for kind, words in AUDIENCE_WORDS:
        if any(w in a for w in words):
            return kind
    return "cold"


def frequency_limits(cfg):
    kr = g(cfg, "guardrails", "kill_rules") or {}
    cold = float(kr.get("max_frequency", 3.0))
    return {"cold": cold, "warm": float(kr.get("max_frequency_warm", max(6.0, cold))),
            "small": float(kr.get("max_frequency_small", max(8.0, cold)))}


def _trend(raw_rows, name, mature_end, window, cpa):
    """This window's cost against the same item's earlier windows. One window against one window is not a trend."""
    if not window or cpa is None:
        return None
    spend, results, used = 0.0, 0.0, 0
    for i in range(1, TREND_MAX_PERIODS + 1):
        end = mature_end - dt.timedelta(days=i * window)
        start = end - dt.timedelta(days=window - 1)
        s = k = 0.0
        for r in raw_rows:
            if r.get("name") == name and r.get("date") and start <= parse_date(r["date"]) <= end:
                s += num(r, "spend")
                k += num(r, "results")
        if s > 0:
            spend, results, used = spend + s, results + k, used + 1
    if used < TREND_MIN_PERIODS or results <= 0:
        return {"periods": used, "usual_cpa": None, "change": None}
    usual = spend / results
    return {"periods": used, "usual_cpa": round(usual, 2), "change": round(cpa / usual - 1, 3)}


def lights(cfg, rows, tracking=None, as_of=None, platform=None, store_rows=None):
    """`store_rows` are store orders for the same days (order fields as in reconcile, plus date or created_at).
    With tracking degraded they confirm or overrule a pause or scale made on platform numbers."""
    e = econ(cfg)
    platform = platform_of(platform, rows, cfg)
    d = decision_cfg(cfg, platform)
    m = measure_cfg(cfg, platform)
    words = PLATFORM_WORDS[platform]
    floor = float(g(cfg, "exclusions", "min_order_value") or 0)
    L = e["lights"]
    be, target = L["keep_at_or_below"], L["scale_at_or_below"]
    kr = g(cfg, "guardrails", "kill_rules") or {}
    min_ctr = float(kr.get("min_ctr", 0.01))
    min_imp = float(kr.get("min_impressions_for_ctr", 2000))
    freq_max = frequency_limits(cfg)

    # Gate 2: tracking
    ts = tracking or effective_tracking(cfg)
    raw_rows = rows
    rows, immature, notes, span = _aggregate(rows, int(m["judge_window_days"]), int(m["attribution_lag_days"]),
                                             parse_date(as_of) if as_of else None,
                                             m.get("low_volume_window_days"), float(m.get("low_volume_results_per_week") or 0))
    store = None
    if store_rows is not None:
        store = _store_check(cfg, d, be, raw_rows, store_rows, span, sum(num(r, "results") for r in rows))
    mature_end = span[1] - dt.timedelta(days=int(m["attribution_lag_days"])) if span else None
    total_spend = sum(num(r, "spend") for r in rows) or 1
    # Everything each item did up to today, the held-back days too: for early signals only, never for a call.
    ever, has_cart = {}, any("add_to_cart" in r for r in raw_rows)
    if span:
        for r in raw_rows:
            if r.get("date") and parse_date(r["date"]) <= span[1]:
                x = ever.setdefault(r.get("name", ""), {"spend": 0.0, "results": 0.0, "carts": 0.0, "visits": 0.0, "days": set(),
                                                        "product": None})
                x["spend"] += num(r, "spend"); x["results"] += num(r, "results"); x["carts"] += num(r, "add_to_cart")
                x["visits"] += num(r, "landing_page_views") or num(r, "visits")
                x["days"].add(r["date"]); x["product"] = r.get("product") or x["product"]
    cart_rate = float(d.get("expected_add_to_cart_rate") or 0.05)
    cart_need = math.ceil(math.log(1 / (1 - d["pause_confidence"])) / cart_rate)

    def lines_for(product, flags):
        if not product:
            return L
        pl = product_lines(e, product)
        if not pl:
            flags.append(f"product '{product}' is not in the brand file: judged on the blended break-even")
            return L
        if pl.get("loses_money_before_ads"):
            flags.append(f"{pl['name']} loses money before ads: no ad cost is low enough")
            return dict(L, keep_at_or_below=0.0, scale_at_or_below=0.0, hold_at_or_below=0.0,
                        pause_if_no_result_after_spend=0.0, pause_if_inconclusive_after_spend=0.0)
        flags.append(f"judged as {pl['name']}: break-even {pl['keep_at_or_below']:.0f}")
        return pl

    def early(name, Lr, action, flags):
        x = ever.get(name)
        if not x or x["results"] > 0:
            return
        n = len(x["days"])
        if x["spend"] >= Lr["pause_if_no_result_after_spend"] > 0 and action not in ("PAUSE", "VERIFY TRACKING"):
            flags.append(f"EARLY STOP: spent {x['spend']:.0f} in {n} day{'s' if n != 1 else ''} with no {e['result']}, counting "
                         f"the days the window holds back (line {Lr['pause_if_no_result_after_spend']:.0f}). A late "
                         f"{e['result']} can still arrive. The owner may stop it now")
        if has_cart and x["visits"] > 0 and x["carts"] == 0:
            if x["visits"] >= cart_need:
                flags.append(f"NO CART ADDS: 0 add to cart from {x['visits']:.0f} visits. At a usual {cart_rate:.0%} that is "
                             f"under {1 - d['pause_confidence']:.0%} likely by chance: the ad or the page is the problem")
            else:
                flags.append(f"TOO FEW VISITS: 0 add to cart from {x['visits']:.0f} visits proves nothing yet "
                             f"(about {cart_need} needed)")

    blended = (be, target)
    out, tot = [], {"spend": 0.0, "results": 0.0, "revenue": 0.0}
    for r in rows:
        row_flags = []
        Lr = lines_for(r.get("product"), row_flags)
        be, target = Lr["keep_at_or_below"], Lr["scale_at_or_below"]
        spend, k, rev = num(r, "spend"), num(r, "results"), num(r, "revenue")
        imp, clk, freq, days = num(r, "impressions"), num(r, "clicks"), num(r, "frequency"), num(r, "days")
        tot["spend"] += spend; tot["results"] += k; tot["revenue"] += rev
        if k < 0 or spend < 0 or (imp and clk > imp):
            out.append({"name": r.get("name"), "action": "BAD DATA", "why": "negative values or clicks above impressions", "flags": []})
            continue
        k = round(k)
        cpa = spend / k if k else None
        cpa_best = spend / pois_upper(k, d["pause_confidence"]) if spend else 0      # optimistic
        lo = pois_lower(k, d["scale_confidence"])
        cpa_worst = spend / lo if lo > 0 else math.inf                              # pessimistic
        flags = row_flags
        if cpa_best > be:
            action = "PAUSE"
            why = (f"{d['pause_confidence']:.0%} sure cost per {e['result']} is above break-even {be:.0f} "
                   f"(best case {cpa_best:.0f})")
        elif k == 0:
            action = "WAIT"
            why = f"no {e['result']} yet; pause if still none at spend {Lr['pause_if_no_result_after_spend']:.0f}"
        elif k >= d["min_results_to_scale"] and cpa <= target and cpa_worst <= be:
            action = "SCALE"
            why = (f"cost {cpa:.0f} under target {target:.0f}, and {d['scale_confidence']:.0%} sure it is under "
                   f"break-even (worst case {cpa_worst:.0f}); raise budget max {d['scale_step_max']:.0%}")
        elif cpa <= be and cpa > target and cpa_worst > be:
            # Under break-even on the point estimate, but close to it (above the scale line)
            # and not proven: the worst case clears break-even. Hold and watch, do not bless
            # it as a confident KEEP. A comfortably cheap set (cpa at/under the scale line)
            # still KEEPs even when unproven.
            action = "HOLD"
            why = (f"cost {cpa:.0f} is under break-even {be:.0f} but close to it and not proven "
                   f"({k} {e['result']}s, worst case {cpa_worst:.0f} over break-even); "
                   f"hold and watch, no budget increase")
        elif cpa <= be:
            action = "KEEP"
            why = (f"cost {cpa:.0f} is under break-even but not proven yet "
                   f"({k} {e['result']}s, worst case {cpa_worst:.0f})")
        elif cpa > Lr["hold_at_or_below"] and spend >= Lr["pause_if_no_result_after_spend"]:
            action = "PAUSE"
            why = (f"cost {cpa:.0f} is over {d['hold_multiple']}x break-even after {spend:.0f} spend; "
                   f"too far off to keep testing")
        elif spend >= Lr["pause_if_inconclusive_after_spend"]:
            action = "PAUSE"
            why = f"cost {cpa:.0f} above break-even after {spend:.0f} spend (test limit {Lr['pause_if_inconclusive_after_spend']:.0f})"
        else:
            action = "HOLD"
            why = f"cost {cpa:.0f} above break-even {be:.0f}, not proven bad yet; no budget increase, fix creative or page"
        # Gate 2 downgrades
        if ts in ("broken", "unknown") and action in ("SCALE", "PAUSE"):
            flags.append(f"GATE 2: tracking {ts}, '{action}' not allowed on platform data. Reconcile first")
            action = "VERIFY TRACKING"
        elif ts == "degraded" and action in ("SCALE", "PAUSE"):
            v = store["verdict"] if store else None
            if action == "PAUSE" and v == "losing":
                flags.append(f"STORE CONFIRMS PAUSE: {store['why']}")
            elif action == "PAUSE" and v == "earning":
                flags.append(f"STORE OVERRULES PAUSE: {store['why']}. Fix tracking; do not pause on platform numbers alone")
                action = "HOLD"
            elif action == "SCALE" and v in ("losing", "unclear"):
                flags.append(f"STORE OVERRULES SCALE: {store['why']}")
                action = "HOLD"
            else:
                flags.append("tracking degraded: confirm with store orders before acting"
                             + ("" if store else " (pass store orders to let the engine check)"))
                action = "CONFIRM " + action
        if days and days < 3 and action in ("SCALE", "KEEP", "HOLD"):
            flags.append(f"only {days:.0f} days of data")
        if imp >= min_imp and imp and clk / imp < min_ctr:
            flags.append(f"RETIRE AD: CTR {clk / imp:.2%} under {min_ctr:.0%} after {imp:.0f} impressions")
        aud = audience_of(r.get("audience"))
        if freq > freq_max[aud]:
            flags.append(f"NEW CREATIVE: frequency {freq:.1f} over {freq_max[aud]:.0f}"
                         + ("" if aud == "cold" else f" ({aud} audience limit)"))
        trend = _trend(raw_rows, r.get("name"), mature_end, int(num(r, "window_days")), cpa) if mature_end else None
        if trend and trend["change"] is not None and abs(trend["change"]) >= TREND_GAP:
            way = "above" if trend["change"] > 0 else "below"
            flags.append(f"TREND: cost {cpa:.0f} is {abs(trend['change']):.0%} {way} its usual {trend['usual_cpa']:.0f} "
                         f"over the {trend['periods']} windows before; "
                         + ("one good window is not a trend" if trend["change"] < 0 else
                            "check what changed before blaming the ad") + " (note only)")
        if spend / total_spend < d["min_budget_share"] and len(rows) > 1:
            flags.append(f"STARVED: {spend / total_spend:.0%} of spend; merge or give it a real budget")
        if days and k / days * 7 < d["learning_events_per_week"] and action not in ("PAUSE", "VERIFY TRACKING"):
            flags.append(f"LEARNING LIMITED: about {k / days * 7:.0f} results/week; {words['learning']}")
        if floor and k and rev and rev / k < floor:
            flags.append(f"SMALL PURCHASES: {rev / k:.0f} per result is under the main product floor {floor:.0f}; "
                         f"the platform is counting add-on orders as results")
        lost = num(r, "lost_impression_share_budget") if platform == "google" else 0
        if lost >= 0.2 and action in ("SCALE", "KEEP"):
            flags.append(f"BUDGET LIMITED: losing {lost:.0%} of impressions to budget while under break-even; "
                         f"this is the first place to add budget")
        early(r.get("name"), Lr, action, flags)
        if r.get("name") in immature:
            flags.append(f"not judged yet (immature days): spend {immature[r.get('name')]['spend']:.0f}, results {immature[r.get('name')]['results']:.0f}")
        out.append({"name": r.get("name"), "spend": round(spend, 2), "results": k,
                    "cpa": round(cpa, 2) if cpa else None,
                    "cpa_range": [round(cpa_best, 2), None if math.isinf(cpa_worst) else round(cpa_worst, 2)],
                    "roas": round(rev / spend, 2) if spend and rev else None,
                    "window_days": int(num(r, "window_days")) or None,
                    "audience": aud if r.get("audience") else None, "trend": trend,
                    "product": r.get("product") or None, "breakeven": be,
                    "action": action, "why": why, "flags": flags})
    be, target = blended
    # An item with only held-back days has no call yet, but it is shown, with its early signals.
    for name, x in ever.items():
        if name not in {o.get("name") for o in out}:
            flags = []
            early(name, lines_for(x["product"], flags), "TOO NEW", flags)
            out.append({"name": name, "spend": round(x["spend"], 2), "results": round(x["results"]), "cpa": None,
                        "cpa_range": [None, None], "roas": None, "window_days": None, "audience": None, "trend": None,
                        "product": x["product"], "breakeven": None, "action": "TOO NEW",
                        "why": f"only the last {int(m['attribution_lag_days'])} days so far, which are held back: no call yet",
                        "flags": flags})
    acct = {"spend": round(tot["spend"], 2), "results": tot["results"],
            "cpa": round(tot["spend"] / tot["results"], 2) if tot["results"] else None,
            "platform_roas": round(tot["revenue"] / tot["spend"], 2) if tot["spend"] and tot["revenue"] else None,
            "breakeven_cpa": be, "breakeven_roas": e.get("breakeven_roas"),
            "profit_after_ads_platform_view": round(tot["results"] * be - tot["spend"], 2)}
    esc = int(kr.get("days_no_sale_escalate", 3))
    if tot["results"] == 0 and tot["spend"] > 0:
        acct["escalate"] = f"no {e['result']}s across the account in the window: stop and call the owner if this has lasted {esc}+ days. Check tracking first."
    # How many items the budget can feed: over 14 days each one needs about twice the target cost to be judged.
    live = [o for o in out if o.get("spend", 0) > 0 and o["action"] != "BAD DATA"]
    span_days = max([num(r, "days") for r in rows] or [0])
    if live and span_days and target > 0:
        daily = tot["spend"] / span_days
        ceiling = max(1, int(daily * 14 / (2 * target)))
        acct["can_feed"] = {"running": len(live), "ceiling": ceiling, "daily_spend": round(daily, 2)}
        if len(live) > ceiling:
            notes.append(f"TOO MANY FOR THE BUDGET: {len(live)} {words['unit']}s are spending, and {daily:.0f} a day can "
                         f"feed about {ceiling} (each needs about {2 * target:.0f} in 14 days to be judged). "
                         f"Merge or pause the weakest. Note only: it changes no call")
    res = {"gates": {"gate0_config": "pass", "gate2_tracking": ts}, "platform": platform, "thresholds": L, "notes": notes,
           "warnings": e["warnings"], "assumptions": e["assumptions"], "account": acct, "adsets": out}
    if store:
        res["store_check"] = store
    return res


# ----------------------------------------------------------------------------- test size
def test_size(cfg, daily_budget, days, arms=2, cost_per_result=None, product=None):
    """Can a split test tell its arms apart? Counts are Poisson, so a small test only sees a very large difference."""
    from statistics import NormalDist
    e = econ(cfg)
    d = decision_cfg(cfg)
    pl = product_lines(e, product) if product else None
    be = (pl or {}).get("keep_at_or_below") or e["lights"]["keep_at_or_below"]
    cost = float(cost_per_result or be)
    n = float(daily_budget) * float(days) / cost                 # results one arm can expect
    z = NormalDist().inv_cdf(float(d["scale_confidence"])) + NormalDist().inv_cdf(0.8)

    def need(lift):                                              # results per arm to see one arm `lift` better
        return z * z * (2 + lift) / (lift * lift)
    a, b = n, -z * z
    lift = (-b + math.sqrt(b * b + 8 * a * z * z)) / (2 * a) if n > 0 else math.inf   # n*l^2 - z^2*l - 2z^2 = 0
    days_for = {f"{int(x * 100)}%": math.ceil(need(x) * cost / float(daily_budget)) for x in (0.3, 0.5, 1.0)}
    ok = lift <= 0.5
    return {"arms": int(arms), "daily_budget_per_arm": float(daily_budget), "days": float(days),
            "total_spend": round(float(daily_budget) * float(days) * int(arms), 2),
            "cost_per_result_used": round(cost, 2), "expected_results_per_arm": round(n, 1),
            "smallest_difference_it_can_see": None if math.isinf(lift) else round(lift, 2),
            "days_needed_to_see": days_for, "verdict": "can read" if ok else "too small",
            "why": (f"About {n:.0f} {e['result']}s per arm at {cost:.0f} each. The test can only tell the arms apart if one "
                    f"is at least {lift:.0%} better." + ("" if ok else " A smaller gap will look like a tie or like luck. "
                    "Run longer, spend more per arm, or test fewer arms."))}


# ----------------------------------------------------------------------------- client update
def client_update(cfg, decisions, today=None):
    """A plain page for the client from the decision log: what was done, what is waiting, the lines we work to."""
    e = econ(cfg)
    today = parse_date(today) if today else dt.date.today()
    cur = e.get("currency") or ""
    L = [f"# {e['brand']}: what we did and where we stand", f"As of {today}.", "",
         "## The lines we work to",
         f"- One {e['result']} may cost up to {cur} {e['lights']['keep_at_or_below']:.0f} in ads (break-even).",
         f"- We add budget only under {cur} {e['lights']['scale_at_or_below']:.0f}.",
         f"- Daily budget cap: {cur} {e['cap']['total_daily_budget_max']:.0f}."]
    for p in e.get("by_product") or []:
        if len(e["by_product"]) > 1 and not p.get("loses_money_before_ads"):
            L.append(f"- {p['name']}: break-even {cur} {p['keep_at_or_below']:.0f}.")
    rows = sorted([r for r in decisions or [] if str(r.get("date") or "").strip()], key=lambda r: str(r["date"]))
    L += ["", "## What we did"]
    day = None
    for r in rows:
        dd = str(r["date"])[:10]
        if dd != day:
            day = dd
            L += ["", f"**{dd}**"]
        num_ = str(r.get("number_behind_it") or "").strip()
        L.append(f"- {_learn_item(r.get('item')) or 'Account'}: {str(r.get('action') or '').strip()}" + (f" ({num_})" if num_ else ""))
    if not rows:
        L.append("Nothing is logged yet.")
    wait = [r for r in rows if str(r.get("check_on") or "").strip() and not str(r.get("outcome") or "").strip()
            and parse_date(r["check_on"]) >= today]
    if wait:
        L += ["", "## Coming up", "| Date | What we check |", "|---|---|"]
        L += [f"| {str(r['check_on'])[:10]} | {_learn_item(r.get('item'))}: did '{str(r.get('action') or '').strip()}' work |"
              for r in sorted(wait, key=lambda r: str(r["check_on"]))]
    done = [r for r in rows if str(r.get("outcome") or "").strip()]
    if done:
        L += ["", "## How earlier calls went"]
        L += [f"- {str(r['date'])[:10]} {_learn_item(r.get('item'))}: {str(r.get('action') or '').strip()} -> {r['outcome']}" for r in done]
    L += ["", "Results (spend, orders, cost per order) come from the store and the ad account: add the latest lights and "
              "reconcile answers under this page before it goes to the client."]
    return "\n".join(L)


# ----------------------------------------------------------------------------- change control
def change(cfg, rows, as_of=None, approved=None):
    """`approved` is the request store (id -> record). A row's approval_id turns NEEDS_OWNER into APPROVED.
    BLOCK is never lifted by an approval: those rules protect learning, not money."""
    gate0(cfg)
    c = cap(cfg, _skip_gate=True)
    as_of = parse_date(as_of) if as_of else dt.date.today()
    unit = g(cfg, "_unit", "id")
    owner_lines = [s.lower() for s in g(cfg, "approvals", "owner_must_approve", default=[]) or []]
    out, new_total = [], 0.0
    for r in rows:
        name = r.get("name")
        cur, new = num(r, "current_budget"), num(r, "new_budget")
        d = decision_cfg(cfg, platform_of(r.get("platform"), None, cfg)
                         if r.get("platform") or g(cfg, "_unit", "channel") else None)
        new_total += new
        status, why = "PASS", []
        if cur > 0 and new > cur * (1 + d["scale_step_max"]) + 0.01:
            status = "BLOCK"
            why.append(f"raise of {(new / cur - 1):.0%} is above the {d['scale_step_max']:.0%} step; resets learning")
        if r.get("last_change_date"):
            hrs = (as_of - parse_date(r["last_change_date"])).days * 24
            if hrs < d["min_hours_between_budget_changes"] and new > cur:
                status = "BLOCK"
                why.append(f"last change {hrs}h ago; wait {d['min_hours_between_budget_changes']}h before a raise")
            elif hrs < d["min_hours_between_budget_changes"] and new < cur:
                why.append(f"cut {hrs}h after the last change: allowed, a cut protects money")
        if cur == 0 and new > 0:
            why.append("new or reactivated ad set: confirm creative rights and claims checks are done")
        kind = (r.get("change_type") or "").lower()
        if kind and any(kind in line for line in owner_lines):
            status = "NEEDS_OWNER" if status == "PASS" else status
            why.append(f"'{kind}' needs owner approval")
        rec, bad = _approval_for(r, approved, unit, as_of)
        if bad:
            why.append(bad)
        out.append({"name": name, "current": cur, "new": new, "status": status, "why": why, "_approval": rec})
    total_check = {"new_total_daily": new_total, "cap_budget": c["total_daily_budget_max"],
                   "worst_day": round(new_total * (1 + c["worst_overspend"]), 2), "hard_cap": c["daily_cap"]}
    if new_total > c["total_daily_budget_max"]:
        total_check["status"] = "NEEDS_OWNER" if new_total * (1 + c["worst_overspend"]) <= c["daily_cap"] * 1.5 else "BLOCK"
        total_check["why"] = (f"total {new_total:.0f} is above the safe budget {c['total_daily_budget_max']:.0f}; "
                              f"worst day {total_check['worst_day']:.0f} vs cap {c['daily_cap']:.0f}")
        for o in out:
            if o["status"] == "PASS" and o["new"] > o["current"]:
                o["status"] = total_check["status"]
                o["why"].append("account total over safe budget")
    else:
        total_check["status"] = "PASS"
    for o in out:
        rec = o.pop("_approval")
        if rec and o["status"] == "NEEDS_OWNER":
            o["status"] = "APPROVED"
            o["why"].append(f"approved by {rec.get('decided_by')} on {rec.get('decided_on')} ({rec['id']})")
    if total_check["status"] == "NEEDS_OWNER":
        raised = [o for o in out if o["new"] > o["current"]]
        if raised and all(o["status"] == "APPROVED" for o in raised):
            total_check["status"] = "APPROVED"
        else:
            total_check["next_step"] = ("open a request with kind 'budget above cap budget' for each raised ad set, "
                                        "then pass its id as approval_id")
    return {"total": total_check, "changes": out,
            "log_lines": [f"{as_of} | ? | {o['name']} | budget {o['current']:.0f}->{o['new']:.0f} | {o['status']} | "
                          f"{'; '.join(o['why']) or 'within rules'} | check on {as_of + dt.timedelta(days=3)}" for o in out]}


# ----------------------------------------------------------------------------- pacing
def pacing(cfg, rows):
    gate0(cfg)
    c = cap(cfg, _skip_gate=True)
    by_day = {}
    for r in rows:
        dd = parse_date(r["date"])
        by_day[dd] = by_day.get(dd, 0) + num(r, "spend")
    breaches = [{"date": str(k), "spend": round(v, 2)} for k, v in sorted(by_day.items()) if v > c["daily_cap"]]
    near = [{"date": str(k), "spend": round(v, 2)} for k, v in sorted(by_day.items())
            if c["daily_cap"] * 0.9 <= v <= c["daily_cap"]]
    out = {"days": len(by_day), "total": round(sum(by_day.values()), 2), "cap": c["daily_cap"],
           "breaches": breaches, "within_10pct_of_cap": near}
    if by_day:
        last = max(by_day)
        month_days = [k for k in by_day if k.month == last.month and k.year == last.year]
        mtd = sum(by_day[k] for k in month_days)
        nxt = (last.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        dim = (nxt - dt.timedelta(days=1)).day
        proj = mtd / len(month_days) * dim
        out.update({"month_to_date": round(mtd, 2), "month_projection": round(proj, 2)})
        if c.get("monthly_budget"):
            out["monthly_budget"] = c["monthly_budget"]
            out["projection_vs_budget"] = round(proj / c["monthly_budget"], 2)
    out["status"] = "BREACH" if breaches else "OK"
    return out


# ----------------------------------------------------------------------------- hygiene audit
SEV_W = {"blocker": 10, "high": 5, "medium": 2, "low": 1}
AUDIT_MIN_COVERAGE = 60     # under this share checked, no health number is given


def _applicable(cfg, chk):
    model = cfg.get("business_model")
    if chk.get("models") and model not in chk["models"]:
        return False
    req = chk.get("requires")
    if not req:
        return True
    if req == "cod":
        return float(g(cfg, "economics", "ecommerce", "payment", "cod_share") or 0) > 0
    if req in ("meta", "google", "tiktok"):
        acc = g(cfg, "stack", "ads", req) or {}
        return any(v for v in acc.values()) if isinstance(acc, dict) else bool(acc)
    if req == "shopify":
        return g(cfg, "stack", "store", "platform") == "shopify"
    if req == "email":
        return bool(g(cfg, "stack", "crm_or_email", "platform"))
    if req == "checkout_hidden":
        return bool(g(cfg, "stack", "checkout", "hides_checkout_events"))
    if req == "catalog":
        return bool(g(cfg, "stack", "ads", "meta", "catalog_id"))
    return True


def load_checks():
    with open(CHECKS) as f:
        return yaml.safe_load(f)["checks"]


def audit_template(cfg):
    gate0(cfg)
    return [c for c in load_checks() if _applicable(cfg, c)]


def audit(cfg, results):
    checks = audit_template(cfg)
    res = {r["id"].strip(): (r.get("status") or "").strip().lower() for r in results if r.get("id")}
    score = maxs = known = 0
    fails = {s: [] for s in SEV_W}
    blockers_open = []
    areas = {}
    for c in checks:
        st = res.get(c["id"], "unknown") or "unknown"
        if st in ("na", "n/a"):
            continue
        w = SEV_W[c["severity"]]
        maxs += w
        a = areas.setdefault(c["area"], {"score": 0, "max": 0, "open_blockers": []})
        a["max"] += w
        if st != "unknown":
            known += w
        if st == "pass":
            score += w
            a["score"] += w
        else:
            fails[c["severity"]].append({"id": c["id"], "check": c["check"], "status": st, "fix": c.get("fix", "")})
            if c["severity"] == "blocker":
                blockers_open.append(c["id"])
                a["open_blockers"].append(c["id"])
    pct = round(100 * score / maxs, 1) if maxs else 0
    by_area = {k: {"score": round(100 * v["score"] / v["max"], 1) if v["max"] else 0,
                   "open_blockers": v["open_blockers"]} for k, v in sorted(areas.items())}
    site = [by_area[k] for k in ("cro", "site") if k in by_area]
    site_ready = bool(site) and all(not s["open_blockers"] for s in site) and \
        min(s["score"] for s in site) >= float(g(cfg, "growth", "thresholds", "cro_score_min", default=80))
    # Coverage is how much we could check. Health is how much of the checked part passed. Unknown lowers coverage only.
    coverage = round(100 * known / maxs, 1) if maxs else 0
    health = round(100 * score / known, 1) if known and coverage >= AUDIT_MIN_COVERAGE else None
    return {"score": pct, "coverage": coverage, "health": health,
            "gate1": "FAIL" if blockers_open else "PASS", "site_ready": site_ready,
            "by_area": by_area,
            "grade": "A" if pct >= 90 and not blockers_open else "B" if pct >= 75 and not blockers_open else "C" if not blockers_open else "BLOCKED",
            "open_blockers": blockers_open, "fails": {k: v for k, v in fails.items() if v},
            "checked": len(checks), "answered": sum(1 for c in checks if res.get(c["id"]) not in (None, "", "unknown"))}


# ----------------------------------------------------------------------------- growth ladder
STAGES = ["G1", "G2", "G3", "G4", "G5"]
STAGE_NAME = {"G1": "Foundation", "G2": "Proof", "G3": "Audience", "G4": "Convert", "G5": "Scale"}
DEFAULT_GROWTH_THRESHOLDS = {
    "cro_score_min": 80,              # CRO + site area score from the hygiene audit
    "angles_min": 3,                  # written single-line propositions
    "content_bank_with_rights_min": 12,
    "creator_posts_min": 10,
    "reviews_min": 10,
    "warm_pool_min": 10000,           # video viewers 75% + engagers + site visitors, deduplicated estimate
    "orders_30d_min": 30,
    "retargeting_mer_vs_breakeven_min": 1.0,
    "prospecting_mer_vs_breakeven_min": 1.0,
}
# Default monthly split by stage (percent). Override per brand in growth.budget_split.
DEFAULT_SPLIT = {
    "G1": {"site_cro": 35, "content": 20, "creators": 25, "tools": 10, "reserve": 10},
    "G2": {"content": 20, "creators": 35, "paid_audience": 20, "site_cro": 5, "tools": 10, "reserve": 10},
    "G3": {"content": 15, "creators": 25, "paid_audience": 35, "paid_retargeting": 10, "tools": 5, "reserve": 10},
    "G4": {"content": 15, "creators": 15, "paid_audience": 15, "paid_retargeting": 35, "paid_prospecting": 10, "tools": 5, "reserve": 5},
    "G5": {"content": 15, "creators": 15, "paid_audience": 5, "paid_retargeting": 15, "paid_prospecting": 40, "tools": 5, "reserve": 5},
}
TIER_SHIFT = {  # funded brands move points from tools/reserve into produced content; lean stays AI-first
    "lean": {},
    "growth": {"content": 5, "reserve": -5},
    "funded": {"content": 10, "tools": -5, "reserve": -5},
}
NEXT_ACTIONS = {
    "G1": ["Write 3+ single-line propositions with proof (references/growth-playbook.md)",
           "Run the CRO audit on mobile and fix every cro/site blocker before any conversion spend",
           "Fill economics and pass Gate 0; verify purchase/lead tracking fires once"],
    "G2": ["Seed product to nano/micro creators on barter; get ad rights in writing on every post",
           "Make AI-first brand content weekly; log every asset in the content bank with rights",
           "Collect reviews with photos from first buyers and seeded creators"],
    "G3": ["Boost the best creator and brand videos on a cheap video-view objective to cold audiences",
           "Build pools: 75% video viewers, page/IG engagers, site visitors (references/audiences.md)",
           "Keep conversion spend at test level until pools pass the warm-pool threshold"],
    "G4": ["Retarget pools with single-angle creatives, never the video they already watched",
           "Rotate angles per pool; judge with pmos.py lights; reconcile weekly",
           "Add a small prospecting conversion test once retargeting holds break-even"],
    "G5": ["Shift budget to prospecting in 20% steps while blended MER stays above break-even",
           "Move from barter to paid creators for proven formats; refresh angles monthly",
           "Add retention: repeat, referral, win-back"],
}


def growth_cfg(cfg):
    t = dict(DEFAULT_GROWTH_THRESHOLDS)
    t.update({k: v for k, v in (g(cfg, "growth", "thresholds") or {}).items() if v is not None})
    return t


def stage(cfg, audit_res=None, creators_res=None):
    gate0(cfg)
    t = growth_cfg(cfg)
    f = dict(g(cfg, "growth", "facts") or {})
    if audit_res:
        site = [audit_res["by_area"][k] for k in ("cro", "site") if k in audit_res["by_area"]]
        if site:
            f["cro_score"] = min(s["score"] for s in site)
            f["cro_blockers_open"] = sum(len(s["open_blockers"]) for s in site)
    if creators_res:
        f["content_bank_with_rights"] = creators_res["summary"]["assets_with_active_rights"]
        f["creator_posts"] = creators_res["summary"]["posts"]
    angles = g(cfg, "creative", "angles") or []
    f.setdefault("angles", len([a for a in angles if (a.get("line") if isinstance(a, dict) else a)]))
    try:
        be_mer = econ(cfg).get("breakeven_mer")
    except GateError:
        be_mer = None
    tracking = effective_tracking(cfg)

    def crit(label, value, ok, need):
        return {"criterion": label, "value": value, "need": need,
                "status": "measure" if value is None else ("met" if ok else "unmet")}

    def ge(v, x):
        return v is not None and float(v) >= float(x)

    exits = {
        "G1": [crit("Gate 0 config passes", "pass", True, "pass"),
               crit("CRO + site score", f.get("cro_score"), ge(f.get("cro_score"), t["cro_score_min"]) and not f.get("cro_blockers_open"),
                    f">= {t['cro_score_min']} and no open cro/site blockers"),
               crit("Tracking not broken", tracking, tracking in ("ok", "degraded"), "ok or degraded"),
               crit("Single-line propositions written", f.get("angles"), ge(f.get("angles"), t["angles_min"]), f">= {t['angles_min']}")],
        "G2": [crit("Content bank assets with active ad rights", f.get("content_bank_with_rights"),
                    ge(f.get("content_bank_with_rights"), t["content_bank_with_rights_min"]), f">= {t['content_bank_with_rights_min']}"),
               crit("Creator posts live", f.get("creator_posts"), ge(f.get("creator_posts"), t["creator_posts_min"]), f">= {t['creator_posts_min']}"),
               crit("Reviews on site", f.get("reviews_count"), ge(f.get("reviews_count"), t["reviews_min"]), f">= {t['reviews_min']}")],
        "G3": [crit("Warm pool size", f.get("warm_pool_size"), ge(f.get("warm_pool_size"), t["warm_pool_min"]), f">= {t['warm_pool_min']}")],
        "G4": [crit("Retargeting MER / break-even (14 days)",
                    None if f.get("retargeting_mer_14d") is None or not be_mer else round(float(f["retargeting_mer_14d"]) / be_mer, 2),
                    be_mer and ge(f.get("retargeting_mer_14d"), be_mer * t["retargeting_mer_vs_breakeven_min"]),
                    f">= {t['retargeting_mer_vs_breakeven_min']}"),
               crit("Orders last 30 days", f.get("orders_last_30d"), ge(f.get("orders_last_30d"), t["orders_30d_min"]), f">= {t['orders_30d_min']}")],
        "G5": [crit("Prospecting MER / break-even (14 days)",
                    None if f.get("prospecting_mer_14d") is None or not be_mer else round(float(f["prospecting_mer_14d"]) / be_mer, 2),
                    be_mer and ge(f.get("prospecting_mer_14d"), be_mer * t["prospecting_mer_vs_breakeven_min"]),
                    f">= {t['prospecting_mer_vs_breakeven_min']} (sustain while scaling)")],
    }
    computed = "G5"
    for s in STAGES:
        if any(c["status"] != "met" for c in exits[s]):
            computed = s
            break
    override = g(cfg, "growth", "stage_override")
    current = override or computed
    warnings = []
    if override and override != computed:
        warnings.append(f"stage set to {override} by owner, but facts only prove {computed}. "
                        f"Fill the 'measure' items or the plan may spend ahead of the brand.")
    blocked_paid = []
    foundation = all(c["status"] == "met" for c in exits["G1"])
    if STAGES.index(current) >= STAGES.index("G4") and not foundation:
        blocked_paid.append("G1 foundation not proven: conversion spend stays at test level until CRO and tracking pass")
    as_of = f.get("as_of")
    if as_of and (dt.date.today() - parse_date(as_of)).days > 14:
        warnings.append(f"growth facts are from {as_of}; refresh them")
    return {"computed_stage": computed, "stage": current, "foundation_proven": foundation, "stage_name": STAGE_NAME[current],
            "exit_criteria": {s: exits[s] for s in STAGES[:STAGES.index(current) + 1]},
            "next_actions": NEXT_ACTIONS[current], "warnings": warnings, "paid_limits": blocked_paid,
            "plan": plan(cfg, current, _skip_gate=True, foundation_ok=not blocked_paid)}


def plan(cfg, stg=None, budget=None, _skip_gate=False, foundation_ok=True):
    if not _skip_gate:
        gate0(cfg)
        foundation_ok = stage(cfg)["foundation_proven"]
    stg = stg or g(cfg, "growth", "stage_override") or "G1"
    budget = float(budget or g(cfg, "growth", "monthly_marketing_budget") or 0)
    notes = []
    if not budget:
        return {"stage": stg, "note": "growth.monthly_marketing_budget missing; cannot split"}
    tier = g(cfg, "growth", "capital_tier", default="lean")
    split = dict((g(cfg, "growth", "budget_split") or {}).get(stg) or DEFAULT_SPLIT[stg])
    if not (g(cfg, "growth", "budget_split") or {}).get(stg):
        for k, v in TIER_SHIFT.get(tier, {}).items():
            split[k] = max(0, split.get(k, 0) + v)
    tot = sum(split.values())
    if abs(tot - 100) > 0.5:
        notes.append(f"split summed to {tot}; normalised to 100")
    alloc = {k: round(budget * v / tot, 2) for k, v in split.items()}
    paid_keys = [k for k in alloc if k.startswith("paid_")]
    if not foundation_ok:
        for k in ("paid_retargeting", "paid_prospecting"):
            if alloc.get(k):
                cap_test = round(budget * 0.05, 2)
                if alloc[k] > cap_test:
                    held = alloc[k] - cap_test
                    room = max(0.0, budget * 0.20 - alloc.get("site_cro", 0))
                    to_site = min(held, room)
                    alloc["site_cro"] = round(alloc.get("site_cro", 0) + to_site, 2)
                    alloc["reserve"] = round(alloc.get("reserve", 0) + held - to_site, 2)
                    notes.append(f"{k} held to a 5% test until the foundation (CRO + tracking) is proven; "
                                 f"held money goes to site/CRO work first, then reserve")
                    alloc[k] = cap_test
    c = cap(cfg, _skip_gate=True)
    paid_max_month = c["total_daily_budget_max"] * 30.4
    paid = sum(alloc.get(k, 0) for k in paid_keys)
    if paid > paid_max_month:
        scale = paid_max_month / paid
        for k in paid_keys:
            over = alloc[k] * (1 - scale)
            alloc[k] = round(alloc[k] * scale, 2)
            alloc["reserve"] = round(alloc.get("reserve", 0) + over, 2)
        notes.append(f"paid capped at {paid_max_month:.0f}/month by the daily cap; overflow moved to reserve")
    paid = sum(alloc.get(k, 0) for k in paid_keys)
    return {"stage": stg, "tier": tier, "monthly_budget": budget, "allocation": alloc,
            "paid_per_day": round(paid / 30.4, 2), "notes": notes}


# ----------------------------------------------------------------------------- creators and ad rights
def creators(cfg, rows, as_of=None):
    gate0(cfg)
    today = parse_date(as_of) if as_of else dt.date.today()
    warn_days = int(g(cfg, "creators", "rights_warning_days", default=7))
    out, sm = [], {"posts": 0, "spend": 0.0, "views": 0.0, "views_75": 0.0, "assets_with_active_rights": 0,
                   "blockers": 0}
    for r in rows:
        cost = num(r, "fee") + num(r, "product_cost") + num(r, "shipping_cost")
        views, v75 = num(r, "views"), num(r, "views_75")
        posted = bool((r.get("post_date") or "").strip())
        rights = (r.get("ad_rights") or "").strip().lower() in ("yes", "y", "true", "1")
        end = parse_date(r["rights_end"]) if (r.get("rights_end") or "").strip() else None
        in_ads = (r.get("in_ads") or "").strip().lower() in ("yes", "y", "true", "1")
        flags, status = [], "none"
        if rights:
            if end is None:
                status = "active (no end date)"
                flags.append("rights have no end date in writing: get it confirmed")
            elif end < today:
                status = "expired"
            elif (end - today).days <= warn_days:
                status = f"expires in {(end - today).days}d"
            else:
                status = "active"
        if in_ads and (not rights or status == "expired"):
            flags.append("BLOCKER: running in ads without valid rights. Pause the ad now")
            sm["blockers"] += 1
        elif in_ads and status.startswith("expires"):
            flags.append(f"rights {status}: renew or swap the ad before then")
        if posted:
            sm["posts"] += 1
        if rights and status != "expired" and posted:
            sm["assets_with_active_rights"] += 1
        if posted and not rights:
            flags.append("no ad rights: ask before the post goes stale")
        sm["spend"] += cost; sm["views"] += views; sm["views_75"] += v75
        out.append({"creator": r.get("creator") or r.get("handle"), "tier": r.get("tier"), "deal": r.get("deal"),
                    "cost": round(cost, 2), "views": views, "views_75": v75,
                    "cost_per_1k_views": round(cost / views * 1000, 2) if views else None,
                    "cost_per_75_viewer": round(cost / v75, 2) if v75 else None,
                    "watch_75_rate": round(v75 / views, 3) if views else None,
                    "rights": status, "in_ads": in_ads, "flags": flags})
    ranked = sorted([o for o in out if o["cost_per_75_viewer"] and o["rights"] not in ("none", "expired")],
                    key=lambda o: o["cost_per_75_viewer"])
    sm["cost_per_1k_views"] = round(sm["spend"] / sm["views"] * 1000, 2) if sm["views"] else None
    sm["cost_per_75_viewer"] = round(sm["spend"] / sm["views_75"], 2) if sm["views_75"] else None
    return {"summary": sm, "rebook_first": [o["creator"] for o in ranked[:5]], "creators": out}


# ----------------------------------------------------------------------------- due (what a scheduled run should do)
DUE_TASKS = [   # (task, tool, every N days, what it is)
    ("lights", "lights", 1, "daily decisions on fresh rows from the ad account, with pacing"),
    ("reconcile", "reconcile", 7, "store orders against platform purchases; sets tracking status"),
    ("audit", "audit", 7, "weekly hygiene checks"),
]


def due(cfg, last=None, today=None, pending_requests=0):
    """What is due for one brand (or one unit's view of it). `last` maps a task to the date it last ran;
    reconcile is read from the brand file. Setup comes first: nothing else is due until it is ready."""
    today = parse_date(today) if today else dt.date.today()
    last = dict(last or {})
    last["reconcile"] = g(cfg, "measurement", "last_reconciled") or last.get("reconcile")
    st = setup(cfg, str(today))
    items = []
    if not st["ready"]:
        items.append({"task": "setup", "tool": "setup_status", "due": True, "last": None, "days_since": None,
                      "why": "required steps open: " + ", ".join(st["required_open"])})
        return {"date": str(today), "ready": False, "anything_due": True, "items": items}
    for task, tool, every, what in DUE_TASKS:
        when = parse_date(last[task]) if last.get(task) else None
        age = (today - when).days if when else None
        items.append({"task": task, "tool": tool, "every_days": every, "last": str(when) if when else None,
                      "days_since": age, "due": age is None or age >= every,
                      "why": what if age is None or age >= every else f"done {age} days ago" if age else "done today"})
    stale = [r["id"] for r in st["steps"] if r["status"] == "recheck"]
    if stale:
        items.append({"task": "recheck connections", "tool": "setup_status", "due": True, "last": None, "days_since": None,
                      "why": "not read back in over " + str(setup_cfg(cfg)["recheck_days"]) + " days: " + ", ".join(stale)})
    if pending_requests:
        items.append({"task": "approvals", "tool": "list_requests", "due": True, "last": None, "days_since": None,
                      "why": f"{pending_requests} requests wait for an owner or approver"})
    return {"date": str(today), "ready": True, "anything_due": any(i["due"] for i in items), "items": items}


def md_due(rows):
    """rows: [(label, due() result)]."""
    L = ["## What is due"]
    for label, r in rows:
        todo = [i for i in r["items"] if i["due"]]
        L += ["", f"### {label} · " + (f"{len(todo)} due" if todo else "nothing due")]
        L += [f"- **{i['task']}** ({i['tool']}): {i['why']}" + (f". Last ran {i['last']}" if i.get("last") else "")
              for i in todo]
        L += [f"- {i['task']}: {i['why']}" for i in r["items"] if not i["due"]]
    return "\n".join(L)


# ----------------------------------------------------------------------------- portfolio (agency view)
# ----------------------------------------------------------------------------- inputs (numbers still missing)
# from: store = can be worked out from the connected store's orders, so propose a value and ask to confirm.
#       owner = only the owner knows it, so ask.
# zero_ok: "does not apply" is a real answer and is saved as 0.
INPUT_SPEC = {
    "ecommerce": [
        ("economics.ecommerce.avg_discount_rate", "Average discount across orders", "percent", "store",
         "total discounts / gross sales over the last 90 days of orders", True),
        ("economics.ecommerce.return_rate", "Share of delivered orders refunded", "percent", "store",
         "refunded or returned orders / delivered orders over the last 90 days", True),
        ("economics.ecommerce.return_cost_per_order", "Cost of one return (reverse shipping and handling)", "money", "owner", None, True),
        ("economics.ecommerce.shipping_cost_per_order", "Shipping cost per order, if not inside unit cost", "money", "owner", None, True),
        ("economics.ecommerce.payment.gateway_fee_rate", "Payment gateway fee on prepaid orders", "percent", "owner", None, True),
        ("economics.ecommerce.payment.cod_share", "Share of orders paid cash on delivery", "percent", "store",
         "orders whose payment method is cash on delivery / all orders over the last 90 days", True),
        ("economics.ecommerce.payment.rto_rate", "Share of COD orders returned to origin", "percent", "owner", None, True),
        ("economics.ecommerce.payment.rto_cost_per_order", "Cost of one RTO (forward and reverse shipping)", "money", "owner", None, True),
    ],
    "lead_gen": [
        ("economics.lead_gen.value_per_customer", "Gross profit from one closed customer", "money", "owner", None, False),
        ("economics.lead_gen.lead_to_customer_rate", "Share of leads that become customers", "percent", "store",
         "closed customers / leads in the CRM over the last 90 days", False),
        ("economics.lead_gen.qualified_rate", "Share of leads that are qualified", "percent", "store",
         "qualified leads / all leads in the CRM over the last 90 days", False),
        ("economics.lead_gen.days_to_close", "Days from lead to closed customer", "number", "store",
         "median days from lead created to closed in the CRM", False),
    ],
    "app": [("economics.app.ltv_per_install", "Gross profit per install over the payback window", "money", "owner", None, False),
            ("economics.app.install_to_paid_rate", "Share of installs that pay", "percent", "owner", None, False)],
    "local_service": [("economics.local_service.value_per_booking", "Gross profit from one booking", "money", "owner", None, False),
                      ("economics.local_service.enquiry_to_booking_rate", "Share of enquiries that book", "percent", "owner", None, False)],
    "subscription": [("economics.subscription.monthly_gross_profit", "Gross profit per subscriber per month", "money", "owner", None, False),
                     ("economics.subscription.expected_months", "Months a subscriber stays", "number", "owner", None, False),
                     ("economics.subscription.trial_to_paid_rate", "Share of trials that pay", "percent", "owner", None, False)],
}
INPUT_COMMON = [
    ("guardrails.daily_cap", "Hard daily ceiling across all ad platforms", "money", "owner", None, False),
    ("guardrails.monthly_budget", "Monthly ad budget", "money", "owner", None, False),
]
INPUT_ASK = {
    "claude": "Do not list these as a paragraph. Ask with the client's question widget when it has one: at most 4 "
              "questions a round, each with the options given, required ones first. If there is no widget, ask one "
              "short question per message.",
    "chatgpt": "Ask one short question per message with the options as a numbered list. Required ones first.",
    "app": "Draw these as one form: a number field per input, a 'use this value' button where a proposal exists, "
           "and a 'not known yet' switch. Save with update_brand.",
    "other": "Ask one short question per message with the options given. Required ones first.",
}


def inputs(cfg, surface="other"):
    """Every number the brand file still needs, as questions a client can show as a form or as choices."""
    model = cfg.get("business_model")
    cur = g(cfg, "brand", "currency") or ""
    errors, _ = validate(cfg)
    blocking = " ".join(errors)
    out = []

    def add(path, label, kind, src, how, zero_ok, required=None):
        req = (path in blocking or path.split(".")[-1] in blocking) if required is None else required
        opts = []
        if src == "store":
            opts.append("Use the value worked out from the store (show it)")
        opts.append("Type the number")
        if zero_ok:
            opts.append("Does not apply (save 0)")
        if not req:
            opts.append("Not known yet (leave empty)")
        out.append({"path": path, "question": label + (" (%)" if kind == "percent" else f" ({cur})" if kind == "money" and cur else ""),
                    "kind": kind, "required": bool(req), "from": src, "read_from_store": how, "options": opts,
                    "save_as": "a fraction, e.g. 0.12 for 12%" if kind == "percent" else "a number"})

    if model == "ecommerce":
        for p in g(cfg, "economics", "ecommerce", "products") or []:
            n = p.get("name") or "the product"
            if p.get("price") is None:
                add("economics.ecommerce.products", f"Selling price of {n}", "money", "store", "the product's price in the store", False, True)
            if p.get("unit_cost_all_in") is None:
                add("economics.ecommerce.products", f"Unit cost of {n}, making and packaging", "money", "owner", None, False, True)
    for path, label, kind, src, how, zero_ok in INPUT_SPEC.get(model, []) + INPUT_COMMON:
        d = cfg
        for k in path.split("."):
            d = d.get(k) if isinstance(d, dict) else None
        if d is None:
            add(path, label, kind, src, how, zero_ok)
    ex = cfg.get("exclusions") or {}
    if not any(ex.get(k) for k in ("customer_names", "emails", "email_domains", "order_tags")):
        out.append({"path": "exclusions", "question": "Test or internal orders to leave out of sales", "kind": "list",
                    "required": False, "from": "store",
                    "read_from_store": "orders with staff emails, the brand's own domain, zero value, or tags like test, internal, sample, gift",
                    "options": ["Use the list found in the store (show it)", "Type names, emails or tags", "There are none"],
                    "save_as": "exclusions.customer_names / emails / email_domains / order_tags"})
    out.sort(key=lambda q: (not q["required"], q["from"] != "store"))
    s = surface_of(surface)
    return {"surface": s, "open": len(out), "required_open": sum(q["required"] for q in out),
            "first": "For every input marked from the store, work the value out from the connected store before asking, "
                     "show it with the period and the count behind it, and ask only for a yes or a correction.",
            "ask": INPUT_ASK[s], "inputs": out}


def md_inputs(r, name=None):
    if not r["inputs"]:
        return f"## Inputs{' · ' + name if name else ''}: nothing missing"
    L = [f"## Inputs{' · ' + name if name else ''}: {r['open']} open, {r['required_open']} required",
         "| Ask | Needed | From | Save to | Options |", "|---|---|---|---|---|"]
    for q in r["inputs"]:
        L.append(f"| {q['question']} | {'required' if q['required'] else 'optional'} | "
                 f"{'store: ' + q['read_from_store'] if q['from'] == 'store' else 'owner'} | `{q['path']}` as {q['save_as']} | "
                 f"{' / '.join(q['options'])} |")
    L += ["", f"First: {r['first']}", f"How to ask: {r['ask']}"]
    return "\n".join(L)


# ----------------------------------------------------------------------------- learning from past decisions
# Every logged call is checked against what the ad set did afterwards. The result is a verdict per decision and, once
# there are enough of one kind, a lesson. A lesson is a suggestion to the owner. It never changes a rule by itself.
LEARN_KINDS = (("pause", ("pause", "kill", "stop", "retire", "turn off")),
               ("scale", ("scale", "raise", "increase", "graduate")),
               ("hold", ("hold", "keep", "wait", "cut", "lower", "decrease", "reduce")))
LEARN_GOOD = ("held", "followed", "recovered")
LEARN_BAD = ("did not hold", "not followed", "still losing")
LEARN_MIN = 5           # judged calls of one kind before a lesson is drawn
LEARN_MIN_DAYS = 3      # counted days after a call before it is judged
LEARN_BEFORE_DAYS = 7


def learn_kind(action):
    a = _norm(action)
    for kind, words in LEARN_KINDS:
        if any(w in a for w in words):
            return kind
    return None


def _learn_item(item):
    return re.sub(r"^\[[^\]]*\]\s*", "", str(item or "")).strip()


def learn(cfg, decisions, rows, as_of=None, platform=None):
    """Judge logged decisions against the daily rows that came after them.

    decisions: date, item (the ad set or campaign name), action, check_on, and optionally outcome (already judged).
    rows: daily rows as for lights (name, date, spend, results)."""
    e = econ(cfg)
    be = e["lights"]["keep_at_or_below"]
    platform = platform_of(platform, rows, cfg)
    d, m = decision_cfg(cfg, platform), measure_cfg(cfg, platform)
    today = parse_date(as_of) if as_of else dt.date.today()
    counted_to = today - dt.timedelta(days=int(m["attribution_lag_days"]))
    by_name = {}
    for r in rows or []:
        if r.get("date") and r.get("name"):
            by_name.setdefault(str(r["name"]).strip(), []).append((parse_date(r["date"]), num(r, "spend"), num(r, "results")))

    def total(days):
        return sum(x[1] for x in days), sum(x[2] for x in days)

    target = e["lights"]["scale_at_or_below"]
    judged, pending, skipped, rollbacks = [], [], [], []

    def rollback(base, on):
        """A raise that costs over 1.5 times the target is cut back now, without waiting for the check date."""
        days = by_name.get(base["item"]) or []
        after = [x for x in days if on < x[0] <= counted_to]
        a_spend, a_k = total(after)
        if (counted_to - on).days < LEARN_MIN_DAYS or a_spend < ROLLBACK_AT * target:
            return
        cost = a_spend / a_k if a_k else None
        if cost is None or cost > ROLLBACK_AT * target:
            rollbacks.append(dict(base, spend=round(a_spend, 2), results=a_k, cost_per_result=round(cost, 2) if cost else None,
                                  limit=round(ROLLBACK_AT * target, 2),
                                  do="cut the budget back 20 to 30 percent now, hold two weeks, then raise 10 percent a week"))

    for row in decisions or []:
        item, action = _learn_item(row.get("item")), str(row.get("action") or "").strip()
        base = {"date": str(row.get("date") or "")[:10], "item": item, "action": action}
        kind = learn_kind(action)
        if not kind or not item or not base["date"]:
            skipped.append(dict(base, why="not a scale, pause or hold call on a named item"))
            continue
        base["kind"] = kind
        if str(row.get("outcome") or "").strip():
            judged.append(dict(base, verdict=_norm(row["outcome"]), why="judged earlier", new=False))
            continue
        on = parse_date(base["date"])
        check = parse_date(row["check_on"]) if str(row.get("check_on") or "").strip() else on + dt.timedelta(days=7)
        if kind == "scale":
            rollback(base, on)
        if check > today:
            pending.append(dict(base, check_on=str(check), why="check date not reached"))
            continue
        days = by_name.get(item)
        if not days:
            pending.append(dict(base, check_on=str(check), why=f"no rows named '{item}': send daily rows that cover it"))
            continue
        before = [x for x in days if on - dt.timedelta(days=LEARN_BEFORE_DAYS) <= x[0] < on]
        after = [x for x in days if on < x[0] <= counted_to]
        span = (counted_to - on).days
        if span < LEARN_MIN_DAYS:
            pending.append(dict(base, check_on=str(check), why=f"only {max(span, 0)} counted days since the call"))
            continue
        (b_spend, b_k), (a_spend, a_k) = total(before), total(after)
        if a_k > 0 and a_spend / a_k <= be:
            state = "earning"
        elif a_spend > 0 and a_spend / pois_upper(a_k, float(d["pause_confidence"])) > be:
            state = "losing"
        else:
            state = "unclear"
        b_day = b_spend / max(len({x[0] for x in before}), 1)
        a_day = a_spend / max(span, 1)
        if kind == "pause":
            followed = a_day <= 0.1 * b_day if b_day > 0 else a_spend == 0
            verdict = "followed" if followed else "not followed"
            why = (f"spend fell from {b_day:.0f} to {a_day:.0f} a day" if followed else
                   f"still spending {a_day:.0f} a day after the call ({state})")
        elif a_spend <= 0:
            verdict, why = "unclear", "no spend after the call"
        elif kind == "scale":
            verdict = {"earning": "held", "losing": "did not hold"}.get(state, "unclear")
            why = f"{a_k:.0f} results for {a_spend:.0f} after the call"
        else:
            verdict = {"earning": "recovered", "losing": "still losing"}.get(state, "unclear")
            why = f"{a_k:.0f} results for {a_spend:.0f} after the call"
        judged.append(dict(base, verdict=verdict, why=why, new=True, days_after=span,
                           before={"spend": round(b_spend, 2), "results": b_k,
                                   "cost_per_result": round(b_spend / b_k, 2) if b_k else None},
                           after={"spend": round(a_spend, 2), "results": a_k,
                                  "cost_per_result": round(a_spend / a_k, 2) if a_k else None}))

    summary, lessons = {}, []
    for kind, _ in LEARN_KINDS:
        mine = [j for j in judged if j["kind"] == kind]
        good = sum(1 for j in mine if j["verdict"] in LEARN_GOOD)
        bad = sum(1 for j in mine if j["verdict"] in LEARN_BAD)
        summary[kind] = {"good": good, "bad": bad, "unclear": len(mine) - good - bad}
        n = good + bad
        if not mine:
            continue
        if n < LEARN_MIN:
            lessons.append({"kind": kind, "lesson": f"{n} of {LEARN_MIN} judged {kind} calls so far: too few to learn from",
                            "suggest": None})
        elif kind == "scale" and bad / n >= 0.5:
            lessons.append({"kind": kind, "lesson": f"{bad} of {n} scale calls did not hold after the raise",
                            "suggest": f"scale in smaller steps (decision.scale_step_max, now {d['scale_step_max']}) or ask for "
                                       f"more results first (decision.min_results_to_scale, now {d['min_results_to_scale']})"})
        elif kind == "pause" and bad / n >= 0.3:
            lessons.append({"kind": kind, "lesson": f"{bad} of {n} pause calls were not acted on",
                            "suggest": "agree who pauses in the ad account and by when; the rule did its part"})
        elif kind == "hold" and bad / n >= 0.5:
            lessons.append({"kind": kind, "lesson": f"{bad} of {n} held items were still losing at their check date",
                            "suggest": f"stop tests sooner (decision.max_test_spend_multiple, now {d['max_test_spend_multiple']})"})
        else:
            lessons.append({"kind": kind, "lesson": f"{good} of {n} {kind} calls went as expected: no change needed",
                            "suggest": None})
    return {"as_of": str(today), "counted_to": str(counted_to), "break_even": be, "judged": judged, "pending": pending,
            "skipped": skipped, "summary": summary, "lessons": lessons, "rollbacks": rollbacks,
            "outcome_rows": [{"date": j["date"], "item": j["item"], "action": j["action"], "outcome": j["verdict"],
                              "outcome_on": str(today), "why": j["why"]} for j in judged if j.get("new")],
            "note": "A lesson is a suggestion for the owner. It never changes a rule by itself: a change to the brand "
                    "file goes through the owner like any other."}


def md_learn(r):
    L = [f"# What past decisions taught us ({r['as_of']})", "",
         f"Counted to {r['counted_to']}. Break-even cost per result {r['break_even']:.2f}.", ""]
    new = [j for j in r["judged"] if j.get("new")]
    if new:
        L += ["| Date | Item | Call | Outcome | Why |", "|---|---|---|---|---|"]
        L += [f"| {j['date']} | {j['item']} | {j['action']} | **{j['verdict']}** | {j['why']} |" for j in new]
    else:
        L.append("No decision reached its check date since the last review.")
    for x in r.get("rollbacks") or []:
        L += ["", f"**ROLL BACK {x['item']}:** since the raise on {x['date']} it cost "
                  f"{x['cost_per_result'] if x['cost_per_result'] else 'no result for ' + format(x['spend'], '.0f')}"
                  f"{' a result' if x['cost_per_result'] else ''}, over the limit {x['limit']:.0f} (1.5 times target). "
                  f"Suggest: {x['do']}. Owner decides."]
    if r["pending"]:
        L += ["", "Waiting: " + "; ".join(f"{p['item']} ({p['why']})" for p in r["pending"])]
    L += ["", "## Score so far", "| Kind | As expected | Not | Unclear |", "|---|---|---|---|"]
    L += [f"| {k} | {v['good']} | {v['bad']} | {v['unclear']} |" for k, v in r["summary"].items()]
    if r["lessons"]:
        L += ["", "## Lessons"]
        L += [f"- {x['lesson']}." + (f" Suggest: {x['suggest']}. Owner decides." if x["suggest"] else "") for x in r["lessons"]]
    if r["outcome_rows"]:
        L += ["", "Write each outcome above back to the decision log (columns outcome, outcome_on)."]
    L += ["", r["note"]]
    return "\n".join(L)


# ----------------------------------------------------------------------------- setup (connections)
# Required steps must be answered (connected, or manual with a named export) before scale, pause or budget calls.
# Optional steps can be connected, done by hand, or skipped.
SETUP_STEPS = [
    {"id": "brand_file", "title": "Brand file passes Gate 0", "required": True, "derived": True,
     "why": "every number and decision is computed from it"},
    {"id": "ads", "title": "Ad platform", "required": True, "providers": ["meta", "google", "tiktok", "other"],
     "why": "spend, results and budgets for lights, ads, pacing and change_check"},
    {"id": "sales", "title": "Store or CRM that counts sales", "required": True,
     "providers": ["shopify", "woocommerce", "crm", "sheet", "other"],
     "why": "the store or CRM is the truth for sales; reconcile and Gate 2 need it"},
    {"id": "checkout", "title": "Checkout or payments", "required": False,
     "why": "paid, failed and COD orders when checkout runs outside the store"},
    {"id": "email", "title": "Email, WhatsApp or CRM messaging", "required": False,
     "why": "owned revenue and repeat buyers, kept apart from paid results"},
    {"id": "analytics", "title": "Site analytics", "required": False,
     "providers": ["ga4", "clarity", "hotjar", "other"],
     "why": "sessions, funnel steps, phone share and where visitors drop on the page (a recording tool such as Clarity counts)"},
    {"id": "reviews", "title": "Reviews", "required": False, "why": "proof for G2 and for creative angles"},
    {"id": "social", "title": "Organic social", "required": False, "why": "content bank, video viewers and warm pools"},
    {"id": "creative", "title": "Creative tools", "required": False, "why": "making the weekly new ads"},
    {"id": "memory", "title": "Decision memory (a sheet, database or doc the assistant can write to)", "required": False,
     "providers": ["google sheets", "notion", "drive", "airtable", "other"],
     "why": "keeps the decision log, run dates and lessons between chats when there is no backend"},
]
SETUP_IDS = [s["id"] for s in SETUP_STEPS]
SETUP_STATUS = ("connected", "manual", "skipped")
DEFAULT_SETUP = {"recheck_days": 30}


def setup_cfg(cfg):
    d = dict(DEFAULT_SETUP)
    d.update({k: v for k, v in (cfg.get("setup") or {}).items() if k in DEFAULT_SETUP and v is not None})
    return d


def _setup_step(step):
    for s in SETUP_STEPS:
        if s["id"] == step:
            return s
    raise GateError(f"unknown setup step '{step}'; one of {', '.join(SETUP_IDS)}")


def setup_record(cfg, step, provider, status, account=None, via=None, evidence=None, actor=None, today=None):
    """Write one connection answer into cfg['setup']['connections'][step][provider]. Returns the record."""
    s = _setup_step(step)
    if s.get("derived"):
        raise GateError(f"'{step}' is not recorded by hand: it is done when validate passes")
    if status not in SETUP_STATUS:
        raise GateError(f"status must be one of {', '.join(SETUP_STATUS)}")
    if status == "skipped" and s["required"]:
        raise GateError(f"'{step}' is required and cannot be skipped. Connect it, or record it as manual and say "
                        f"where the export comes from and who pulls it")
    provider = _norm(provider) if status != "skipped" else "none"
    if not provider or not re.match(r"^[a-z0-9][a-z0-9 ._-]{0,40}$", provider):
        raise GateError("provider is needed, e.g. meta, google, shopify, crm")
    if status in ("connected", "manual") and not str(evidence or "").strip():
        raise GateError("evidence is needed: for connected, what was read back (account name, currency, last 7 days); "
                        "for manual, where the export comes from and who pulls it")
    rec = {"status": status, "account": account or None, "via": via or None, "evidence": (evidence or "").strip() or None,
           "checked": str(today or dt.date.today()), "by": actor or None}
    conns = cfg.setdefault("setup", {}).setdefault("connections", {})
    if not isinstance(conns.get(step), dict):
        conns[step] = {}
    if status == "skipped":
        conns[step] = {"none": rec}
    else:
        conns[step].pop("none", None)
        conns[step][provider] = rec
    return rec


def setup(cfg, today=None):
    """Where the brand is in setup. ready is False while any required step is open."""
    today = parse_date(today) if today else dt.date.today()
    recheck = int(setup_cfg(cfg)["recheck_days"])
    conns = g(cfg, "setup", "connections") or {}
    errors, _ = validate(cfg)
    steps = []
    for s in SETUP_STEPS:
        row = {"id": s["id"], "title": s["title"], "required": s["required"], "why": s["why"], "providers": [], "note": ""}
        if s.get("derived"):
            row["status"] = "done" if not errors else "todo"
            row["note"] = "" if not errors else f"{len(errors)} Gate 0 errors: fill the brand file with the owner's numbers"
        else:
            recs = conns.get(s["id"]) if isinstance(conns.get(s["id"]), dict) else {}
            live = {p: r for p, r in recs.items() if isinstance(r, dict) and r.get("status") in ("connected", "manual")}
            stale = []
            for p, r in live.items():
                age = (today - parse_date(r["checked"])).days if r.get("checked") else None
                old = r["status"] == "connected" and (age is None or age > recheck)
                if old:
                    stale.append(p)
                row["providers"].append({"provider": p, "status": r["status"], "account": r.get("account"),
                                         "checked": r.get("checked"), "stale": old})
            if live:
                row["status"] = "recheck" if len(stale) == len(live) else "done"
                if row["status"] == "recheck":
                    row["note"] = f"last checked over {recheck} days ago: read it again and record it"
            elif any(isinstance(r, dict) and r.get("status") == "skipped" for r in recs.values()) and not s["required"]:
                row["status"] = "skipped"
            else:
                row["status"] = "todo"
                if s.get("providers"):
                    row["note"] = "one of: " + ", ".join(s["providers"])
        steps.append(row)
    required_open = [r["id"] for r in steps if r["required"] and r["status"] == "todo"]
    optional_open = [r["id"] for r in steps if not r["required"] and r["status"] == "todo"]
    nxt = (required_open or [r["id"] for r in steps if r["status"] == "recheck"] or optional_open or [None])[0]
    return {"ready": not required_open, "required_open": required_open, "optional_open": optional_open,
            "next": nxt, "steps": steps}


def setup_gate(cfg):
    r = setup(cfg)
    if not r["ready"]:
        raise GateError("SETUP INCOMPLETE: " + ", ".join(r["required_open"]) + " still open. Scale, pause and budget "
                        "calls wait for the required steps. Run setup_status and finish them: connect the source, or "
                        "record it as manual with where the export comes from.")
    return r


# The same checklist, a different way to do it on each surface.
SURFACES = ("claude", "chatgpt", "app", "other")
SETUP_HOW = {
    "claude": {
        "label": "Claude",
        "ask": "Ask in the chat, one step at a time. Use a choice question where the client offers one.",
        "connect": "Sources are Claude connectors. The user adds one under Settings, Connectors, and signs in there. "
                   "Then look for its tools in this session and read the account back.",
        "ads": "Meta Ads or Google Ads connector: list the ad accounts, let the user pick, read the last 7 days of spend.",
        "sales": "Shopify connector (or the store's own): read the store name, currency, timezone and the last 7 days of orders.",
        "manual": "No connector: the user exports a CSV and gives the file path, or pastes the rows.",
        "files": "CSV paths on this computer work (adsets_csv, orders_csv).",
    },
    "chatgpt": {
        "label": "ChatGPT",
        "ask": "Ask in the chat, one short question at a time. Do not assume any tool outside this server exists.",
        "connect": "Sources are ChatGPT apps. The user adds one under Settings, Apps and connectors, and signs in there. "
                   "Use it only if its tools show up in this chat. If they do not, go manual for that step.",
        "ads": "If an ads app is present, read the account and the last 7 days. Otherwise ask for an Ads Manager export "
               "(ad set by day) uploaded to the chat.",
        "sales": "If a store app is present, read the store and the last 7 days of orders. Otherwise ask for the store's "
                 "orders export uploaded to the chat.",
        "manual": "The user uploads the CSV to the chat. Read it and pass the rows to the tool.",
        "files": "This server cannot see the user's disk here. Always pass rows (adsets, orders), never a file path.",
    },
    "app": {
        "label": "the app",
        "ask": "The app shows this checklist as screens. Do not ask in chat for anything the screen collects.",
        "connect": "The app signs the user in to each source itself and calls record_connection when the read-back passes.",
        "ads": "Connect button for Meta or Google, then an account picker. The app records the account id.",
        "sales": "Connect button for the store or CRM. The app records the store handle.",
        "manual": "Upload box on the same screen. The app records the step as manual with the file source.",
        "files": "The app passes rows or a path it owns.",
    },
    "other": {
        "label": "this client",
        "ask": "Ask in the chat, one step at a time.",
        "connect": "Use whatever connector for the source is available in this session, read only. If none, go manual.",
        "ads": "Read the ad account and the last 7 days of spend, or ask for an export.",
        "sales": "Read the store or CRM and the last 7 days of orders, or ask for an export.",
        "manual": "The user gives a CSV path or pastes the rows.",
        "files": "Pass rows when a file path is not reachable.",
    },
}


def surface_of(name):
    """Map a client name (MCP clientInfo.name, or a setting) to a surface."""
    n = _norm(name)
    if n in SURFACES:
        return n
    if "claude" in n or "anthropic" in n:
        return "claude"
    if "chatgpt" in n or "openai" in n:
        return "chatgpt"
    if "pmos" in n or "performance marketing os" in n:
        return "app"
    return "other"


def setup_view(cfg, surface="other", today=None):
    """setup() plus how each open step is done on this surface. This is what an app renders."""
    r = setup(cfg, today)
    how = SETUP_HOW[surface_of(surface)]
    r["surface"] = surface_of(surface)
    r["how"] = {k: how[k] for k in ("ask", "connect", "manual", "files")}
    for s in r["steps"]:
        if s["id"] == "brand_file":
            s["how"] = "Fill the brand file with the owner's real numbers until validate passes."
        else:
            s["how"] = how.get(s["id"]) or how["connect"]
        s["actions"] = [] if s["status"] in ("done", "skipped") or s["id"] == "brand_file" else (
            ["connect", "manual"] + ([] if s["required"] else ["skip"]))
    return r


def md_setup(r, name=None):
    mark = {"done": "done", "recheck": "recheck", "skipped": "skipped", "todo": "TO DO"}
    L = [f"## Setup{' · ' + name if name else ''}: " + ("ready" if r["ready"] else "not ready, " +
                                                        str(len(r["required_open"])) + " required step(s) open"),
         "| Step | Needed | Status | With | Why |", "|---|---|---|---|---|"]
    for s in r["steps"]:
        w = ", ".join(f"{p['provider']} ({p['status']}{', ' + str(p['account']) if p.get('account') else ''})"
                      for p in s["providers"]) or s["note"] or "-"
        if s["providers"] and s["note"]:
            w += "; " + s["note"]
        L.append(f"| {s['id']}: {s['title']} | {'required' if s['required'] else 'optional'} | {mark[s['status']]} | {w} | {s['why']} |")
    if r["next"]:
        L.append(f"\nNext step: {r['next']}")
    else:
        L.append("\nNothing left to set up.")
    if r.get("how"):
        L.append(f"\n### How to do it in {SETUP_HOW[r['surface']]['label']}")
        L += [f"- Asking: {r['how']['ask']}", f"- Connecting: {r['how']['connect']}"]
        L += [f"- {s['id']}: {s['how']}" for s in r["steps"] if s["status"] in ("todo", "recheck")]
        L += [f"- No connector: {r['how']['manual']}", f"- Files: {r['how']['files']}"]
    return "\n".join(L)


def portfolio(paths):
    rows = []
    for p in paths:
        try:
            c = load(p)
        except Exception as ex:  # noqa: BLE001
            rows.append({"file": os.path.basename(p), "gate0": f"unreadable: {ex}"}); continue
        errors, warnings = validate(c)
        sh = shape(c)
        r = _portfolio_row(c, errors)
        r.update({"file": os.path.basename(p), "brand": g(c, "brand", "name"), "model": c.get("business_model"),
                  "tier": g(c, "growth", "capital_tier"), "shape": sh["shape"], "units": sh["units"]})
        if not errors:
            s = stage(c)
            r["stage"] = s["stage"] + (" (computed " + s["computed_stage"] + ")" if s["stage"] != s["computed_stage"] else "")
        unit_rows = []
        for uid in unit_ids(c):
            try:
                uc = resolve(c, uid)
                ue, _ = validate(uc)
            except Exception as ex:  # noqa: BLE001
                unit_rows.append({"unit": uid, "brand": f"↳ {uid}", "gate0": "FAIL", "attention": f"fix config: {ex}"}); continue
            ur = _portfolio_row(uc, ue)
            ur.update({"unit": uid, "brand": f"↳ {g(uc, '_unit', 'name') or uid}", "model": uc.get("business_model"),
                       "daily_cap": g(uc, "guardrails", "daily_cap")})
            unit_rows.append(ur)
        if unit_rows:
            # a brand with units is as healthy as its weakest unit
            order = ["fix config", "reconcile", "ok"]
            worst = min((u["attention"] if u["attention"] in order else "fix config" for u in unit_rows), key=order.index)
            if not errors:
                r["attention"] = worst
            r["tracking"] = "by unit"
            r["reconciled_days_ago"] = None
            r["cap_allocated"] = sum(float(u.get("daily_cap") or 0) for u in unit_rows)
        rows.append(r)
        rows.extend(unit_rows)
    return {"brands": rows}


def _portfolio_row(c, errors):
    r = {"gate0": "FAIL" if errors else "PASS", "errors": len(errors), "tracking": effective_tracking(c)}
    lr = g(c, "measurement", "last_reconciled")
    r["reconciled_days_ago"] = (dt.date.today() - parse_date(lr)).days if lr else None
    if not errors:
        e = econ(c)
        r["breakeven_cpa"] = e["breakeven_cpa"]
        r["assumptions"] = len(e["assumptions"])
    stale = r["reconciled_days_ago"] is None or r["reconciled_days_ago"] > measure_cfg(c)["reconcile_max_age_days"]
    r["attention"] = ("fix config" if errors else "reconcile" if r["tracking"] in ("unknown", "broken") or stale
                      else "ok")
    return r


def md_portfolio(r):
    L = ["## Portfolio", "| Brand | Run as | Model | Tier | Gate 0 | Stage | Break-even | Tracking | Reconciled | Needs |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for b in r["brands"]:
        run_as = "" if b.get("unit") else b.get("shape", "-") + (f", {b['units']} units" if b.get("units") else "")
        L.append(f"| {b.get('brand') or b.get('file')} | {run_as} | {b.get('model') or '-'} | {b.get('tier') or '-'} | {b['gate0']} | "
                 f"{b.get('stage', '-')} | {b.get('breakeven_cpa', '-')} | {b.get('tracking', '-')} | "
                 f"{'-' if b.get('reconciled_days_ago') is None else str(b['reconciled_days_ago']) + 'd ago'} | {b['attention']} |")
    return "\n".join(L)


def md_stage(r):
    L = [f"## Stage {r['stage']} · {r['stage_name']}" + (f" (facts prove {r['computed_stage']})" if r["stage"] != r["computed_stage"] else "")]
    for s, cs in r["exit_criteria"].items():
        L.append(f"\n**{s} {STAGE_NAME[s]} exit**")
        for c in cs:
            mark = {"met": "✅", "unmet": "❌", "measure": "❓"}[c["status"]]
            L.append(f"- {mark} {c['criterion']}: {c['value'] if c['value'] is not None else 'not measured'} (need {c['need']})")
    L.append("\n**Next actions**")
    L += [f"{i + 1}. {a}" for i, a in enumerate(r["next_actions"])]
    p = r["plan"]
    if p.get("allocation"):
        L.append(f"\n**Budget {p['monthly_budget']:.0f}/month · tier {p['tier']} · paid ≈ {p['paid_per_day']:.0f}/day**")
        L += [f"- {k}: {v:.0f}" for k, v in p["allocation"].items()]
        L += [f"- note: {n}" for n in p["notes"]]
    else:
        L.append(f"\n{p.get('note')}")
    L += [f"- ⚠ {w}" for w in r["warnings"] + r["paid_limits"]]
    return "\n".join(L)


# ----------------------------------------------------------------------------- markdown
# ----------------------------------------------------------------------------- creative level (ads inside ad sets)
ITERATION_BRIEF = [
    "Same footage, 3 new hooks in the first 3 seconds (question, bold claim, product close-up)",
    "Same script, 2 other creators saying it in their own words",
    "Same concept as a static: one frame plus the winning line",
    "Same concept, different single angle as the opening line (uniqueness, material, value)",
    "Same video, new first frame/thumbnail and on-screen text",
    "A 6-8s cut-down and a longer version with the proof moment first",
]


def ads(cfg, rows, tracking=None, as_of=None, audience_sizes=None, platform=None, store_rows=None):
    """Judge creatives inside each ad set and plan graduations. Rows need: adset, ad, spend, results
    (+ optional creator, angle, date, revenue, impressions, clicks, frequency)."""
    d = decision_cfg(cfg)
    sep = " || "
    keyed = []
    for r in rows:
        r2 = dict(r)
        if not (r.get("adset") and (r.get("ad") or r.get("name"))):
            raise GateError("creative rows need 'adset' and 'ad' columns")
        r2["name"] = f"{r['adset']}{sep}{r.get('ad') or r.get('name')}"
        keyed.append(r2)
    meta = {}
    for r in rows:
        meta[f"{r['adset']}{sep}{r.get('ad') or r.get('name')}"] = {"creator": r.get("creator", ""), "angle": r.get("angle", "")}
    base = lights(cfg, keyed, tracking, as_of, platform, store_rows)
    be = base["thresholds"]["keep_at_or_below"]
    sizes = {k: float(v) for k, v in (audience_sizes or {}).items() if v not in (None, "")}
    groups = {}
    for a in base["adsets"]:
        adset, ad = a["name"].split(sep, 1)
        a = dict(a, adset=adset, ad=ad, **meta.get(a["name"], {}))
        a["flags"] = [x for x in a.get("flags", []) if not x.startswith(("STARVED", "LEARNING LIMITED"))]
        groups.setdefault(adset, []).append(a)
    out = []
    for adset, items in groups.items():
        tot_res = sum(i.get("results", 0) or 0 for i in items)
        tot_spend = sum(i.get("spend", 0) or 0 for i in items)
        graduates = []
        for i in items:
            share = (i.get("results", 0) or 0) / tot_res if tot_res else 0
            i["share_of_results"] = round(share, 3)
            i["share_of_spend"] = round((i.get("spend", 0) or 0) / tot_spend, 3) if tot_spend else 0
            act = i["action"]
            if act == "BAD DATA":
                i["creative_action"] = "BAD DATA"
            elif act.endswith("PAUSE") or act == "PAUSE":
                i["creative_action"] = "KILL AD" if not act.startswith("CONFIRM") else "CONFIRM KILL AD"
            elif act == "WAIT" and (i.get("spend", 0) or 0) < be * d["undertested_spend_multiple"]:
                i["creative_action"] = "UNDERTESTED"
                i["why"] = (f"only {i.get('spend', 0):.0f} spent ({i['share_of_spend']:.0%} of the ad set): Meta never really "
                            f"tested it. Not a loser yet. Leave it, or retest it in a fresh ad set only if the angle matters")
            elif act in ("SCALE", "CONFIRM SCALE") and (i.get("results", 0) or 0) >= d["graduate_min_results"] \
                    and share >= min(d["graduate_min_share"], 2 / len(items)) and len(items) >= 2:
                i["creative_action"] = "GRADUATE" if act == "SCALE" else "CONFIRM GRADUATE"
                i["why"] = (f"proven under break-even: {i['results']:.0f} results at {i['cpa']:.0f}, worst case "
                            f"{i['cpa_range'][1]}, {share:.0%} of the ad set's results")
                graduates.append(i)
            elif act in ("SCALE", "CONFIRM SCALE"):
                i["creative_action"] = "KEEP"
                i["why"] = (f"proven under break-even at {i['cpa']:.0f}, but below the graduation bar "
                            f"({d['graduate_min_results']} results and {min(d['graduate_min_share'], 2 / len(items)):.0%} of the ad set)")
            elif act == "KEEP":
                i["creative_action"] = "KEEP"
            elif act == "VERIFY TRACKING":
                i["creative_action"] = "VERIFY TRACKING"
            else:
                i["creative_action"] = act
            if any(f.startswith("RETIRE AD") for f in i.get("flags", [])) and i["creative_action"] in ("KEEP", "HOLD", "WAIT"):
                i["creative_action"] = "RETIRE AD"
        plans = []
        for gw in graduates:
            size = sizes.get(adset)
            if size is not None and size < d["graduate_min_audience"]:
                where = (f"Audience is {size:.0f}, under {d['graduate_min_audience']:.0f}: do NOT split it. Add the iterations "
                         f"inside '{adset}' and move this winner into a new, larger audience (e.g. broad prospecting) as its own ad set.")
            elif size is None:
                where = (f"Audience size unknown: if '{adset}' targets a pool under {d['graduate_min_audience']:.0f}, iterate inside it "
                         f"and graduate the winner into a larger audience instead; if larger, a new ad set on the same audience is fine.")
            else:
                where = f"Audience is {size:.0f}: a new ad set on the same audience is fine."
            plans.append({
                "winner": gw["ad"], "creator": gw.get("creator"), "angle": gw.get("angle"),
                "evidence": f"{gw['results']:.0f} results, {gw['share_of_results']:.0%} of the ad set, cost {gw['cpa']:.0f} "
                            f"(worst case {gw['cpa_range'][1]}) vs break-even {be:.0f}",
                "steps": [
                    "Keep the winner running in the original ad set; do not pause it there",
                    "New ad set: the winner using its existing post ID (keeps likes and comments) plus 5 to 9 iterations",
                    where,
                    "Start the new ad set at a budget that keeps the account under the cap budget (run change_check first)",
                    "Judge iterations with the same rules after 7 days; graduate again from inside the new ad set",
                ],
                "iteration_brief": ITERATION_BRIEF,
                "naming": f"{adset}_GRAD-{gw['ad']}",
            })
        out.append({"adset": adset, "ads": len(items), "results": tot_res, "spend": round(tot_spend, 2),
                    "creatives": sorted(items, key=lambda x: -(x.get("results", 0) or 0)), "graduation_plans": plans})
    res = {"gates": base["gates"], "platform": base["platform"], "thresholds": base["thresholds"], "notes": base["notes"],
           "warnings": base["warnings"], "adsets": out}
    if base.get("store_check"):
        res["store_check"] = base["store_check"]
    return res


def md_ads(r):
    L = ["## Creatives inside ad sets", f"Gates: config {r['gates']['gate0_config']} · tracking **{r['gates']['gate2_tracking']}**"]
    L += [f"- {n}" for n in r["notes"]]
    L += _md_store(r)
    for g_ in r["adsets"]:
        L += ["", f"### {g_['adset']} · {g_['ads']} ads · {g_['results']:.0f} results · spend {g_['spend']:.0f}",
              "| Ad | Creator | Angle | Spend (share) | Results (share) | Cost | Action | Why |", "|---|---|---|---|---|---|---|---|"]
        for c in g_["creatives"]:
            why = c["why"] + ("; " + "; ".join(c["flags"]) if c.get("flags") else "")
            L.append(f"| {c['ad']} | {c.get('creator') or '-'} | {c.get('angle') or '-'} | {c.get('spend', 0):.0f} ({c['share_of_spend']:.0%}) | "
                     f"{c.get('results', 0):.0f} ({c['share_of_results']:.0%}) | {c.get('cpa') or '-'} | **{c['creative_action']}** | {why} |")
        for p in g_["graduation_plans"]:
            L += ["", f"**Graduate {p['winner']}** ({p['evidence']}) → `{p['naming']}`"]
            L += [f"{i + 1}. {s}" for i, s in enumerate(p["steps"])]
            L.append("Iteration brief: " + " · ".join(p["iteration_brief"]))
    return "\n".join(L)


def _md_store(r):
    s = r.get("store_check")
    if not s:
        return []
    line = (f"- Store check, {s['window']}: ad spend {s['ad_spend']:.0f}, store counted {s['store_results']}, platform "
            f"{s['platform_results']:.0f}. **{s['verdict']}**: {s['why']}")
    return [line] + ([f"- {s['warning']}"] if s.get("warning") else [])


def md_lights(r):
    L = ["## Decisions", f"Gates: config {r['gates']['gate0_config']} · tracking **{r['gates']['gate2_tracking']}**", ""]
    for n in r["notes"]:
        L.append(f"- {n}")
    L += _md_store(r)
    unit = PLATFORM_WORDS.get(r.get("platform"), PLATFORM_WORDS["meta"])["unit"].capitalize()
    L += ["", f"| {unit} | Spend | Results | Cost | Range (best–worst) | Action | Why |", "|---|---|---|---|---|---|---|"]
    for a in r["adsets"]:
        rng = a.get("cpa_range") or [None, None]
        why = a["why"] + ("; " + "; ".join(a["flags"]) if a.get("flags") else "")
        L.append(f"| {a['name']} | {a.get('spend', 0):.0f} | {a.get('results', 0):.0f} | {a.get('cpa') or '-'} | "
                 f"{rng[0] or '-'}–{rng[1] or '∞'} | **{a['action']}** | {why} |")
    ac = r["account"]
    L += ["", f"Account: spend {ac['spend']:.0f}, {ac['results']:.0f} results, cost {ac['cpa'] or '-'}, "
              f"platform ROAS {ac['platform_roas'] or '-'} vs break-even {ac['breakeven_roas'] or '-'}"]
    if ac.get("escalate"):
        L.append(f"**ESCALATE:** {ac['escalate']}")
    for w in r["warnings"] + [f"assumption: {x}" for x in r["assumptions"]]:
        L.append(f"- ⚠ {w}")
    return "\n".join(L)


def md_generic(title, obj):
    return f"## {title}\n```json\n{json.dumps(obj, indent=2, ensure_ascii=False)}\n```"


def md_audit(r):
    L = [f"## Hygiene score {r['score']}% · grade {r['grade']} · Gate 1 {r['gate1']}",
         f"{r['answered']} of {r['checked']} checks answered. Unanswered counts as fail for the score and the gate.",
         (f"Checked {r['coverage']}% of what applies. Of the checked part, {r['health']}% passed."
          if r.get("health") is not None else
          f"Checked only {r.get('coverage', 0)}% of what applies: too little to call the account healthy or not. "
          f"Answer the unknown checks first."),
         f"Site ready for conversion spend: **{'yes' if r['site_ready'] else 'no'}**", "",
         "| Area | Score | Open blockers |", "|---|---|---|"]
    L += [f"| {k} | {v['score']}% | {', '.join(v['open_blockers']) or '-'} |" for k, v in r["by_area"].items()]
    L.append("")
    for sev in ("blocker", "high", "medium", "low"):
        for f in r["fails"].get(sev, []):
            L.append(f"- **{sev.upper()}** {f['id']}: {f['check']} ({f['status']}). Fix: {f['fix']}")
    return "\n".join(L)


# ----------------------------------------------------------------------------- CLI
def _opt(name, cast=str):
    if name in sys.argv:
        i = sys.argv.index(name)
        return cast(sys.argv[i + 1])
    return None


def _csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(2)
    cmd = sys.argv[1]
    md = "--md" in sys.argv
    if cmd == "portfolio":
        res = portfolio([p for p in sys.argv[2:] if not p.startswith("--")])
        print(md_portfolio(res) if md else json.dumps(res, indent=2, ensure_ascii=False, default=str))
        return
    cfg = load(sys.argv[2])
    try:
        unit = _opt("--unit")
        if cmd == "units":
            res = {"run_as": shape(cfg), "units": [dict(u_id=u, **(resolve(cfg, u)["_unit"])) for u in unit_ids(cfg)]}
            print(json.dumps(res, indent=2, ensure_ascii=False, default=str)); return
        if cmd in ("lights", "ads", "change", "reconcile", "plan", "request") and units_of(cfg) and not unit:
            raise GateError(f"this brand has units: add --unit, one of {', '.join(unit_ids(cfg))}")
        brand_cfg, cfg = cfg, resolve(cfg, unit)
        if cmd in ("request", "decide", "requests"):
            store = sys.argv[3]
            reqs = requests_load(store)
            if cmd == "requests":
                res = [dict(r, status=request_status(r)) for r in reqs.values()]
            elif cmd == "request":
                res = request_new(cfg, reqs, _opt("--actor"), _opt("--kind"), _opt("--item"), _opt("--detail") or "",
                                  _opt("--amount", float), unit)
                requests_append(store, res)
            else:
                rec = reqs.get(_opt("--id"))
                if not rec:
                    raise GateError(f"no request {_opt('--id')}")
                res = request_decide(resolve(brand_cfg, rec.get("unit")), rec, _opt("--actor"), _opt("--decision"),
                                     _opt("--note") or "")
                requests_append(store, res)
            print(json.dumps(res, indent=2, ensure_ascii=False, default=str)); return
        if cmd == "stage":
            a = _opt("--audit"); cr = _opt("--creators")
            res = stage(cfg, audit(cfg, _csv(a)) if a else None, creators(cfg, _csv(cr)) if cr else None)
            if md:
                print(md_stage(res)); return
        elif cmd == "ads":
            sizes = {}
            if "--audience" in sys.argv:
                for tok in sys.argv[sys.argv.index("--audience") + 1:]:
                    if tok.startswith("--"):
                        break
                    k, _, v = tok.partition("=")
                    sizes[k] = v
            so = _opt("--store-orders")
            res = ads(cfg, _csv(sys.argv[3]), _opt("--tracking"), _opt("--as-of"), sizes, _opt("--platform"),
                      _csv(so) if so else None)
            if md:
                print(md_ads(res)); return
        elif cmd == "plan":
            res = plan(cfg, _opt("--stage"), _opt("--budget", float))
            if md:
                if not res.get("allocation"):
                    print(res.get("note")); return
                L = [f"## Budget plan · stage {res['stage']} · tier {res['tier']} · {res['monthly_budget']:.0f}/month",
                     "| Bucket | Amount | Share |", "|---|---|---|"]
                L += [f"| {k} | {v:.0f} | {v / res['monthly_budget']:.0%} |" for k, v in res["allocation"].items()]
                L.append(f"\nPaid ≈ {res['paid_per_day']:.0f}/day")
                L += [f"- note: {n}" for n in res["notes"]]
                print("\n".join(L)); return
        elif cmd == "creators":
            res = creators(cfg, _csv(sys.argv[3]), _opt("--as-of"))
            if md:
                print(md_generic("Creators and ad rights", res)); return
        elif cmd == "validate":
            errors, warnings = validate(cfg)
            print(json.dumps({"gate0": "FAIL" if errors else "PASS", "errors": errors, "warnings": warnings}, indent=2))
            sys.exit(1 if errors else 0)
        elif cmd == "setup":
            res = setup_view(cfg, _opt("--surface") or "other")
            if md:
                print(md_setup(res, g(cfg, "brand", "name"))); return
        elif cmd == "inputs":
            res = inputs(cfg, _opt("--surface") or "other")
            if md:
                print(md_inputs(res, g(cfg, "brand", "name"))); return
        elif cmd == "econ":
            res = econ(cfg)
        elif cmd == "cap":
            res = cap(cfg)
        elif cmd == "reconcile":
            res = reconcile(cfg, _csv(sys.argv[3]), _opt("--platform-purchases", float), _opt("--spend", float),
                            _opt("--channel") or "meta")
            if md:
                print(md_generic("Reconcile", res)); return
        elif cmd == "lights":
            so = _opt("--store-orders")
            res = lights(cfg, _csv(sys.argv[3]), _opt("--tracking"), _opt("--as-of"), _opt("--platform"),
                         _csv(so) if so else None)
            if md:
                print(md_lights(res)); return
        elif cmd == "due":
            # --last lights=2026-12-15,audit=2026-12-10 : the last run dates, read from the brand's memory
            last = dict(x.split("=", 1) for x in (_opt("--last") or "").split(",") if "=" in x)
            res = due(cfg, last, _opt("--as-of"), _opt("--pending", int) or 0)
            if md:
                print(md_due([(g(cfg, "brand", "name") or sys.argv[2], res)])); return
        elif cmd == "learn":
            dec = _opt("--decisions")
            if not dec:
                sys.exit("learn needs --decisions decisions.csv (date,item,action,check_on,outcome)")
            res = learn(cfg, _csv(dec), _csv(sys.argv[3]), _opt("--as-of"), _opt("--platform"))
            if md:
                print(md_learn(res)); return
        elif cmd == "testsize":
            res = test_size(cfg, float(_opt("--daily")), float(_opt("--days")), int(_opt("--arms") or 2),
                            _opt("--cost", float), _opt("--product"))
        elif cmd == "update":
            print(client_update(cfg, _csv(sys.argv[3]), _opt("--as-of"))); return
        elif cmd == "change":
            res = change(cfg, _csv(sys.argv[3]), _opt("--as-of"), requests_load(_opt("--approvals")))
            if md:
                print(md_generic("Change control", res)); return
        elif cmd == "pacing":
            res = pacing(cfg, _csv(sys.argv[3]))
            if md:
                print(md_generic("Pacing", res)); return
        elif cmd == "audit-template":
            checks = audit_template(cfg)
            out = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else None
            fh = open(out, "w", newline="") if out else sys.stdout
            w = csv.writer(fh)
            w.writerow(["id", "area", "severity", "frequency", "check", "how_to_verify", "status", "evidence"])
            for c in checks:
                w.writerow([c["id"], c["area"], c["severity"], c["frequency"], c["check"], c.get("how", ""), "", ""])
            if out:
                fh.close(); print(f"wrote {len(checks)} checks to {out}")
            return
        elif cmd == "audit":
            res = audit(cfg, _csv(sys.argv[3]))
            if md:
                print(md_audit(res)); return
        else:
            print(__doc__); sys.exit(2)
    except GateError as ge:
        print(str(ge), file=sys.stderr); sys.exit(1)
    print(json.dumps(res, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
