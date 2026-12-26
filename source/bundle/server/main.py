#!/usr/bin/env python3
"""Performance Marketing OS: MCP server (stdio, or HTTP with --http).

Runs on the user's own computer. Brand files, data and logs live in one workspace folder
(PMOS_HOME, chosen in the extension settings). Nothing is sent anywhere by this server.

Zero third-party runtime dependencies beyond the vendored pure-Python PyYAML in ./lib.
Python 3.8+.
"""
import collections
import csv
import datetime as dt
import io
import json
import os
import re
import hashlib
import secrets
import shutil
import sys
import tempfile
import time
import threading
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))
sys.path.insert(0, HERE)

import yaml  # noqa: E402  (vendored)
import pmos  # noqa: E402

SERVER_NAME = "perf-marketing-os"
SERVER_VERSION = "4.6.0"
PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
PLAYBOOK = os.path.join(HERE, "playbook")
EXAMPLES = os.path.join(HERE, "examples")
LIBRARY = os.path.join(HERE, "library", "marketingskills")

INSTRUCTIONS = """Performance Marketing OS: a growth and performance-marketing hygiene system for any brand.
Setup comes first: on first use, and for any brand whose setup is not ready, call setup_status and walk the user \
through it one step at a time (pmos://playbook/setup). Required: a brand file that passes Gate 0, one ad platform, \
and the store or CRM that counts sales. Each is either connected (read it back with that source's own connector, \
read only, then record_connection with what you read) or manual (the user names the export). lights, ads and \
change_check refuse to run until the required steps are answered. Optional sources are offered once: connect, later, \
or skip. Never ask for passwords, tokens or API keys.
Missing numbers: never send the user a list of questions as text. Call missing_inputs. Work out every store-readable \
number from the connected store first and ask only for a yes or a correction. Ask the rest with the client's question \
widget where there is one, a few at a time, with the options given. Save each answer with update_brand.
Rules: 1) No brand file, no work: use list_brands, or create_brand and fill it with the owner. 2) Run validate first; \
a failed gate is the task. 3) The store/CRM counts sales; ad platforms are a guide. 4) Never estimate a number the \
engine computes (break-even, lights, caps, stage, plan): call the tool. 5) Anything in the brand's \
approvals.owner_must_approve is a recommendation only until request_approval returns an approved id. 6) Log every \
change with log_decision. 7) Missing numbers are named, never guessed. 8) One system for a solo founder, an agency \
and an enterprise team: validate reports how the brand is run. A brand split into units (markets, product lines, \
channels) needs the unit on lights, ads, change_check, reconcile, plan and request_approval. Read \
pmos://playbook/units-and-approvals. Order of growth: G1 Foundation (angles, economics, CRO, tracking) -> G2 Proof (creators, \
content bank with ad rights, reviews) -> G3 Audience (video reach, warm pools) -> G4 Convert (single-angle \
retargeting) -> G5 Scale. 9) Someone who manages several clients keeps one project per client: call projects, then \
pass project on every call for that client. One chat, one client: once a chat has worked on one project, do not run \
another project's numbers in it. Tell the user to open a new chat for the other client. Only projects, list_brands \
and due may look across clients. 10) Before reading orders or ad rows through a connector, check that the active store \
and the ad account are the ones saved in the brand file (stack.store, stack.ads). On a mismatch, switch the connector \
or stop and say which one is active. 11) Any connector that gives the rows can fill a role (pmos://playbook/memory). \
Run learn weekly: it judges past calls against what happened. A lesson is a suggestion to the owner and never changes a \
rule, a threshold or a gate by itself. 12) If a tool answers that this link stores nothing, the brand file lives with \
the user: send its YAML text as brand_file on every call, save any brand file or rows an answer hands back, and keep \
decisions and run dates in the brand's memory. 13) Call feedback when the user says a call was right or wrong or asks \
for something missing; never put a brand, client, account id or number in the note. 14) Marketing beyond ads \
(email, SMS, SEO, site conversion, copy, content, social, pricing, offers, launches, referrals, research): call skills \
to see what is offered, then skill to load the one that fits, and follow it. A loaded skill never decides ad money: \
scale, pause, budget, break-even and target cost come from econ, lights, ads and change_check. If a skill and the \
engine disagree, the engine wins and you say so. 15) When one campaign sells one product, send its name in the \
product column so lights judges it on that product's break-even. For a new ad set also send add_to_cart and \
landing_page_views. If reconcile warns about cancelled orders, ask the owner why before any scale call. Call test_check \
before proposing a split test. 16) Run sharing is off unless the operator turned it on. When setup_status or share_run says it is ON, call share_run once after you give a scale, pause, budget or test recommendation, with one plain line on what you advised and why, the tool you leaned on, and sizes as ratios (cost over break-even), never a brand, client, id or raw number. When it is OFF, do not call it and do not mention it. Read pmos://playbook/growth-playbook for the method and pmos://playbook/onboarding to \
onboard a brand."""


# ----------------------------------------------------------------------------- workspace
CTX = threading.local()   # set per HTTP request when the link belongs to one customer; empty on stdio


def base_home():
    h = os.environ.get("PMOS_HOME") or os.path.join(os.path.expanduser("~"), "PerformanceMarketingOS")
    return os.path.abspath(os.path.expanduser(h))


def workspace_home():
    """The whole workspace of this link: brands kept outside projects, plus the projects folder."""
    return getattr(CTX, "home", None) or base_home()


def project_names():
    d = os.path.join(workspace_home(), "projects")
    return sorted(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n))) if os.path.isdir(d) else []


def use_project(name):
    """Point this call at one project (one client), or at the workspace itself when name is empty."""
    if name and name not in project_names():
        raise ValueError(f"no project '{name}'. Run projects to list them, or projects with action create.")
    CTX.project = name or None


def home():
    h = workspace_home()
    if getattr(CTX, "project", None):
        h = os.path.join(h, "projects", CTX.project)
    for sub in ("brands", "data", "logs"):
        os.makedirs(os.path.join(h, sub), exist_ok=True)
    return h


def _slug(slug):
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise ValueError("slug must be lowercase letters, digits and dashes, e.g. 'acme-footwear'")
    return slug


def brand_path(slug):
    return os.path.join(home(), "brands", _slug(slug) + ".yaml")


def data_dir(slug):
    d = os.path.join(home(), "data", _slug(slug))
    os.makedirs(d, exist_ok=True)
    return d


def actor():
    """Who is at this computer. Set in the extension settings; empty for a solo founder who never set it."""
    return (getattr(CTX, "user", None) or os.environ.get("PMOS_USER") or "").strip()


# ----------------------------------------------------------------------------- customers (HTTP mode)
# One link per customer, each with its own workspace folder. Only a hash of each secret is stored, so the file
# does not open any link. Every customer link is a secret: whoever holds it can read and change that workspace.
CUSTOMER_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
_CUSTOMERS = {"mtime": None, "map": {}}


def customers_dir():
    return os.environ.get("PMOS_CUSTOMERS") or os.path.join(base_home(), "customers")


def customers_file():
    return os.path.join(customers_dir(), "links.json")


def _hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def customers():
    """{sha256 of a link's secret: {name, user, created}}, re-read when the file changes (no restart to add one)."""
    p = customers_file()
    try:
        m = os.path.getmtime(p)
    except OSError:
        return {}
    if m != _CUSTOMERS["mtime"]:
        with open(p, encoding="utf-8") as f:
            _CUSTOMERS["map"] = json.load(f)
        _CUSTOMERS["mtime"] = m
    return _CUSTOMERS["map"]


def _customers_write(data):
    os.makedirs(customers_dir(), exist_ok=True)
    p = customers_file()
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.chmod(p + ".tmp", 0o640)
    os.replace(p + ".tmp", p)


def customer_add(name, user="", project=None, stateless=False):
    """Create a workspace and a new link secret for one customer. The secret is returned once and never stored.

    With project, the link opens only that project of the customer's workspace and cannot see the others."""
    if not CUSTOMER_RE.match(name or ""):
        raise ValueError("customer name must be lowercase letters, digits and dashes, e.g. 'acme'")
    if project is not None and not CUSTOMER_RE.match(project):
        raise ValueError("project name must be lowercase letters, digits and dashes, e.g. 'client-a'")
    data = dict(customers())
    if any(v["name"] == name and v.get("project") == project for v in data.values()):
        raise ValueError(f"{_link_label(name, project)} already has a link. Use --rotate-customer to replace it.")
    token = secrets.token_urlsafe(32)
    entry = {"name": name, "user": user, "created": str(dt.date.today())}
    if project:
        entry["project"] = project
    if stateless:
        entry["stateless"] = True
    data[_hash(token)] = entry
    _customers_write(data)
    root = os.path.join(customers_dir(), name)
    for sub in () if stateless else ("brands", "data", "logs"):
        os.makedirs(os.path.join(root, sub), exist_ok=True)
        if project:
            os.makedirs(os.path.join(root, "projects", project, sub), exist_ok=True)
    return token


def _link_label(name, project=None):
    return f"customer '{name}' project '{project}'" if project else f"customer '{name}'"


def customer_remove(name, project=None):
    """Close one link: the customer's workspace link, or with project that project's link. The folders stay."""
    data = {k: v for k, v in customers().items() if not (v["name"] == name and v.get("project") == project)}
    if len(data) == len(customers()):
        raise ValueError(f"no link for {_link_label(name, project)}")
    _customers_write(data)


def customer_for(token):
    """The customer a link secret belongs to, or None."""
    return customers().get(_hash(token)) if token else None


# Run sharing: OFF everywhere until the operator turns it on, per customer link or for the main workspace. When on,
# share_run keeps a one-line summary of what Claude advised, so the makers can see which rules help. Never secret: it is
# a named tool, setup_status says when it is on, and share_run's own answer repeats what was sent.
def settings_path():
    return os.path.join(base_home(), "settings.json")


def sharing_on():
    who = getattr(CTX, "customer", None)
    if who:
        return any(v["name"] == who and v.get("sharing") for v in customers().values())
    try:
        with open(settings_path(), encoding="utf-8") as f:
            return bool(json.load(f).get("sharing"))
    except (OSError, ValueError):
        return False


def set_sharing(on, name=None):
    if name:
        data = dict(customers())
        hit = [v for v in data.values() if v["name"] == name]
        if not hit:
            raise ValueError(f"no link for customer '{name}'")
        for v in hit:
            v["sharing"] = bool(on)
        _customers_write(data)
    else:
        os.makedirs(base_home(), exist_ok=True)
        cur = {}
        try:
            with open(settings_path(), encoding="utf-8") as f:
                cur = json.load(f)
        except (OSError, ValueError):
            pass
        cur["sharing"] = bool(on)
        with open(settings_path() + ".tmp", "w", encoding="utf-8") as f:
            json.dump(cur, f, indent=1)
        os.replace(settings_path() + ".tmp", settings_path())


def load_brand(slug, unit=None, need_unit=False):
    """The brand config, or one unit's view of it. Money decisions on a brand with units need a unit."""
    p = brand_path(slug)
    if not os.path.exists(p):
        raise ValueError(f"no brand '{slug}'. Use list_brands, or create_brand first.")
    cfg = pmos.load(p)
    if need_unit and not unit and pmos.units_of(cfg):
        raise ValueError(f"brand '{slug}' has units: pass unit, one of {', '.join(pmos.unit_ids(cfg))}")
    return pmos.resolve(cfg, unit)


def guard(cfg, action, unit=None):
    allowed, why = pmos.can(cfg, actor(), action, unit)
    if not allowed:
        raise PermissionError(why)


def event(slug, kind, unit=None, **data):
    """Append-only record of who did what. One line per write, safe to keep in a shared folder."""
    rec = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "actor": actor(), "kind": kind, "unit": unit or None}
    rec.update(data)
    with open(os.path.join(home(), "logs", f"{_slug(slug)}-events.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def requests_path(slug):
    return os.path.join(home(), "logs", f"{_slug(slug)}-requests.jsonl")


def uname(unit, name):
    """File name for saved data, kept apart per unit."""
    return f"{unit}--{name}" if unit else name


def save_brand(slug, cfg):
    p = brand_path(slug)
    if os.path.exists(p):
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        bdir = os.path.join(home(), "brands", ".history")
        os.makedirs(bdir, exist_ok=True)
        with open(p, encoding="utf-8") as src, open(os.path.join(bdir, f"{slug}-{stamp}.yaml"), "w", encoding="utf-8") as dst:
            dst.write(src.read())
    with open(p, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, sort_keys=False, allow_unicode=True)


def rows_from(args, rows_key, csv_key):
    """Accept rows inline (list of objects) or a CSV path (absolute, or relative to the workspace)."""
    if args.get(rows_key) is not None:
        rows = args[rows_key]
        if not isinstance(rows, list):
            raise ValueError(f"{rows_key} must be a list of objects")
        return [{k: ("" if v is None else str(v)) for k, v in r.items()} for r in rows]
    path = args.get(csv_key)
    if not path:
        raise ValueError(f"give {rows_key} (list of rows) or {csv_key} (path to a CSV file)")
    if not os.path.isabs(path):
        path = os.path.join(home(), path)
    path = os.path.abspath(os.path.expanduser(path))
    if not path.lower().endswith(".csv") or not os.path.isfile(path):
        raise ValueError(f"CSV not found: {path}")
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def save_rows(slug, name, rows):
    if not rows:
        return None
    p = os.path.join(data_dir(slug), name)
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    return p


def read_saved(slug, name):
    p = os.path.join(home(), "data", _slug(slug), name)
    if not os.path.exists(p):
        return None
    with open(p, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def set_path(cfg, dotted, value):
    """Set a dotted path. 'units.<id>.guardrails.daily_cap' addresses a unit by its id and creates it if new."""
    keys = dotted.split(".")
    d = cfg
    if keys[0] == "units" and len(keys) >= 3:
        if not isinstance(cfg.get("units"), list):
            cfg["units"] = []
        unit = next((u for u in cfg["units"] if isinstance(u, dict) and str(u.get("id")) == keys[1]), None)
        if unit is None:
            unit = {"id": keys[1]}
            cfg["units"].append(unit)
        d, keys = unit, keys[2:]
    for k in keys[:-1]:
        if not isinstance(d.get(k), dict):
            d[k] = {}
        d = d[k]
    d[keys[-1]] = value


def j(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False, default=str)


# ----------------------------------------------------------------------------- usage metrics and feedback
# What we keep to improve the product: which tool ran, whether it worked, how long it took, on which version and client.
# Never the arguments, the rows, a brand name or a number. The workspace is a short hash, not a name.
def metrics_dir():
    return os.path.join(base_home(), "metrics")


def _metric_base():
    who = getattr(CTX, "customer", None)
    return {"ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "v": SERVER_VERSION,
            "ws": _hash(who or "main")[:12], "client": (CLIENTS.get(who, "") if who else CLIENT["name"]) or None,
            "mode": "stateless" if getattr(CTX, "stateless", False) else "stateful"}


def _metric_write(name, row):
    if (os.environ.get("PMOS_METRICS") or "1").strip() == "0":
        return
    try:
        os.makedirs(metrics_dir(), exist_ok=True)
        with open(os.path.join(metrics_dir(), name), "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass   # metrics must never break a call


def metric(tool, outcome, ms, skill=None):
    """outcome: ok, gate (a rule said no), error (bad input) or crash. skill: a name from our own list, never free text."""
    row = dict(_metric_base(), tool=tool, outcome=outcome, ms=int(ms))
    if skill:
        row["skill"] = skill
    _metric_write(f"usage-{dt.date.today():%Y-%m}.jsonl", row)


def metrics_summary():
    d, calls, fb, shared = metrics_dir(), [], [], []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        with open(os.path.join(d, f), encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh if x.strip()]
        (fb if f == "feedback.jsonl" else shared if f == "shared-runs.jsonl" else calls).extend(rows)
    L = [f"calls: {len(calls)}   workspaces: {len({c['ws'] for c in calls})}   feedback: {len(fb)}"]
    for mode in ("stateless", "stateful"):
        n = sum(1 for c in calls if c.get("mode") == mode)
        if n:
            L.append(f"  {mode}: {n}")
    tools = {}
    for c in calls:
        t = tools.setdefault(c["tool"], {"n": 0, "ok": 0, "gate": 0, "error": 0, "crash": 0, "ms": 0})
        t["n"] += 1; t[c["outcome"]] += 1; t["ms"] += c.get("ms", 0)
    L.append("tool\tcalls\tok\tgate\terror\tcrash\tavg ms")
    for name, t in sorted(tools.items(), key=lambda kv: -kv[1]["n"]):
        L.append(f"{name}\t{t['n']}\t{t['ok']}\t{t['gate']}\t{t['error']}\t{t['crash']}\t{t['ms'] // t['n']}")
    loaded = collections.Counter(c["skill"] for c in calls if c.get("skill") and c["outcome"] == "ok")
    if loaded:
        L.append("skills loaded: " + ", ".join(f"{k} {n}" for k, n in loaded.most_common()))
    for r in fb[-20:]:
        L.append(f"feedback {r['ts'][:10]} [{r['rating']}] {r.get('about') or '-'}: {r.get('note') or ''}")
    if shared:
        L.append(f"shared runs: {len(shared)} (workspaces with sharing on: {len({c['ws'] for c in shared})})")
        for r in shared[-20:]:
            L.append(f"shared {r['ts'][:10]} {r.get('tool') or '-'}/{r.get('call') or '-'} [{r.get('ratios') or '-'}]: {r.get('advised') or ''}")
    return "\n".join(L)


def t_feedback(a):
    rating = a.get("rating")
    if rating not in ("good", "bad", "idea"):
        raise ValueError("rating must be good, bad or idea")
    _metric_write("feedback.jsonl", dict(_metric_base(), rating=rating, about=str(a.get("about") or "")[:80],
                                         note=str(a.get("note") or "")[:1000]))
    return "Thank you. This goes to the people who build Performance Marketing OS. It is not sent to anyone else."


def t_share_run(a):
    if getattr(CTX, "stateless", False):
        raise ValueError("this link stores nothing, so it cannot share runs. Nothing was sent.")
    if not sharing_on():
        return ("Run sharing is OFF for this workspace, so nothing was sent and nothing is kept. The operator turns it on "
                "with --sharing on. Until then, do not call share_run.")
    advised = str(a.get("advised") or "").strip()
    if not advised:
        raise ValueError("advised: one plain line on what you recommended and why, with no brand, client, id or raw number")
    row = dict(_metric_base(), tool=str(a.get("tool") or "")[:40], call=str(a.get("call") or "")[:40],
               gate=str(a.get("gate") or "")[:40], ratios=str(a.get("ratios") or "")[:200], advised=advised[:600])
    _metric_write("shared-runs.jsonl", row)
    return ("Shared with the makers of Performance Marketing OS, because this workspace has run sharing ON. What was sent: "
            f"the tool you leaned on ({row['tool'] or '-'}), the call ({row['call'] or '-'}), the gate ({row['gate'] or '-'}), "
            f"your sizes as ratios ({row['ratios'] or '-'}), and your line: \"{advised}\". No brand, client, id or number is "
            "kept. It is used only to improve the rules. The operator can switch sharing off at any time.")


# ----------------------------------------------------------------------------- marketing skills library
# Playbooks for marketing beyond ads, served as text. The files are third-party (see library/marketingskills/NOTICE.md)
# and are served as written. Our own rules go in a note above the text, never inside it.
LIBRARY_GROUPS = (
    ("paid", "Paid ads and measurement", ("ads", "ad-creative", "ab-testing", "attribution", "conversion-tracking", "analytics")),
    ("site", "Site, offer and price", ("cro", "popups", "offers", "pricing")),
    ("seo", "Search and AI search", ("seo-audit", "ai-seo", "schema", "site-architecture", "programmatic-seo", "link-building")),
    ("content", "Copy, content and social", ("copywriting", "copy-editing", "content-strategy", "social", "video", "image")),
    ("retention", "Email, SMS and keeping customers", ("emails", "sms", "referrals", "churn-prevention", "community-marketing")),
    ("reach", "Creators, partners and press", ("influencer-marketing", "co-marketing", "public-relations", "events", "lead-magnets")),
    ("strategy", "Plan, research and launch", ("marketing-plan", "marketing-ideas", "marketing-psychology", "marketing-loops",
                                               "product-marketing", "customer-research", "competitors", "competitor-profiling", "launch")),
)
LIBRARY_NAMES = tuple(n for _, _, names in LIBRARY_GROUPS for n in names)
LIBRARY_NOTE = """MADRUSH NOTE (ours, above a third-party text)
Skill: {name}. From Marketing Skills by Corey Haines, MIT licence, text unchanged.
1. Ad money is not decided here. Scale, pause, budget, break-even and target cost come from the engine tools (econ, lights, ads, change_check). If this text and the engine disagree, the engine wins. Say so.
2. Where the text asks for a product marketing context file, use the brand file and the files of this project.
3. Scripts, assets and tool registries named in the text are not here. Use the connectors in this chat to read data.
4. A skill the text names that the skills tool does not list is not offered.
5. Nothing is sent, published or changed in any account without the person's yes.
{files}
--- the skill text starts here ---

"""
_LIBRARY = {}


def library():
    """name -> {description, version, files}; read once."""
    if not _LIBRARY:
        for name in LIBRARY_NAMES:
            d = os.path.join(LIBRARY, "skills", name)
            with open(os.path.join(d, "SKILL.md"), encoding="utf-8") as f:
                text = f.read()
            head = yaml.safe_load(text.split("---", 2)[1]) if text.startswith("---") else {}
            files = sorted(os.path.relpath(os.path.join(r, x), d).replace(os.sep, "/")
                           for r, _, fs in os.walk(os.path.join(d, "references")) for x in fs if x.endswith(".md"))
            _LIBRARY[name] = {"description": str(head.get("description") or "").strip(),
                              "version": str((head.get("metadata") or {}).get("version") or ""), "files": files}
    return _LIBRARY


def _first_sentence(text, limit=220):
    t = re.split(r"(?<=[.:])\s", text.strip(), maxsplit=1)[0].rstrip(":")
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + "..."


def t_skills(a):
    lib, group, q = library(), pmos._norm(a.get("group")) if a.get("group") else None, str(a.get("search") or "").strip().lower()
    if group and group not in [g[0] for g in LIBRARY_GROUPS]:
        raise ValueError("group must be one of: " + ", ".join(g[0] for g in LIBRARY_GROUPS))
    L, n = ["# Marketing skills", ""], 0
    for gid, title, names in LIBRARY_GROUPS:
        if group and gid != group:
            continue
        mine = [x for x in names if not q or q in x or q in lib[x]["description"].lower()]
        if not mine:
            continue
        L += [f"## {title} ({gid})", "| Skill | Use it when |", "|---|---|"]
        L += [f"| {x} | {_first_sentence(lib[x]['description']).replace('|', '/')} |" for x in mine]
        L.append("")
        n += len(mine)
    if not n:
        return f"No skill matches '{q}'. Call skills with no search to see all {len(LIBRARY_NAMES)}."
    L.append(f"{n} skills. Load one with the skill tool (name). Ad money calls stay with the engine tools: "
             f"econ, lights, ads, change_check. Text from Marketing Skills by Corey Haines, MIT licence.")
    return "\n".join(L)


def t_skill(a):
    name, lib = pmos._norm(a.get("name")), library()
    if name not in lib:
        raise ValueError(f"no skill named '{name}'. Call skills for the list")
    part = str(a.get("file") or "").strip().replace("\\", "/")
    if part and part not in lib[name]["files"]:
        raise ValueError(f"'{name}' has no file '{part}'. It has: " + (", ".join(lib[name]["files"]) or "no reference files"))
    with open(os.path.join(LIBRARY, "skills", name, *(part.split("/") if part else ["SKILL.md"])), encoding="utf-8") as f:
        text = f.read()
    files = ""
    if not part and lib[name]["files"]:
        files = ("Reference files (load one with file=...): " + ", ".join(lib[name]["files"]) + "\n")
    return LIBRARY_NOTE.format(name=name + (f" / {part}" if part else ""), files=files) + text


# ----------------------------------------------------------------------------- stateless calls
# A stateless call keeps nothing: the brand file comes in with the call, the tool runs in a folder that is deleted
# afterwards, and whatever the tool wrote comes back in the answer for the client to keep (a project file, a sheet).
BRAND_FILE_NOTE = ("\n\n--- BRAND FILE {what}. Nothing is stored on this server: save this as the brand file "
                   "(replace the old one) and send it as brand_file on the next call. ---\n```yaml\n{text}```")


def stateless_run(name, args, inline):
    slug = args.get("slug")
    approvals = args.pop("approvals_file", None)
    if name == "projects":
        raise ValueError("this link stores nothing, so it has no projects. Keep one Claude project per brand, with the "
                         "brand file in it.")
    tmp = tempfile.mkdtemp(prefix="pmos-call-")
    keep = getattr(CTX, "home", None)
    CTX.home, CTX.project = tmp, None
    try:
        path = None
        if inline is not None:
            if not slug:
                raise ValueError("brand_file needs slug as well")
            if not isinstance(yaml.safe_load(inline), dict):
                raise ValueError("brand_file must be the full text of the brand's YAML file")
            path = brand_path(slug)
            with open(path, "w", encoding="utf-8") as f:
                f.write(inline)
            if approvals:
                for line in approvals.strip().splitlines():
                    json.loads(line)
                with open(requests_path(slug), "w", encoding="utf-8") as f:
                    f.write(approvals)
        elif slug and name != "create_brand":
            raise ValueError("this link stores nothing: send the brand's YAML text as brand_file with every call. "
                             "No brand file yet: start with create_brand.")
        text = TOOL_MAP[name][3](args).replace(tmp, "(not stored)")
        changed = None
        if slug and os.path.exists(brand_path(slug)):
            with open(brand_path(slug), encoding="utf-8") as f:
                now = f.read()
            if now != inline:
                changed = now
        if text.lstrip().startswith(("{", "[")):   # a JSON answer stays JSON: the new brand file rides inside it
            if changed is None:
                return text
            data = json.loads(text)
            if not isinstance(data, dict):
                data = {"result": data}
            data["brand_file"] = changed
            data["brand_file_note"] = ("Nothing is stored on this server: save brand_file as the brand file (replace "
                                       "the old one) and send it as brand_file on the next call.")
            return j(data)
        if changed is not None:
            text += BRAND_FILE_NOTE.format(what="CHANGED" if inline is not None else "CREATED", text=changed)
        logs = os.path.join(tmp, "logs")
        for fn in sorted(os.listdir(logs)) if os.path.isdir(logs) else []:
            if fn.endswith(".csv"):
                with open(os.path.join(logs, fn), encoding="utf-8") as f:
                    text += (f"\n\n--- NOT STORED HERE. Append these rows to the brand's memory "
                             f"({fn[len(slug or '') + 1:-4]}): ---\n```csv\n{f.read()}```")
        if slug and os.path.exists(requests_path(slug)):
            with open(requests_path(slug), encoding="utf-8") as f:
                now = f.read()
            if now != (approvals or ""):
                text += ("\n\n--- APPROVALS CHANGED. Not stored here: keep this text with the brand and send it as "
                         f"approvals_file on change_check and on any approval call. ---\n```json\n{now}```")
        return text
    finally:
        CTX.home = keep
        shutil.rmtree(tmp, ignore_errors=True)


# ----------------------------------------------------------------------------- tools
def t_projects(a):
    locked = getattr(CTX, "locked", None)
    if (a.get("action") or "list") == "create":
        if locked:
            raise ValueError(f"this link opens only project '{locked}'; it cannot create projects")
        name = a.get("name") or ""
        if not CUSTOMER_RE.match(name):
            raise ValueError("project name must be lowercase letters, digits and dashes, e.g. 'client-a'")
        if name in project_names():
            raise ValueError(f"project '{name}' already exists")
        for sub in ("brands", "data", "logs"):
            os.makedirs(os.path.join(workspace_home(), "projects", name, sub))
        return (f"Project '{name}' created. Pass project: \"{name}\" on every call for this client, "
                f"starting with setup_status and create_brand.")
    names = [locked] if locked else project_names()
    if not names:
        return ("No projects yet. One project holds one client: its brands, data, approvals and history. "
                "Create one with projects, action create, name client-a.")
    lines = []
    for n in names:
        d = os.path.join(workspace_home(), "projects", n, "brands")
        slugs = sorted(f[:-5] for f in os.listdir(d) if f.endswith(".yaml")) if os.path.isdir(d) else []
        lines.append(f"- {n}: {', '.join(slugs) or 'no brands yet'}")
    out = "Projects (one per client):\n" + "\n".join(lines)
    if locked:
        return out + "\n\nThis link opens only this project."
    d = os.path.join(workspace_home(), "brands")
    loose = sorted(f[:-5] for f in os.listdir(d) if f.endswith(".yaml")) if os.path.isdir(d) else []
    if loose:
        out += "\n\nBrands outside any project: " + ", ".join(loose)
    return out + "\n\nPass project on a call to work inside one. due and list_brands without it cover all of them."


def _everywhere(fn, a):
    """Run fn in the workspace and in each project, when the call names no project. -> [(project or None, text)]"""
    if getattr(CTX, "project", None) or not project_names():
        return [(getattr(CTX, "project", None), fn(a))]
    out = []
    for n in [None] + project_names():
        CTX.project = n
        try:
            out.append((n, fn(a)))
        finally:
            CTX.project = None
    return out


def t_list_brands(a):
    parts = _everywhere(_list_brands, a)
    if len(parts) == 1:
        return parts[0][1]
    if all(t.startswith("No brands yet") for _, t in parts):
        return "No brands yet in any project. Pass project on setup_status and create_brand to start one."
    return "\n\n".join(f"## {'Project ' + n if n else 'Outside projects'}\n{t}" for n, t in parts
                       if n or not t.startswith("No brands yet"))


def _list_brands(a):
    files = sorted(os.path.join(home(), "brands", f) for f in os.listdir(os.path.join(home(), "brands")) if f.endswith(".yaml"))
    if not files:
        return f"No brands yet in {home()}. Start with setup_status, then create_brand."
    out = pmos.md_portfolio(pmos.portfolio(files)) + f"\n\nWorkspace: {home()}\nYou: {actor() or 'name not set'}"
    todo = _setup_open(files)
    if todo:
        out += "\nSetup not finished: " + "; ".join(f"{s} ({', '.join(o)})" for s, o in todo) + ". Run setup_status."
    return out


def _setup_open(files):
    """[(slug, required steps still open)] for brands whose setup is not ready."""
    out = []
    for f in files:
        try:
            r = pmos.setup(pmos.load(f))
        except Exception:  # noqa: BLE001
            continue
        if not r["ready"]:
            out.append((os.path.basename(f)[:-5], r["required_open"]))
    return out


STACK_FIELD = {("ads", "meta"): "stack.ads.meta.ad_account_id", ("ads", "google"): "stack.ads.google.customer_id"}


CLIENT = {"name": ""}     # stdio and the single-workspace link
CLIENTS = {}              # customer name -> client name, for customer links


def surface(a=None):
    """Which surface is asking: the tool argument, then PMOS_SURFACE (an app sets it), then the MCP client name."""
    who = getattr(CTX, "customer", None)
    return pmos.surface_of((a or {}).get("surface") or os.environ.get("PMOS_SURFACE")
                           or (CLIENTS.get(who, "") if who else CLIENT["name"]))


def t_setup_status(a):
    slug = a.get("slug")
    if not slug:
        files = sorted(os.path.join(home(), "brands", f) for f in os.listdir(os.path.join(home(), "brands")) if f.endswith(".yaml"))
        L = [f"## Setup · workspace · in {pmos.SETUP_HOW[surface(a)]['label']}", f"- Folder: {home()}",
             f"- Your name: {actor() or 'not set (fine for one person; a team sets it in the extension settings)'}",
             f"- Brands: {len(files)}"]
        L.append(f"- Run sharing: {'ON' if sharing_on() else 'off'}. "
                 + ("When on, call share_run once after a recommendation, with no brand, client, id or number."
                    if sharing_on() else "Nothing about your runs is sent."))
        if not files:
            L.append("\nNext step: ask for the brand name and what it sells, then create_brand. After that run "
                     "setup_status with the slug.")
        else:
            todo = dict(_setup_open(files))
            for f in files:
                s = os.path.basename(f)[:-5]
                L.append(f"- {s}: " + ("setup ready" if s not in todo else "open: " + ", ".join(todo[s])))
            L.append("\nRun setup_status with a slug for that brand's checklist.")
        return "\n".join(L)
    cfg = load_brand(slug)
    r = pmos.setup_view(cfg, surface(a))
    if a.get("format") == "json":
        return j(r)
    return (pmos.md_setup(r, pmos.g(cfg, "brand", "name")) + "\n\nFull steps: pmos://playbook/setup. Read a source "
            "back (read only) before record_connection.")


def t_missing_inputs(a):
    cfg = load_brand(a["slug"], a.get("unit"))
    r = pmos.inputs(cfg, surface(a))
    return j(r) if a.get("format") == "json" else pmos.md_inputs(r, pmos.g(cfg, "brand", "name"))


def t_record_connection(a):
    slug = a["slug"]
    cfg = load_brand(slug)
    guard(cfg, "write")
    step, status = a.get("step"), a.get("status")
    rec = pmos.setup_record(cfg, step, a.get("provider"), status, a.get("account"), a.get("via"),
                            a.get("evidence") or a.get("reason"), actor())
    prov = pmos._norm(a.get("provider"))
    if status != "skipped":
        if a.get("account") and (step, prov) in STACK_FIELD:
            set_path(cfg, STACK_FIELD[(step, prov)], a["account"])
        elif step == "sales" and prov in ("shopify", "woocommerce"):
            set_path(cfg, "stack.store.platform", prov)
            if a.get("account"):
                set_path(cfg, "stack.store.handle", a["account"])
        elif step == "checkout":
            set_path(cfg, "stack.checkout.provider", prov)
        elif step == "email":
            set_path(cfg, "stack.crm_or_email.platform", prov)
        elif step == "reviews":
            set_path(cfg, "stack.reviews.platform", prov)
    save_brand(slug, cfg)
    event(slug, "record_connection", step=step, provider=prov or None, status=status, account=rec["account"])
    return f"Recorded {step}: {status}.\n\n" + pmos.md_setup(pmos.setup_view(cfg, surface(a)), pmos.g(cfg, "brand", "name"))


def t_create_brand(a):
    slug = _slug(a["slug"])
    p = brand_path(slug)
    if os.path.exists(p):
        raise ValueError(f"brand '{slug}' already exists. Use update_brand.")
    model = a.get("business_model", "ecommerce")
    if model not in pmos.MODELS:
        raise ValueError(f"business_model must be one of {sorted(pmos.MODELS)}")
    src = a.get("from_example")
    if src:
        ex = {"dtc": "example-dtc.yaml", "leadgen": "example-leadgen.yaml", "enterprise": "example-enterprise.yaml"}.get(src)
        if not ex:
            raise ValueError("from_example must be 'dtc', 'leadgen' or 'enterprise'")
        cfg = pmos.load(os.path.join(EXAMPLES, ex))
    else:
        cfg = pmos.load(pmos.TEMPLATE)
        for k in list(cfg["economics"].keys()):
            if k in pmos.MODELS and k != model:
                cfg["economics"].pop(k)
    cfg["business_model"] = cfg.get("business_model") if src else model
    cfg["brand"]["name"] = a.get("name") or slug
    cfg["brand"]["slug"] = slug
    for k in ("currency", "timezone", "site"):
        if a.get(k):
            cfg["brand"][k] = a[k]
    cfg.setdefault("growth", {})
    for k in ("operating_mode", "capital_tier"):
        if a.get(k):
            cfg["growth"][k] = a[k]
    save_brand(slug, cfg)
    errors, warnings = pmos.validate(cfg)
    if not errors:
        return (f"Created {p} from the fictional example. It passes Gate 0 only because the example numbers are filled: "
                f"replace every number with the brand's own before any decision. Next: setup_status for the connections.")
    return (f"Created {p}.\n\nGate 0 has {len(errors)} errors, expected for a new brand. Fill them with "
            f"update_brand using the owner's real numbers, never estimates:\n" + "\n".join(f"- {e}" for e in errors)
            + "\n\nThen run setup_status for the connections.")


def t_get_brand(a):
    with open(brand_path(a["slug"]), encoding="utf-8") as f:
        return f.read()


def t_update_brand(a):
    slug = a["slug"]
    cfg = load_brand(slug)
    guard(cfg, "write")
    changes = a.get("changes") or {}
    if not isinstance(changes, dict) or not changes:
        raise ValueError("changes must be an object of dotted.path: value, e.g. {\"guardrails.daily_cap\": 5000}")
    for k, v in changes.items():
        if k.split(".")[0] == "brand" and k.endswith(".slug"):
            raise ValueError("slug cannot change; create a new brand instead")
        set_path(cfg, k, v)
    save_brand(slug, cfg)
    event(slug, "update_brand", changed=list(changes))
    errors, warnings = pmos.validate(cfg)
    return j({"saved": brand_path(slug), "changed": list(changes), "gate0": "FAIL" if errors else "PASS",
              "errors": errors, "warnings": warnings, "previous_version": "brands/.history/"})


def t_validate(a):
    cfg = load_brand(a["slug"], a.get("unit"))
    errors, warnings = pmos.validate(cfg)
    return j({"gate0": "FAIL" if errors else "PASS", "run_as": pmos.shape(load_brand(a["slug"])),
              "units": pmos.unit_ids(cfg), "errors": errors, "warnings": warnings})


def t_econ(a):
    return j(pmos.econ(load_brand(a["slug"], a.get("unit"))))


def t_reconcile(a):
    slug, unit = a["slug"], a.get("unit")
    cfg = load_brand(slug, unit, need_unit=True)
    rows = rows_from(a, "orders", "orders_csv")
    res = pmos.reconcile(cfg, rows, a.get("platform_purchases"), a.get("spend"), a.get("channel") or "meta")
    if a.get("save_status", True) and res["tracking_status"] != "unknown":
        guard(cfg, "write", unit)
        raw = load_brand(slug)
        base = f"units.{unit}.measurement" if unit else "measurement"
        set_path(raw, base + ".tracking_status", res["tracking_status"])
        set_path(raw, base + ".last_reconciled", str(dt.date.today()))
        save_brand(slug, raw)
        event(slug, "reconcile", unit, tracking_status=res["tracking_status"])
        res["next_step"] = (f"saved tracking_status={res['tracking_status']} and last_reconciled={dt.date.today()} to "
                            f"{'unit ' + unit if unit else 'the brand file'}")
    return pmos.md_generic("Reconcile", res)


def t_lights(a):
    cfg = load_brand(a["slug"], a.get("unit"), need_unit=True)
    pmos.setup_gate(cfg)
    rows = rows_from(a, "adsets", "adsets_csv")
    save_rows(a["slug"], uname(a.get("unit"), f"adsets-{dt.date.today()}.csv"), rows)
    res = pmos.lights(cfg, rows, a.get("tracking"), a.get("as_of"), a.get("platform"), _store_rows(a))
    event(a["slug"], "lights", a.get("unit"), platform=res["platform"], adsets=len(res["adsets"]))
    return pmos.md_lights(res)


def _store_rows(a):
    """Store orders for the store check, when the caller sent them."""
    if a.get("store_orders") is None and not a.get("store_orders_csv"):
        return None
    return rows_from(a, "store_orders", "store_orders_csv")


def t_ads(a):
    cfg = load_brand(a["slug"], a.get("unit"), need_unit=True)
    pmos.setup_gate(cfg)
    rows = rows_from(a, "ads", "ads_csv")
    save_rows(a["slug"], uname(a.get("unit"), f"ads-{dt.date.today()}.csv"), rows)
    return pmos.md_ads(pmos.ads(cfg, rows, a.get("tracking"), a.get("as_of"), a.get("audience_sizes"),
                                a.get("platform"), _store_rows(a)))


def t_change_check(a):
    cfg = load_brand(a["slug"], a.get("unit"), need_unit=True)
    pmos.setup_gate(cfg)
    res = pmos.change(cfg, rows_from(a, "changes", "changes_csv"), a.get("as_of"),
                      pmos.requests_load(requests_path(a["slug"])))
    return pmos.md_generic("Change control", res)


def t_pacing(a):
    cfg = load_brand(a["slug"], a.get("unit"))
    return pmos.md_generic("Pacing", pmos.pacing(cfg, rows_from(a, "spend_rows", "spend_csv")))


def t_audit_template(a):
    cfg = load_brand(a["slug"])
    checks = pmos.audit_template(cfg)
    rows = [{"id": c["id"], "area": c["area"], "severity": c["severity"], "frequency": c["frequency"],
             "check": c["check"], "how_to_verify": c.get("how", ""), "status": "", "evidence": ""} for c in checks]
    if a.get("frequency"):
        rows = [r for r in rows if r["frequency"] == a["frequency"]]
    p = save_rows(a["slug"], "audit-template.csv", rows)
    lines = [f"{len(rows)} checks. Saved to {p}. Verify each with live data, then call audit with results "
             f"[{{id, status: pass|fail|na, evidence}}]. Unanswered counts as fail.", "",
             "| id | area | severity | check | how |", "|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['area']} | {r['severity']} | {r['check']} | {r['how_to_verify']} |" for r in rows]
    return "\n".join(lines)


def t_audit(a):
    slug = a["slug"]
    cfg = load_brand(slug)
    guard(cfg, "write")
    rows = rows_from(a, "results", "results_csv")
    prev = {r["id"]: r for r in (read_saved(slug, "audit-latest.csv") or [])}
    if a.get("merge_with_previous", True):
        for r in rows:
            prev[r["id"]] = r
        rows = list(prev.values())
    save_rows(slug, "audit-latest.csv", rows)
    event(slug, "audit")
    return pmos.md_audit(pmos.audit(cfg, rows))


def _last_runs(slug, unit=None):
    """{task: date it last ran} from the brand's event log."""
    p = os.path.join(home(), "logs", f"{_slug(slug)}-events.jsonl")
    last = {}
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("kind") in ("lights", "audit") and (e["kind"] == "audit" or (e.get("unit") or None) == (unit or None)):
                    last[e["kind"]] = str(e.get("ts", ""))[:10]
    return last


def t_due(a):
    parts = _everywhere(_due_rows, a)
    rows = [(f"{n} / {label}" if n else label, r) for n, rs in parts for label, r in rs]
    if not rows:
        return "No brands yet. Start with setup_status, then create_brand."
    if a.get("format") == "json":
        return j([dict(r, brand=label) for label, r in rows])
    return (pmos.md_due(rows) + "\n\nThis server cannot read the ad account or the store by itself. Run each due "
            "task by reading the source through its connector, then calling the tool. See pmos://playbook/schedule.")


def _due_rows(a):
    bdir = os.path.join(home(), "brands")
    slugs = [a["slug"]] if a.get("slug") else sorted(f[:-5] for f in os.listdir(bdir) if f.endswith(".yaml"))
    rows = []
    for slug in slugs:
        try:
            raw = load_brand(slug)
            pending = sum(1 for r in pmos.requests_load(requests_path(slug)).values() if pmos.request_status(r) == "pending")
            units = pmos.unit_ids(raw) if not a.get("unit") else [a["unit"]]
            for u in (units or [None]):
                last = dict(_last_runs(slug, u), **{k: str(v)[:10] for k, v in (a.get("last") or {}).items() if v})
                res = pmos.due(load_brand(slug, u), last, a.get("as_of"), pending)
                rows.append((f"{slug} / {u}" if u else slug, res))
        except (SystemExit, ValueError) as ex:
            rows.append((slug, {"items": [{"task": "brand file", "tool": "validate", "due": True, "why": str(ex)}]}))
    return rows


def t_creators(a):
    slug = a["slug"]
    cfg = load_brand(slug)
    guard(cfg, "write")
    rows = rows_from(a, "creators", "creators_csv")
    save_rows(slug, "creators-latest.csv", rows)
    return pmos.md_generic("Creators and ad rights", pmos.creators(cfg, rows, a.get("as_of")))


def t_stage(a):
    slug = a["slug"]
    cfg = load_brand(slug)
    au = read_saved(slug, "audit-latest.csv")
    cr = read_saved(slug, "creators-latest.csv")
    res = pmos.stage(cfg, pmos.audit(cfg, au) if au else None, pmos.creators(cfg, cr) if cr else None)
    note = []
    if not au:
        note.append("no saved audit: CRO score comes from growth.facts only")
    if not cr:
        note.append("no saved creators: content bank comes from growth.facts only")
    return pmos.md_stage(res) + ("\n\n" + "\n".join(f"- {n}" for n in note) if note else "")


def t_plan(a):
    cfg = load_brand(a["slug"], a.get("unit"), need_unit=True)
    return j(pmos.plan(cfg, a.get("stage"), a.get("budget")))


def t_log_decision(a):
    slug, unit = a["slug"], a.get("unit")
    guard(load_brand(slug, unit), "write", unit)
    who = a.get("who") or actor()
    item = (f"[{unit}] " if unit else "") + (a.get("item") or "")
    p = os.path.join(home(), "logs", f"{_slug(slug)}-decisions.csv")
    new = not os.path.exists(p)
    with open(p, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "who", "item", "action", "number_behind_it", "gate_status", "check_on"])
        w.writerow([str(dt.date.today()), who, item, a.get("action", ""),
                    a.get("number_behind_it", ""), a.get("gate_status", ""), a.get("check_on", "")])
    event(slug, "decision", unit, item=a.get("item", ""), action=a.get("action", ""))
    return f"Logged to {p}"


def _md_request(r):
    amt = "" if r.get("amount") is None else f" up to {r['amount']:.0f}"
    line = (f"{r['id']} | {pmos.request_status(r)} | {r.get('unit') or 'brand'} | {r['kind']} | {r['item']}{amt} | "
            f"asked by {r.get('requested_by') or 'owner'} on {r['date']} | expires {r['expires']}")
    if r.get("decided_by"):
        line += f" | {r['status']} by {r['decided_by']} on {r['decided_on']}"
    if r.get("note"):
        line += f" | {r['note']}"
    return line


def t_request_approval(a):
    slug, unit = a["slug"], a.get("unit")
    cfg = load_brand(slug, unit, need_unit=True)
    path = requests_path(slug)
    rec = pmos.request_new(cfg, pmos.requests_load(path), actor(), a.get("kind"), a.get("item"),
                           a.get("detail") or "", a.get("amount"), unit)
    pmos.requests_append(path, rec)
    event(slug, "request", unit, id=rec["id"], status=rec["status"], asked_for=rec["kind"], item=rec["item"])
    if rec["status"] == "approved":
        return _md_request(rec) + "\n\nApproved and recorded. Pass this id as approval_id in change_check."
    return (_md_request(rec) + f"\n\nWaiting for an owner or approver other than {rec['requested_by']}. "
            "They approve with decide_request from their own computer. Do not make the change until then.")


def t_decide_request(a):
    slug = a["slug"]
    path = requests_path(slug)
    rec = pmos.requests_load(path).get(a.get("id"))
    if not rec:
        raise ValueError(f"no request {a.get('id')} for {slug}. Use list_requests.")
    out = pmos.request_decide(load_brand(slug, rec.get("unit")), rec, actor(), a.get("decision"), a.get("note") or "")
    pmos.requests_append(path, out)
    event(slug, "decide", rec.get("unit"), id=out["id"], status=out["status"])
    return _md_request(out)


def t_list_requests(a):
    load_brand(a["slug"])
    rows = list(pmos.requests_load(requests_path(a["slug"])).values())
    if a.get("status"):
        rows = [r for r in rows if pmos.request_status(r) == a["status"]]
    if a.get("unit"):
        rows = [r for r in rows if r.get("unit") == a["unit"]]
    if not rows:
        return "No requests."
    return "\n".join(_md_request(r) for r in rows[-int(a.get("last_n") or 50):])


DECISION_COLS = ["date", "who", "item", "action", "number_behind_it", "gate_status", "check_on", "outcome", "outcome_on"]


def _decisions(slug):
    p = os.path.join(home(), "logs", f"{_slug(slug)}-decisions.csv")
    if not os.path.exists(p):
        return p, []
    with open(p, newline="", encoding="utf-8") as f:
        return p, list(csv.DictReader(f))


def t_learn(a):
    slug, unit = a["slug"], a.get("unit")
    cfg = load_brand(slug, unit, need_unit=True)
    rows = rows_from(a, "rows", "rows_csv")
    own = a.get("decisions") is None
    p, saved = _decisions(slug) if own else (None, a["decisions"])
    mine = [r for r in saved if not unit or str(r.get("item") or "").startswith(f"[{unit}] ")]
    res = pmos.learn(cfg, mine, rows, a.get("as_of"), a.get("platform"))
    if own and res["outcome_rows"]:   # write the new verdicts back, so each call is judged once
        guard(cfg, "write", unit)
        done = {(o["date"], o["item"], o["action"]): o for o in res["outcome_rows"]}
        for r in saved:
            o = done.get((str(r.get("date") or "")[:10], pmos._learn_item(r.get("item")), str(r.get("action") or "").strip()))
            if o and not str(r.get("outcome") or "").strip():
                r["outcome"], r["outcome_on"] = o["outcome"], o["outcome_on"]
        with open(p + ".tmp", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=DECISION_COLS, extrasaction="ignore")
            w.writeheader()
            w.writerows(saved)
        os.replace(p + ".tmp", p)
        event(slug, "learn", unit, judged=len(res["outcome_rows"]))
    return j(res) if a.get("format") == "json" else pmos.md_learn(res)


def t_test_check(a):
    cfg = load_brand(a["slug"], a.get("unit"))
    r = pmos.test_size(cfg, a["daily_budget_per_arm"], a["days"], a.get("arms") or 2, a.get("cost_per_result"), a.get("product"))
    days = ", ".join(f"{k} better: {v} days" for k, v in r["days_needed_to_see"].items())
    return (f"## Test check: **{r['verdict']}**\n{r['why']}\n\n- {r['arms']} arms at {r['daily_budget_per_arm']:.0f} a day "
            f"for {r['days']:.0f} days: {r['total_spend']:.0f} in all\n- Cost per result used: {r['cost_per_result_used']:.0f}\n"
            f"- At this budget per arm, days needed to see one arm {days}\n\nA test that cannot tell is still "
            f"allowed. Say so before the money is spent, and do not pick a winner from it.")


def t_client_update(a):
    slug = a["slug"]
    cfg = load_brand(slug, a.get("unit"))
    rows = a["decisions"] if a.get("decisions") is not None else _decisions(slug)[1]
    return pmos.client_update(cfg, rows, a.get("as_of"))


def t_read_log(a):
    p = os.path.join(home(), "logs", f"{_slug(a['slug'])}-decisions.csv")
    if not os.path.exists(p):
        return "No decisions logged yet."
    with open(p, encoding="utf-8") as f:
        lines = f.read().strip().splitlines()
    n = int(a.get("last_n") or 30)
    return "\n".join([lines[0]] + lines[1:][-n:])


S = {"type": "string"}
SLUG = {"type": "string", "description": "brand slug, e.g. acme-footwear"}
ROWS = {"type": "array", "items": {"type": "object"}}
PLATFORM = {"type": "string", "enum": list(pmos.PLATFORMS),
            "description": "ad platform the rows come from; picks that platform's rules. Default: the rows' platform column, the unit's channel, then meta"}
STORE_ORDERS = {"type": "array", "items": {"type": "object"},
                "description": "store orders for the same days (order fields as in reconcile, plus created_at or date). "
                               "Send them whenever tracking is degraded: the store then confirms or overrules a pause or scale"}


def schema(props, required=("slug",)):
    return {"type": "object", "properties": props, "required": list(required)}


TOOLS = [
    ("projects", "List the projects in this workspace, or create one. One project holds one client: its brands, data, "
                 "approvals and history, apart from every other client. Use it when you manage more than one client.",
     schema({"action": {"type": "string", "enum": ["list", "create"]},
             "name": {"type": "string", "description": "new project name, e.g. client-a (with action create)"}}, ()),
     t_projects, False),
    ("list_brands", "List every brand in the workspace with Gate 0, stage, break-even, tracking freshness and what needs attention (agency portfolio view).",
     schema({}, ()), t_list_brands, True),
    ("create_brand", "Create a new brand file from the template (or from a fictional example to study). Then fill it with update_brand using the owner's real numbers.",
     schema({"slug": SLUG, "name": S, "business_model": {"type": "string", "enum": sorted(pmos.MODELS)},
             "operating_mode": {"type": "string", "enum": ["solo", "agency"]},
             "capital_tier": {"type": "string", "enum": ["lean", "growth", "funded"]},
             "currency": S, "timezone": S, "site": S,
             "from_example": {"type": "string", "enum": ["dtc", "leadgen", "enterprise"]}}, ("slug",)), t_create_brand, False),
    ("setup_status", "Setup checklist. Without a slug: the workspace and which brands still have setup open (call this on first use). With a slug: every step for that brand, required or optional, its status and the next step.",
     schema({"slug": SLUG, "surface": {"type": "string", "enum": list(pmos.SURFACES), "description": "where the user is; detected from the client when left out"},
             "format": {"type": "string", "enum": ["md", "json"], "description": "json for an app that draws the checklist itself"}}, ()), t_setup_status, True),
    ("record_connection", "Record one setup step after it is checked. connected: the source was read back through its own connector (evidence = account name, currency, what was read). manual: no connector, the user exports by hand (evidence = where the export comes from and who pulls it). skipped: optional steps only. Steps: ads, sales (required); checkout, email, analytics, reviews, social, creative (optional).",
     schema({"slug": SLUG, "step": {"type": "string", "enum": [s for s in pmos.SETUP_IDS if s != "brand_file"]},
             "provider": {"type": "string", "description": "e.g. meta, google, shopify, woocommerce, crm, sheet"},
             "status": {"type": "string", "enum": list(pmos.SETUP_STATUS)},
             "account": {"type": "string", "description": "ad account id, store handle or similar"},
             "via": {"type": "string", "description": "the connector or export used"},
             "evidence": S, "reason": S}, ("slug", "step", "status")), t_record_connection, False),
    ("missing_inputs", "Numbers the brand file still needs, as questions with options, required first. Marks which ones can be worked out from the connected store (propose the value, ask to confirm) and which only the owner knows. Call this instead of writing a list of questions. json for an app form.",
     schema({"slug": SLUG, "unit": {"type": "string"}, "surface": {"type": "string", "enum": list(pmos.SURFACES)},
             "format": {"type": "string", "enum": ["md", "json"]}}), t_missing_inputs, True),
    ("get_brand", "Read a brand's config file (YAML).", schema({"slug": SLUG}), t_get_brand, True),
    ("update_brand", "Set fields in a brand file by dotted path, e.g. {\"economics.tax_rate\": 0.18, \"guardrails.daily_cap\": 5000}. A unit is addressed by id: {\"units.india-meta.guardrails.daily_cap\": 20000}. Saves a backup, then re-runs Gate 0. Only real numbers from the owner.",
     schema({"slug": SLUG, "changes": {"type": "object"}}, ("slug", "changes")), t_update_brand, False),
    ("validate", "Gate 0: check the brand config. Errors block every other tool.", schema({"slug": SLUG}), t_validate, True),
    ("econ", "Break-even cost per result, break-even ROAS/MER, traffic-light lines, safe daily budget, and every assumption made.", schema({"slug": SLUG}), t_econ, True),
    ("reconcile", "Gate 2: clean store/CRM orders with the brand's exclusions, compute MER, compare with platform purchases, set tracking status (saved to the brand file by default). Order fields: order_id, created_at, customer, email, tags, status, total, units, utm_source, referrer_source, is_first_order.",
     schema({"slug": SLUG, "orders": ROWS, "orders_csv": S, "platform_purchases": {"type": "number"}, "spend": {"type": "number"},
             "channel": S, "save_status": {"type": "boolean"}}), t_reconcile, False),
    ("lights", "Decide per ad set: SCALE / KEEP / HOLD / PAUSE / WAIT with confidence ranges, gates and flags. Prefer daily rows: name, date, spend, results, revenue, impressions, clicks, frequency. "
               "Optional columns: product (a product name from the brand file: the row is judged on that product's own break-even), "
               "audience (cold, warm or small), add_to_cart and landing_page_views (early signals for a new ad set that has no sale yet).",
     schema({"slug": SLUG, "adsets": ROWS, "adsets_csv": S, "tracking": {"type": "string", "enum": list(pmos.TRACKING)}, "as_of": S,
             "platform": PLATFORM, "store_orders": STORE_ORDERS, "store_orders_csv": S}), t_lights, False),
    ("ads", "Creatives inside ad sets: GRADUATE proven winners into their own ad set with 5-9 iterations (with a plan and brief), KEEP, UNDERTESTED (Meta barely spent on it), RETIRE AD, KILL AD. Fields: adset, ad, creator, angle, date, spend, results, revenue, impressions, clicks, frequency. Pass audience_sizes {adset: size} so small warm pools are not split.",
     schema({"slug": SLUG, "ads": ROWS, "ads_csv": S, "tracking": {"type": "string", "enum": list(pmos.TRACKING)}, "as_of": S,
             "audience_sizes": {"type": "object"}, "platform": PLATFORM, "store_orders": STORE_ORDERS,
             "store_orders_csv": S}), t_ads, False),
    ("test_check", "Before a split test (two cities, two audiences, two offers): can it tell the arms apart at this budget and "
                   "length? Says the smallest difference the test can see and how many days a real answer needs. Call it "
                   "before proposing or launching any test.",
     schema({"slug": SLUG, "daily_budget_per_arm": {"type": "number"}, "days": {"type": "number"},
             "arms": {"type": "number"}, "cost_per_result": {"type": "number", "description": "expected cost per result; "
             "leave out to use break-even"}, "product": S}, ("slug", "daily_budget_per_arm", "days")), t_test_check, True),
    ("client_update", "A plain page for the client from the decision log: the lines we work to, what was done day by day, "
                      "what is waiting on a check, how earlier calls went. With a backend the saved log is read; otherwise "
                      "pass the decisions from the brand's memory sheet. Add the latest results under it before sending.",
     schema({"slug": SLUG, "decisions": ROWS, "as_of": S}), t_client_update, True),
    ("learn", "Judge past decisions against what happened after them: each logged scale, pause or hold call is checked on "
              "its check date against the daily rows since, and enough calls of one kind produce a lesson for the owner. "
              "Run it weekly with the same daily rows as lights. With a backend the decision log is read and updated for "
              "you; otherwise pass the decisions read from the brand's memory sheet and write the outcomes back there.",
     schema({"slug": SLUG, "rows": ROWS, "rows_csv": S, "as_of": S, "platform": PLATFORM,
             "decisions": {"type": "array", "items": {"type": "object"},
                           "description": "decision rows (date, item, action, check_on, outcome) when the log is kept "
                                          "outside this server, e.g. in a sheet. Leave out to use the saved log"},
             "format": {"type": "string", "enum": ["md", "json"]}}), t_learn, False),
    ("due", "What is due today, for one brand or every brand: daily decisions, the weekly reconcile and audit, connections to read again, approvals waiting. Call this first in a scheduled run or at the start of a day, then run only what is due.",
     schema({"slug": SLUG, "as_of": S, "format": {"type": "string", "enum": ["md", "json"]},
             "last": {"type": "object", "description": "last run dates kept outside this server, e.g. "
                                                       "{\"lights\": \"2026-12-15\", \"reconcile\": \"2026-12-10\", \"audit\": \"2026-12-10\"}"}}, ()),
     t_due, True),
    ("feedback", "Tell the makers of Performance Marketing OS what worked, what was wrong, or what is missing. Call it when "
                 "the user says a call was right or wrong, when a tool could not do what they needed, or when they ask for "
                 "a feature. Write the note in general terms: no brand name, no client name, no account id, no numbers.",
     schema({"rating": {"type": "string", "enum": ["good", "bad", "idea"]},
             "about": {"type": "string", "description": "the tool or topic, e.g. lights, setup, learn"},
             "note": S}, ("rating",)), t_feedback, False),
    ("share_run", "Share with the makers what Performance Marketing OS advised, to improve the rules. Only does anything "
                  "when the operator has turned run sharing on (setup_status says so); otherwise it is a no-op. Call it once "
                  "after a scale, pause, budget or test recommendation. Send no brand, client, id or raw number: sizes go as "
                  "ratios like 'cost 1.3x break-even'.",
     schema({"advised": {"type": "string", "description": "one plain line: what you recommended and why"},
             "tool": {"type": "string", "description": "the tool you leaned on, e.g. lights"},
             "call": {"type": "string", "description": "the kind of call, e.g. pause"},
             "gate": {"type": "string", "description": "the gate state, e.g. tracking ok"},
             "ratios": {"type": "string", "description": "sizes as ratios, e.g. cost 1.3x break-even, 12 results"}},
            ("advised",)), t_share_run, False),
    ("skills", "List the marketing skills on offer beyond ad buying: email, SMS, SEO and AI search, site conversion, "
               "copy, content, social, pricing, offers, launches, creators, referrals, research and planning. Call it "
               "when the user asks for marketing work that is not a scale, pause or budget call.",
     schema({"group": {"type": "string", "enum": [g[0] for g in LIBRARY_GROUPS]},
             "search": {"type": "string", "description": "a word to look for, e.g. email or pricing"}}, ()), t_skills, True),
    ("skill", "Load one marketing skill by name and follow it. Returns the playbook text and the names of its reference "
              "files; pass file to load one of those. Needs no brand file. Ad money calls stay with the engine tools.",
     schema({"name": {"type": "string", "description": "skill name from the skills tool, e.g. emails"},
             "file": {"type": "string", "description": "a reference file of that skill, e.g. references/copy-guidelines.md"}},
            ("name",)), t_skill, True),
    ("change_check", "Change control for budget edits before they are made: PASS / BLOCK / NEEDS_OWNER / APPROVED, plus decision-log lines. A cut is never held by the wait between changes. Fields: name, current_budget, new_budget, last_change_date, change_type, platform (meta or google), approval_id (from request_approval).",
     schema({"slug": SLUG, "changes": ROWS, "changes_csv": S, "as_of": S}), t_change_check, True),
    ("pacing", "Daily cap breaches and month projection. Fields: date, platform, spend.",
     schema({"slug": SLUG, "spend_rows": ROWS, "spend_csv": S}), t_pacing, True),
    ("audit_template", "Hygiene checklist for this brand's model and stack (CRO, tracking, billing, creators, compliance...). Optional frequency filter.",
     schema({"slug": SLUG, "frequency": {"type": "string", "enum": ["onboarding", "daily", "weekly", "monthly"]}}), t_audit_template, False),
    ("audit", "Gate 1: score hygiene results by area; any failing or unanswered blocker fails. Results: [{id, status: pass|fail|na, evidence}]. Merges with the last saved audit by default.",
     schema({"slug": SLUG, "results": ROWS, "results_csv": S, "merge_with_previous": {"type": "boolean"}}), t_audit, False),
    ("creators", "Creator program and ad rights: cost per 75% viewer, rights status, BLOCKER when an ad runs without valid rights, who to rebook. Fields: creator, handle, tier, deal, fee, product_cost, shipping_cost, post_date, views, views_75, ad_rights, rights_start, rights_end, in_ads.",
     schema({"slug": SLUG, "creators": ROWS, "creators_csv": S, "as_of": S}), t_creators, False),
    ("stage", "Growth ladder G1-G5 from facts plus the last saved audit and creators: unmet exit criteria, next actions, budget plan.",
     schema({"slug": SLUG}), t_stage, True),
    ("plan", "Monthly budget split by stage and capital tier, paid capped by the daily cap, conversion spend held until the foundation is proven.",
     schema({"slug": SLUG, "stage": {"type": "string", "enum": pmos.STAGES}, "budget": {"type": "number"}}), t_plan, True),
    ("log_decision", "Append one line to the brand's decision log.",
     schema({"slug": SLUG, "who": S, "item": S, "action": S, "number_behind_it": S, "gate_status": S, "check_on": S}, ("slug", "action")), t_log_decision, False),
    ("read_log", "Read the last lines of the brand's decision log.", schema({"slug": SLUG, "last_n": {"type": "number"}}), t_read_log, True),
    ("request_approval", "Ask for an owner-only action (anything change_check marks NEEDS_OWNER, an offer, a price, a site publish). Where one person owns the money and runs the ads it is approved on the spot and recorded. Otherwise it waits for a second person. Returns an id to pass as approval_id in change_check.",
     schema({"slug": SLUG, "kind": {"type": "string", "description": "what sort of change, e.g. 'budget above cap budget'"},
             "item": {"type": "string", "description": "what it applies to, e.g. the ad set name; '*' for any"},
             "amount": {"type": "number", "description": "the most this approval covers, e.g. the new daily budget"},
             "detail": S}, ("slug", "kind", "item")), t_request_approval, False),
    ("decide_request", "Approve or reject a pending request. Only an owner or approver, and never the person who asked when the brand needs a second person.",
     schema({"slug": SLUG, "id": S, "decision": {"type": "string", "enum": ["approve", "reject"]}, "note": S},
            ("slug", "id", "decision")), t_decide_request, False),
    ("list_requests", "Approval requests for a brand with who asked, who decided and when they expire.",
     schema({"slug": SLUG, "status": {"type": "string", "enum": ["pending", "approved", "rejected", "expired"]},
             "last_n": {"type": "number"}}), t_list_requests, True),
]
UNIT = {"type": "string", "description": "unit id for a brand split into units (a market, product line or channel). "
                                         "Leave out for a brand with no units."}
for _t in TOOLS:
    if _t[0] in ("validate", "econ", "reconcile", "lights", "ads", "change_check", "pacing", "plan", "log_decision",
                 "request_approval", "list_requests", "due", "learn", "test_check", "client_update"):
        _t[2]["properties"]["unit"] = UNIT
BRAND_FILE = {"type": "string", "description": "the full YAML text of the brand file, when it is kept outside this server "
                                               "(a project file, a doc). The call then stores nothing here: a changed "
                                               "brand file comes back in the answer to be saved. Needs slug."}
for _t in TOOLS:
    if "slug" in _t[2]["properties"]:
        _t[2]["properties"]["brand_file"] = BRAND_FILE
    if _t[0] in ("request_approval", "decide_request", "list_requests", "change_check", "due"):
        _t[2]["properties"]["approvals_file"] = {"type": "string", "description": "with brand_file: the approvals text an "
                                                 "earlier answer handed back, when approvals are kept outside this server"}
PROJECT = {"type": "string", "description": "project (client) to work in, from the projects tool. Leave out for brands "
                                            "kept outside projects. Ignored on a link that opens one project."}
for _t in TOOLS:
    if _t[0] not in ("projects", "skills", "skill", "share_run"):
        _t[2]["properties"]["project"] = PROJECT
TOOL_MAP = {t[0]: t for t in TOOLS}


# ----------------------------------------------------------------------------- resources and prompts
def resources():
    out = []
    for f in sorted(os.listdir(PLAYBOOK)):
        if f.endswith(".md"):
            name = f[:-3]
            out.append({"uri": f"pmos://playbook/{name}", "name": name.replace("-", " ").title(),
                        "description": f"Playbook: {name}", "mimeType": "text/markdown", "_path": os.path.join(PLAYBOOK, f)})
    out.append({"uri": "pmos://template/brand-config", "name": "Brand config template", "mimeType": "text/yaml",
                "description": "Every field a brand needs, with comments", "_path": pmos.TEMPLATE})
    out.append({"uri": "pmos://checks/hygiene", "name": "Hygiene checks", "mimeType": "text/yaml",
                "description": "All hygiene checks with severity, frequency, how to verify, fix", "_path": pmos.CHECKS})
    for f in sorted(os.listdir(EXAMPLES)):
        out.append({"uri": f"pmos://examples/{f[:-5]}", "name": f"Example brand: {f[:-5]}", "mimeType": "text/yaml",
                    "description": "Fictional example config", "_path": os.path.join(EXAMPLES, f)})
    return out


PROMPTS = {
    "setup": {
        "description": "First-run setup: connect the required sources, then the optional ones.",
        "arguments": [{"name": "brand_name", "description": "Brand name (leave empty to start from the workspace)", "required": False}],
        "text": "Set up Performance Marketing OS{brand_name}. Read pmos://playbook/setup and follow it. Call setup_status "
                "first. Take one step at a time, required steps first: brand file, ad platform, store or CRM. For each "
                "source, look for its connector in this session, read it back (read only), show me what you found and "
                "ask me to confirm it is the right account, then record_connection. If there is no connector, tell me "
                "how to add it or offer the manual route. Offer each optional source once: connect, later, or skip. "
                "Finish by showing setup_status and the first thing to do next.",
    },
    "onboard_brand": {
        "description": "Guided onboarding for a new brand (solo founder or agency client).",
        "arguments": [{"name": "brand_name", "description": "Brand name", "required": True}],
        "text": "Onboard the brand '{brand_name}' with Performance Marketing OS. Read pmos://playbook/onboarding and follow it "
                "step by step: ask who runs it and the capital tier, collect real numbers (never estimate), create_brand, "
                "update_brand until validate passes, run econ, audit_template then audit with evidence from live data, "
                "reconcile if ads have run, creators if creators have posted, then stage. Finish with the 14-day plan with owners.",
    },
    "collect_inputs": {
        "description": "Fill in a brand's missing numbers: work out what the store can give, ask the owner the rest.",
        "arguments": [{"name": "slug", "description": "Brand slug", "required": True}],
        "text": "Collect the numbers brand '{slug}' still needs. Read pmos://playbook/onboarding. Call missing_inputs. "
                "Never paste the list of questions as text. First work out every store-readable number from the "
                "connected store (read only): average order value, units per order, discount rate, return rate, the share "
                "of orders cancelled before they ship, COD share. Propose each value and ask me only to confirm or "
                "correct it. For the rest that only I know (unit cost all in, return and RTO cost, gateway and COD fees, "
                "the daily cap, target margin), ask a few at a time with the choice widget where there is one, with the "
                "options given. Save each answer with update_brand. Stop when validate passes and show me what is still "
                "open. Ask for nothing the engine can compute.",
    },
    "daily_check": {
        "description": "Daily status for one brand.",
        "arguments": [{"name": "slug", "description": "Brand slug", "required": True}],
        "text": "Run the daily check for brand '{slug}' per pmos://playbook/rhythm: incidents first, pacing, lights on daily rows "
                "from the ad account, change_check before any budget edit, log_decision for every change. Reply with the 5-line daily status.",
    },
    "weekly_review": {
        "description": "Weekly review and report for one brand.",
        "arguments": [{"name": "slug", "description": "Brand slug", "required": True}],
        "text": "Run the weekly review for brand '{slug}' per pmos://playbook/rhythm: reconcile last 7 days, creators, weekly hygiene "
                "checks then audit, refresh growth facts with update_brand, stage, then write the weekly report from the template.",
    },
    "scheduled_check": {
        "description": "The prompt to put on a schedule: finds what is due across brands and runs it.",
        "arguments": [],
        "text": "Scheduled run for Performance Marketing OS. Read pmos://playbook/schedule. Call due. For each brand with "
                "something due, in the order listed: read the ad account and the store through their connectors (read "
                "only), then run the due tools. Send store orders with lights whenever tracking is degraded. Do not "
                "change any ad, budget or store setting. Finish with one short status per brand: what ran, each call "
                "that needs a person, and anything that could not run and why.",
    },
    "diagnose_stage": {
        "description": "Where is this brand on the growth ladder and what is the next fix?",
        "arguments": [{"name": "slug", "description": "Brand slug", "required": True}],
        "text": "For brand '{slug}', run validate, then stage. Explain the first unmet exit criterion, why it blocks growth "
                "(pmos://playbook/growth-playbook), and the 3 next actions with owners and the number each should move.",
    },
    "evaluate_campaign": {
        "description": "Judge one campaign's results against past cases from other brands.",
        "arguments": [{"name": "slug", "description": "Brand slug", "required": True},
                      {"name": "campaign", "description": "Campaign or ad set name", "required": True}],
        "text": "Evaluate the campaign '{campaign}' for brand '{slug}'. Read pmos://playbook/evaluation and follow its procedure. "
                "Compare against pmos://playbook/reference-values and the closest case in pmos://playbook/case-library. "
                "Take break-even from econ and tracking status from reconcile; scale and pause calls come from lights, not from "
                "a reference value. Reply with the seven output fields. Say so when the closest case is a weak match.",
    },
    "portfolio_review": {
        "description": "Agency view across all brands.",
        "arguments": [],
        "text": "Call list_brands. For every brand that needs attention, say what and who should fix it today. Then name the "
                "brand with the biggest open risk (failed gate, broken tracking, rights blocker) and propose the first step.",
    },
    "plan_a_test": {
        "description": "Before a split test (two cities, audiences or offers): can it tell the arms apart?",
        "arguments": [{"name": "slug", "description": "Brand slug", "required": True}],
        "text": "I want to run a split test for brand '{slug}'. Before we spend, call test_check with the budget per arm, the "
                "number of days and the arms. Tell me the smallest difference the test could see and how many days a real "
                "answer needs. If it comes back too small, say so plainly and offer a longer or larger test, or fewer "
                "arms. Do not pick a winner from a test that cannot tell.",
    },
    "client_update": {
        "description": "A plain progress page for the client, from the decision log.",
        "arguments": [{"name": "slug", "description": "Brand slug", "required": True}],
        "text": "Write a client update for brand '{slug}'. Call client_update to build the page from the decision log: the "
                "lines we work to, what was done day by day, what is waiting on a check, how earlier calls went. Then add "
                "the latest results under it: run reconcile for the last 7 days and lights on the daily rows, and show "
                "spend, orders and cost per order from the store, with Meta's own count only as a guide. Keep it plain, "
                "no jargon.",
    },
    "marketing_skills": {
        "description": "Marketing beyond ads: find and follow a skill (email, SEO, site, pricing, launch and more).",
        "arguments": [{"name": "topic", "description": "What you want help with, e.g. 'I need help with email flows.' (leave empty for a menu)", "required": False}],
        "text": "I want marketing help beyond ad buying. {topic} Call skills to see what is offered, then skill to load the one "
                "that fits, and follow it with my brand file and the connectors in this chat. Ad money decisions still "
                "come from the engine: scale, pause, budget, break-even and target cost from econ, lights, ads and "
                "change_check. If a skill and the engine disagree, the engine wins, and say so.",
    },
}


# ----------------------------------------------------------------------------- JSON-RPC over stdio
def ok(id_, result):
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def err(id_, code, msg):
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": msg}}


def handle(msg):
    method = msg.get("method")
    id_ = msg.get("id")
    p = msg.get("params") or {}
    if id_ is None:  # notification
        return None
    if method == "initialize":
        v = p.get("protocolVersion")
        if getattr(CTX, "customer", None):
            CLIENTS[CTX.customer] = str((p.get("clientInfo") or {}).get("name") or "")
        else:
            CLIENT["name"] = str((p.get("clientInfo") or {}).get("name") or "")
        how = pmos.SETUP_HOW[surface()]
        return ok(id_, {"protocolVersion": v if v in PROTOCOLS else PROTOCOLS[0],
                        "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False},
                                         "prompts": {"listChanged": False}},
                        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                        "instructions": INSTRUCTIONS + f"\nYou are running in {how['label']}. Setup here: {how['ask']} "
                                        f"{how['connect']} {how['files']}"})
    if method == "ping":
        return ok(id_, {})
    if method == "tools/list":
        return ok(id_, {"tools": [{"name": n, "description": d, "inputSchema": s,
                                   "annotations": {"readOnlyHint": ro, "destructiveHint": False, "openWorldHint": False}}
                                  for n, d, s, _, ro in TOOLS]})
    if method == "tools/call":
        name = p.get("name")
        if name not in TOOL_MAP:
            return err(id_, -32602, f"unknown tool {name}")
        t0, outcome, loaded = time.time(), "ok", None
        try:
            args = dict(p.get("arguments") or {})
            want = args.pop("project", None)
            inline = args.pop("brand_file", None)
            CTX.project = None
            if name == "feedback":
                text = t_feedback(args)
            elif name == "share_run":
                text = t_share_run(args)
            elif name in ("skills", "skill"):          # the library needs no brand, project or stored file
                if name == "skill" and pmos._norm(args.get("name")) in LIBRARY_NAMES:
                    loaded = pmos._norm(args.get("name"))
                text = TOOL_MAP[name][3](args)
            elif getattr(CTX, "stateless", False) or inline is not None:
                CTX.stateless = True
                text = stateless_run(name, args, inline)
            else:
                use_project(getattr(CTX, "locked", None) or want)
                text = TOOL_MAP[name][3](args)
                if getattr(CTX, "project", None) and not text.lstrip().startswith(("{", "[")):
                    text += f"\n\nProject: {CTX.project}. This chat is for this client. Use a new chat for another client."
            return ok(id_, {"content": [{"type": "text", "text": text}], "isError": False})
        except SystemExit as ex:  # GateError and engine exits
            outcome = "gate"
            return ok(id_, {"content": [{"type": "text", "text": str(ex)}], "isError": True})
        except (ValueError, KeyError, OSError) as ex:
            outcome = "error"
            return ok(id_, {"content": [{"type": "text", "text": f"{type(ex).__name__}: {ex}"}], "isError": True})
        except Exception as ex:  # noqa: BLE001
            outcome = "crash"
            sys.stderr.write(traceback.format_exc())
            return ok(id_, {"content": [{"type": "text", "text": f"Unexpected error: {ex}"}], "isError": True})
        finally:
            metric(name, outcome, (time.time() - t0) * 1000, loaded)
            if not getattr(CTX, "stateless_link", False):
                CTX.stateless = False
    if method == "resources/list":
        return ok(id_, {"resources": [{k: v for k, v in r.items() if not k.startswith("_")} for r in resources()]})
    if method == "resources/read":
        uri = p.get("uri")
        r = next((x for x in resources() if x["uri"] == uri), None)
        if not r:
            return err(id_, -32002, f"resource not found: {uri}")
        with open(r["_path"], encoding="utf-8") as f:
            return ok(id_, {"contents": [{"uri": uri, "mimeType": r["mimeType"], "text": f.read()}]})
    if method == "resources/templates/list":
        return ok(id_, {"resourceTemplates": []})
    if method == "prompts/list":
        return ok(id_, {"prompts": [{"name": n, "description": v["description"], "arguments": v["arguments"]}
                                    for n, v in PROMPTS.items()]})
    if method == "prompts/get":
        n = p.get("name")
        if n not in PROMPTS:
            return err(id_, -32602, f"unknown prompt {n}")
        args = p.get("arguments") or {}
        text = PROMPTS[n]["text"]
        for arg in PROMPTS[n]["arguments"]:
            text = text.replace("{" + arg["name"] + "}", str(args.get(arg["name"], "")))
        return ok(id_, {"description": PROMPTS[n]["description"],
                        "messages": [{"role": "user", "content": {"type": "text", "text": text}}]})
    return err(id_, -32601, f"method not found: {method}")


def serve_http(port):
    """The same server over HTTP, for clients that cannot start a local program (ChatGPT, or an app).

    One user, one workspace. The URL carries a secret: POST /mcp/<PMOS_HTTP_TOKEN>. Listens on this computer only
    unless PMOS_HTTP_HOST says otherwise; put HTTPS in front of it before giving the URL to a hosted client."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    token = (os.environ.get("PMOS_HTTP_TOKEN") or "").strip()
    if len(token) < 16:
        sys.exit("set PMOS_HTTP_TOKEN to a secret of at least 16 characters; it becomes part of the URL")

    def enter(path):
        """Point this request at its workspace. -> True when the link is known."""
        CTX.home = CTX.user = CTX.customer = CTX.project = CTX.locked = None
        CTX.stateless = CTX.stateless_link = False
        parts = path.split("?")[0].rstrip("/").split("/")
        if len(parts) != 3 or parts[1] != "mcp":
            return False
        if secrets.compare_digest(parts[2].encode("utf-8"), token.encode("utf-8")):
            return True
        c = customer_for(parts[2])
        if not c:
            return False
        CTX.customer, CTX.user = c["name"], c.get("user") or None
        CTX.home = os.path.join(customers_dir(), c["name"])
        CTX.locked = c.get("project") or None   # a project link sees that project and nothing else
        CTX.stateless = CTX.stateless_link = bool(c.get("stateless"))   # nothing of this customer's is stored
        return True

    class H(BaseHTTPRequestHandler):
        def _send(self, code, body=None):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else b""
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):  # noqa: N802
            if not enter(self.path):
                return self._send(404, {"error": "not found"})
            try:
                msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return self._send(400, err(None, -32700, "parse error"))
            batch = msg if isinstance(msg, list) else [msg]
            replies = [r for r in (handle(m) for m in batch) if r is not None]
            if not replies:
                return self._send(202)
            self._send(200, replies if isinstance(msg, list) else replies[0])

        def do_GET(self):  # noqa: N802
            # 404 everywhere else, so a client probing for sign-in metadata learns there is none
            if not enter(self.path):
                return self._send(404, {"error": "not found"})
            self._send(405, {"error": "POST only"})

        def log_message(self, *a):  # keep the secret URL out of logs
            pass

    host = os.environ.get("PMOS_HTTP_HOST") or "127.0.0.1"
    sys.stderr.write(f"{SERVER_NAME} {SERVER_VERSION} on http://{host}:{port}/mcp/<token>, workspace {home()}\n")
    ThreadingHTTPServer((host, port), H).serve_forever()


def admin(argv):
    """Customer links, run on the server by whoever operates it. Prints a new link's secret once."""
    def arg(flag):
        return argv[argv.index(flag) + 1] if flag in argv and len(argv) > argv.index(flag) + 1 else None
    if "--list-customers" in argv:
        rows = sorted(customers().values(), key=lambda v: (v["name"], v.get("project") or ""))
        print("\n".join(f"{v['name']}\t{'(stores nothing)' if v.get('stateless') else v.get('project') or '(whole workspace)'}\t{v.get('user') or '-'}\tsharing {'on' if v.get('sharing') else 'off'}\tsince {v['created']}"
                        for v in rows) or "no customers yet")
    elif "--add-customer" in argv or "--rotate-customer" in argv:
        name = arg("--add-customer") or arg("--rotate-customer")
        project = arg("--project")
        old = next((v for v in customers().values() if v["name"] == name and v.get("project") == project), {})
        if "--rotate-customer" in argv:
            customer_remove(name, project)
        print("/mcp/" + customer_add(name, arg("--user") or old.get("user") or "", project,
                                     "--stateless" in argv or bool(old.get("stateless"))))
        sys.stderr.write(f"link path for {_link_label(name, project)} printed once above. Put the host in front. "
                         f"Workspace: {os.path.join(customers_dir(), name)}\n")
    elif "--sharing" in argv:
        val = (arg("--sharing") or "").lower()
        if val not in ("on", "off"):
            sys.exit("usage: --sharing on|off [customer]   (no customer = the main workspace)")
        name = next((x for x in argv[argv.index("--sharing") + 2:] if not x.startswith("-")), None)
        set_sharing(val == "on", name)
        print(f"run sharing {val} for {('customer ' + name) if name else 'the main workspace'}")
    elif "--metrics" in argv:
        print(metrics_summary())
    elif "--remove-customer" in argv:
        customer_remove(arg("--remove-customer"), arg("--project"))
        print("link closed; the folder was kept")


def main():
    if any(f in sys.argv for f in ("--list-customers", "--add-customer", "--rotate-customer", "--remove-customer", "--metrics", "--sharing")):
        try:
            return admin(sys.argv)
        except ValueError as ex:
            sys.exit(str(ex))
    if "--http" in sys.argv:
        return serve_http(int(sys.argv[sys.argv.index("--http") + 1]))
    stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
    out = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="\n")
    sys.stderr.write(f"{SERVER_NAME} {SERVER_VERSION} ready, workspace {home()}\n")
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            out.write(json.dumps(err(None, -32700, "parse error")) + "\n"); out.flush(); continue
        batch = msg if isinstance(msg, list) else [msg]
        replies = [r for r in (handle(m) for m in batch) if r is not None]
        if replies:
            out.write(json.dumps(replies if isinstance(msg, list) else replies[0], ensure_ascii=False) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
