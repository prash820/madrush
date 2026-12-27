"""End-to-end test of the MCP server using the official MCP Python client over stdio.

Run: python tests/test_server.py   (needs `pip install mcp` on the test machine only; the server itself needs nothing)
The server runs with -I and an empty PYTHONPATH except its own lib, the way an install would.
"""
import asyncio
import os
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.environ.get("PMOS_SERVER") or os.path.join(HERE, "..", "bundle", "server", "main.py")

ADSETS = [
    {"name": "RT-VV75", "date": f"2026-12-0{d}", "spend": 1300, "results": r, "revenue": 4000 * r,
     "impressions": 6000, "clicks": 90, "frequency": 1.8}
    for d, r in zip(range(1, 10), [1, 2, 1, 1, 1, 0, 1, 0, 0])
]
ORDERS = [
    {"order_id": "1", "customer": "Test Buyer", "total": "4000", "units": "1", "utm_source": "facebook"},
    {"order_id": "2", "customer": "A", "total": "4000", "units": "1", "utm_source": "facebook"},
    {"order_id": "3", "customer": "B", "total": "4000", "units": "1", "utm_source": "instagram"},
    {"order_id": "4", "customer": "C", "total": "7200", "units": "2", "utm_source": "google"},
]


async def run():
    ws = tempfile.mkdtemp(prefix="pmos-ws-")
    params = StdioServerParameters(command=sys.executable, args=["-I", "-B", SERVER], env={"PMOS_HOME": ws})
    results = []

    def check(name, cond, detail=""):
        results.append((name, bool(cond)))
        print(("PASS" if cond else "FAIL"), name, "" if cond else detail[:400])

    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            init = await s.initialize()
            check("initialize + instructions", init.server_info.name == "perf-marketing-os" and "G1 Foundation" in (init.instructions or ""))
            tools = {t.name for t in (await s.list_tools()).tools}
            check("33 tools listed", len(tools) == 33, str(tools))
            ls = (await s.call_tool("skills", {})).content[0].text
            check("skills: 41 listed in groups, with the source named", "41 skills" in ls and "| emails |" in ls
                  and "## Search and AI search (seo)" in ls and "MIT" in ls and "marketing-council" not in ls, ls[-300:])
            one = (await s.call_tool("skills", {"group": "retention"})).content[0].text
            check("skills: a group narrows the list", "5 skills" in one and "| sms |" in one and "| ads |" not in one, one)
            sk = (await s.call_tool("skill", {"name": "emails"})).content[0].text
            check("skill: our note sits above the unchanged text", sk.startswith("MADRUSH NOTE") and "the engine wins" in sk
                  and "references/copy-guidelines.md" in sk and "# Email Sequence Design" in sk, sk[:400])
            with open(os.path.join(HERE, "..", "bundle", "server", "library", "marketingskills", "skills", "emails", "SKILL.md"), encoding="utf-8") as f:
                check("skill: the third-party text is served as written", sk.endswith(f.read()))
            ref = (await s.call_tool("skill", {"name": "emails", "file": "references/copy-guidelines.md"})).content[0].text
            check("skill: a reference file loads", "emails / references/copy-guidelines.md" in ref and len(ref) > 800, ref[:200])
            for bad in ({"name": "marketing-council"}, {"name": "emails", "file": "../ads/SKILL.md"}, {"name": "../../pmos"}):
                rb = await s.call_tool("skill", bad)
                check(f"skill: {bad} is refused", "ValueError" in rb.content[0].text, rb.content[0].text[:200])
            check("instructions: skills never decide ad money", "A loaded skill never decides ad money" in (init.instructions or ""))
            res = (await s.list_resources()).resources
            check("playbook resources", any(str(x.uri) == "pmos://playbook/growth-playbook" for x in res))
            rd = await s.read_resource("pmos://playbook/growth-playbook")
            check("read playbook", "Growth playbook" in rd.contents[0].text)
            uris = {str(x.uri) for x in res}
            check("evaluation resources", {"pmos://playbook/evaluation", "pmos://playbook/reference-values",
                                           "pmos://playbook/case-library"} <= uris)
            check("units playbook and enterprise example served", {"pmos://playbook/units-and-approvals",
                                                                     "pmos://examples/example-enterprise"} <= uris, str(uris))
            ev = await s.read_resource("pmos://playbook/reference-values")
            check("reference values read", "Observed" in ev.contents[0].text)
            pr = (await s.list_prompts()).prompts
            ep = await s.get_prompt("evaluate_campaign", {"slug": "acme", "campaign": "evergreen"})
            check("evaluate prompt fill", "'evergreen'" in ep.messages[0].content.text and "'acme'" in ep.messages[0].content.text)
            check("prompts", {p.name for p in pr} >= {"onboard_brand", "weekly_review", "daily_check"})
            check("prompts: info-collection and the new tools have prompts too",
                  {p.name for p in pr} >= {"collect_inputs", "plan_a_test", "client_update", "marketing_skills"}, str({p.name for p in pr}))
            ci = await s.get_prompt("collect_inputs", {"slug": "acme"})
            check("collect_inputs prompt", "missing_inputs" in ci.messages[0].content.text and "'acme'" in ci.messages[0].content.text)
            ms = await s.get_prompt("marketing_skills", {})
            check("marketing_skills prompt reads clean with no topic", "beyond ad buying.  Call skills" in ms.messages[0].content.text, ms.messages[0].content.text[:120])
            gp = await s.get_prompt("weekly_review", {"slug": "acme"})
            check("prompt fill", "'acme'" in gp.messages[0].content.text)

            async def call(tool, **args):
                out = await s.call_tool(tool, args)
                return out.is_error, out.content[0].text

            e, t = await call("list_brands")
            check("empty workspace", not e and "No brands yet" in t and "setup_status" in t, t)
            e, t = await call("setup_status")
            check("first run setup: workspace view", not e and "Brands: 0" in t and "create_brand" in t, t)
            sp = await s.get_prompt("setup", {})
            check("setup prompt", "setup_status" in sp.messages[0].content.text)
            check("setup playbook served", "pmos://playbook/setup" in uris)
            e, t = await call("due")
            check("due on an empty workspace", not e and "No brands yet" in t, t)
            sc = await s.get_prompt("scheduled_check", {})
            check("scheduled prompt and playbook", "Call due" in sc.messages[0].content.text and "pmos://playbook/schedule" in uris)
            e, t = await call("create_brand", slug="new-brand", name="New Brand", business_model="lead_gen")
            check("create blank brand lists errors", not e and "errors" in t, t)
            e, t = await call("missing_inputs", slug="new-brand")
            check("blank brand: inputs listed as questions, required first", not e and "| required | owner |" in t
                  and "value_per_customer" in t and "How to ask" in t, t)
            e, t = await call("missing_inputs", slug="new-brand", surface="app", format="json")
            check("app gets inputs as a form spec", not e and '"options"' in t and "one form" in t, t)
            e, t = await call("missing_inputs", slug="new-brand", surface="claude")
            check("claude is told to use the question widget", not e and "question widget" in t, t)
            e, t = await call("econ", slug="new-brand")
            check("gate 0 blocks econ on blank brand", e and "GATE 0 FAILED" in t, t)
            e, t = await call("create_brand", slug="acme", from_example="dtc", name="Acme")
            check("create from example", not e, t)
            e, t = await call("create_brand", slug="acme")
            check("refuse overwrite", e and "already exists" in t, t)
            e, t = await call("create_brand", slug="../etc")
            check("slug traversal refused", e and "slug" in t, t)
            e, t = await call("validate", slug="acme")
            check("example passes gate 0", not e and '"PASS"' in t, t)
            e, t = await call("econ", slug="acme")
            check("econ numbers", not e and "1454.03" in t, t)
            e, t = await call("update_brand", slug="acme", changes={"guardrails.daily_cap": None})
            check("update can break gate 0 and says so", not e and '"FAIL"' in t and "daily_cap" in t, t)
            e, t = await call("update_brand", slug="acme", changes={"guardrails.daily_cap": 5000})
            check("update fixes it", not e and '"PASS"' in t, t)
            check("history backup kept", len(os.listdir(os.path.join(ws, "brands", ".history"))) >= 2)
            e, t = await call("lights", slug="acme", adsets=ADSETS, as_of="2026-12-09")
            check("setup gate blocks lights", e and "SETUP INCOMPLETE" in t and "ads, sales" in t, t)
            e, t = await call("setup_status", slug="acme")
            check("setup status lists required and optional", not e and "not ready" in t and "| required | TO DO |" in t
                  and "| optional | TO DO |" in t and "Next step: ads" in t, t)
            e, t = await call("setup_status", slug="acme", surface="chatgpt")
            check("chatgpt setup says upload, never a path", not e and "How to do it in ChatGPT" in t and "never a file path" in t, t)
            e, t = await call("setup_status", slug="acme", surface="claude")
            check("claude setup points at connectors", not e and "How to do it in Claude" in t and "Settings, Connectors" in t, t)
            e, t = await call("setup_status", slug="acme", surface="app", format="json")
            check("app gets the checklist as json", not e and '"surface": "app"' in t and '"actions"' in t and '"skip"' in t, t)
            e, t = await call("record_connection", slug="acme", step="ads", provider="meta", status="connected", account="act_1")
            check("connected needs evidence", e and "evidence" in t, t)
            e, t = await call("record_connection", slug="acme", step="sales", status="skipped")
            check("required step cannot be skipped", e and "cannot be skipped" in t, t)
            e, t = await call("record_connection", slug="acme", step="ads", provider="meta", status="connected", account="act_1",
                              via="ads connector", evidence="Acme, INR, 7 days spend 9100")
            check("record ads", not e and "meta (connected, act_1)" in t and "Next step: sales" in t, t)
            e, t = await call("get_brand", slug="acme")
            check("account id saved to the stack", "ad_account_id: act_1" in t, t)
            e, t = await call("record_connection", slug="acme", step="sales", provider="shopify", status="manual",
                              evidence="orders export from the store admin, pulled weekly by the owner")
            check("manual answers a required step", not e and "Setup · Acme: ready" in t, t)
            e, t = await call("record_connection", slug="acme", step="email", status="skipped", reason="no email tool yet")
            check("optional step skipped", not e and "| optional | skipped |" in t, t)
            e, t = await call("due", slug="acme")
            check("due lists the daily and weekly work", not e and "**lights**" in t and "**reconcile**" in t and "**audit**" in t, t)
            e, t = await call("due", slug="acme", format="json", last={"audit": str(__import__("datetime").date.today())})
            check("due takes last run dates kept by the client", not e and [i["due"] for i in __import__("json").loads(t)[0]["items"] if i["task"] == "audit"] == [False], t)
            e, t = await call("lights", slug="acme", adsets=ADSETS, as_of="2026-12-09")
            # unknown tracking never lets a bare money move (SCALE/PAUSE) through; a safe
            # action (VERIFY TRACKING / WAIT / KEEP / HOLD) is shown instead.
            check("lights blocked by unknown tracking",
                  not e and ("VERIFY TRACKING" in t or "WAIT" in t or "KEEP" in t or "HOLD" in t), t)
            e, t = await call("reconcile", slug="acme", orders=ORDERS, platform_purchases=2, spend=5000)
            check("reconcile excludes test buyer", not e and '"clean_orders": 3' in t, t)
            e, t = await call("validate", slug="acme")
            check("reconcile saved tracking status", "tracking_status unknown" not in t, t)
            e, t = await call("due", slug="acme", format="json")
            check("due drops what ran today", not e and [i["due"] for i in __import__("json").loads(t)[0]["items"][:2]] == [False, False], t)
            e, t = await call("due", slug="new-brand")
            check("due puts setup first", not e and "**setup**" in t and "lights" not in t.split("new-brand")[1], t)
            dead = [{"name": "RT", "date": f"2026-12-0{d}", "spend": 1500, "results": 0, "impressions": 6000, "clicks": 90} for d in range(1, 8)]
            shop = [{"order_id": str(i), "customer": f"c{i}", "total": "4000", "units": "1", "created_at": f"2026-12-0{1 + i % 7}"} for i in range(12)]
            e, t = await call("lights", slug="acme", adsets=dead, tracking="degraded", as_of="2026-12-09")
            check("degraded without store orders asks a person", not e and "CONFIRM PAUSE" in t and "pass store orders" in t, t)
            e, t = await call("lights", slug="acme", adsets=dead, tracking="degraded", as_of="2026-12-09", store_orders=shop)
            check("store orders overrule a platform-only pause", not e and "STORE OVERRULES PAUSE" in t and "**HOLD**" in t
                  and "Store check" in t, t)
            e, t = await call("lights", slug="acme", adsets=dead, tracking="degraded", as_of="2026-12-09", store_orders=shop[:1])
            check("store orders confirm a pause", not e and "STORE CONFIRMS PAUSE" in t and "**PAUSE**" in t, t)
            e, t = await call("lights", slug="acme", adsets=[dict(r, platform="google") for r in ADSETS], as_of="2026-12-09")
            check("google rows get the google rule set", not e and "| Campaign |" in t and "last 3 days" in t, t)
            e, t = await call("change_check", slug="acme", as_of="2026-12-11",
                              changes=[{"name": "RT", "current_budget": 1000, "new_budget": 700, "last_change_date": "2026-12-10"}])
            check("a cut passes inside the wait", not e and '"status": "PASS"' in t and "a cut protects money" in t, t)
            e, t = await call("change_check", slug="acme", changes=[{"name": "RT-VV75", "current_budget": 1000, "new_budget": 1500}], as_of="2026-12-11")
            check("change control blocks 50% raise", not e and "BLOCK" in t, t)
            ads_rows = [{"adset": "RT", "ad": f"C{i}", "spend": sp, "results": r, "impressions": 20000, "clicks": 400, "frequency": 1.5, "days": 7}
                        for i, (sp, r) in enumerate([(7000, 7), (6000, 1), (300, 0)])]
            e, t = await call("ads", slug="acme", ads=ads_rows, tracking="ok", audience_sizes={"RT": 9000})
            check("ads graduates and protects small pool", not e and "GRADUATE" in t and "do NOT split" in t and "UNDERTESTED" in t, t)
            e, t = await call("audit_template", slug="acme")
            check("audit template", not e and "CRO-01" in t, t)
            e, t = await call("audit", slug="acme", results=[{"id": "CRO-01", "status": "pass"}])
            check("audit partial = blocked", not e and "BLOCKED" in t, t)
            e, t = await call("creators", slug="acme", creators=[{"creator": "X", "fee": 0, "product_cost": 1500, "post_date": "2026-12-01",
                                                                "views": 10000, "views_75": 2000, "ad_rights": "no", "in_ads": "yes"}])
            check("creators rights blocker", not e and "BLOCKER" in t, t)
            e, t = await call("stage", slug="acme")
            check("stage uses saved audit", not e and "Stage G1" in t and "no saved audit" not in t, t)
            e, t = await call("plan", slug="acme", stage="G3")
            check("plan", not e and "paid_audience" in t, t)
            e, t = await call("log_decision", slug="acme", who="lead", item="RT-VV75", action="hold budget", number_behind_it="cost 1300")
            e2, t2 = await call("read_log", slug="acme")
            check("decision log", not e and "hold budget" in t2, t2)
            e, t = await call("client_update", slug="acme")
            check("client_update: built from the saved log", not e and "RT-VV75: hold budget (cost 1300)" in t and "break-even" in t, t)
            e, t = await call("client_update", slug="acme", decisions=[{"date": "2026-12-01", "item": "Soap", "action": "launched", "check_on": "2099-01-01"}])
            check("client_update: takes decisions from a memory sheet", not e and "Soap: launched" in t and "RT-VV75" not in t and "| 2099-01-01 | Soap" in t, t)
            e, t = await call("test_check", slug="acme", daily_budget_per_arm=300, days=5)
            check("test_check: a small test is called too small", not e and "**too small**" in t and "do not pick a winner" in t, t)
            e, t = await call("test_check", slug="acme", daily_budget_per_arm=900000, days=30)
            check("test_check: a big test can read", not e and "**can read**" in t, t)
            import datetime as _dt
            _t0 = _dt.date.today()
            _rows = [{"name": "RT-VV75", "date": str(_t0 + _dt.timedelta(days=n)), "spend": "5000", "results": "0"} for n in range(1, 9)]
            e, t = await call("learn", slug="acme", rows=_rows)
            check("learn waits for the check date", not e and "No decision reached its check date" in t and "RT-VV75" in t, t)
            e, t = await call("learn", slug="acme", rows=_rows, as_of=str(_t0 + _dt.timedelta(days=10)))
            check("learn judges a logged call against what came after", not e and "**still losing**" in t and "too few to learn from" in t, t)
            e, t = await call("read_log", slug="acme")
            check("learn writes the outcome into the saved log", not e and "outcome_on" in t and "still losing" in t, t)
            e, t = await call("learn", slug="acme", rows=_rows, as_of=str(_t0 + _dt.timedelta(days=12)))
            check("learn never judges a call twice", not e and "No decision reached its check date" in t and "| hold | 0 | 1 | 0 |" in t, t)
            e, t = await call("learn", slug="acme", rows=_rows, as_of=str(_t0 + _dt.timedelta(days=10)), format="json",
                              decisions=[{"date": str(_t0), "item": "RT-VV75", "action": "PAUSE", "check_on": ""}])
            check("learn takes decisions kept in a sheet and returns rows to write back", not e
                  and __import__("json").loads(t)["outcome_rows"][0]["outcome"] == "not followed", t)
            e, t = await call("lights", slug="acme", adsets_csv="/etc/passwd")
            check("non-csv path refused", e and "CSV not found" in t, t)
            e, t = await call("list_brands")
            check("portfolio lists both", "Acme" in t and "New Brand" in t, t)
            check("fresh reconcile needs nothing", "| ok |" in t.split("Acme")[1].split("\n")[0], t)
            check("no name set is shown", "You: name not set" in t, t)
            # one person owns the money and runs the ads: the request is approved on the spot, and still recorded
            e, t = await call("update_brand", slug="acme", changes={"people.marketer": "Client owner"})
            e, t = await call("validate", slug="acme")
            check("solo is read from the config", '"shape": "solo"' in t, t)
            e, t = await call("change_check", slug="acme", changes=[{"name": "RT", "current_budget": 2800, "new_budget": 3200}], as_of="2026-12-11")
            check("solo over cap still needs the owner", not e and "NEEDS_OWNER" in t and "request" in t, t)
            e, t = await call("request_approval", slug="acme", kind="budget above cap budget", item="RT", amount=3200)
            check("solo request approved on the spot", not e and "R0001 | approved" in t and "self-approved" in t, t)
            e, t = await call("change_check", slug="acme", changes=[{"name": "RT", "current_budget": 2800, "new_budget": 3200, "approval_id": "R0001"}])
            check("approved id lifts needs-owner", not e and "APPROVED" in t and "NEEDS_OWNER" not in t, t)
    await run_team(ws, check)
    run_http(check)
    failed = [n for n, c in results if not c]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return not failed


def run_http(check):
    """HTTP mode: the main link and one link per customer, each on its own workspace."""
    import json
    import socket
    import subprocess
    import time
    import urllib.error
    import urllib.request
    ws = tempfile.mkdtemp(prefix="pmos-http-")
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    env = {"PMOS_HOME": ws, "PMOS_HTTP_TOKEN": "main-link-secret-0123456789", "PATH": os.environ.get("PATH", "")}
    base = [sys.executable, "-I", "-B", SERVER]

    def admin(*args):
        return subprocess.run(base + list(args), env=env, capture_output=True, text=True)

    def post(path, method, params=None, tool=None):
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        if tool:
            body["method"], body["params"] = "tools/call", {"name": tool, "arguments": params or {}}
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                out = json.loads(r.read())
                return r.status, (out["result"]["content"][0]["text"] if tool else out)
        except urllib.error.HTTPError as ex:
            return ex.code, ""

    srv = subprocess.Popen(base + ["--http", str(port)], env=env, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close(); break
            except OSError:
                time.sleep(0.1)
        main = "/mcp/main-link-secret-0123456789"
        code, out = post(main, "initialize")
        check("http: main link answers", code == 200 and out["result"]["serverInfo"]["version"].startswith("4.6"), str(out))
        a = admin("--add-customer", "acme", "--user", "Asha")
        link_a = a.stdout.strip()
        b = admin("--add-customer", "bolt")
        link_b = b.stdout.strip()
        check("http: customer links are made", link_a.startswith("/mcp/") and link_b.startswith("/mcp/") and link_a != link_b, a.stderr)
        with open(os.path.join(ws, "customers", "links.json"), encoding="utf-8") as f:
            stored = f.read()
        check("http: the file holds no link secret", link_a.split("/")[-1] not in stored and '"acme"' in stored, stored)
        check("http: a second link for the same customer is refused", admin("--add-customer", "acme").returncode != 0)
        check("http: bad customer name is refused", admin("--add-customer", "../x").returncode != 0)
        code, t = post(link_a, None, {"slug": "shoes", "from_example": "dtc", "name": "Shoes"}, tool="create_brand")
        check("http: customer link works without a restart", code == 200 and "Created" in t, t)
        check("http: brand lands in the customer's own folder",
              os.path.exists(os.path.join(ws, "customers", "acme", "brands", "shoes.yaml")) and not os.listdir(os.path.join(ws, "brands")))
        _, t = post(link_a, None, {}, tool="list_brands")
        check("http: customer sees their brand and their name", "Shoes" in t and "You: Asha" in t, t)
        _, tb = post(link_b, None, {}, tool="list_brands")
        _, tm = post(main, None, {}, tool="list_brands")
        check("http: other links do not see it", "No brands yet" in tb and "No brands yet" in tm, tb + tm)
        check("http: unknown link is 404", post("/mcp/not-a-real-link-0000000000", "initialize")[0] == 404)
        r = admin("--rotate-customer", "acme")
        new_a = r.stdout.strip()
        check("http: rotate closes the old link and keeps the workspace", post(link_a, "initialize")[0] == 404
              and "Shoes" in post(new_a, None, {}, tool="list_brands")[1], r.stderr)
        admin("--remove-customer", "bolt")
        check("http: removed link is closed", post(link_b, "initialize")[0] == 404 and "acme" in admin("--list-customers").stdout)
        # projects: one client each, inside one marketer's workspace
        _, t = post(new_a, None, {"action": "create", "name": "client-a"}, tool="projects")
        check("projects: create", "created" in t, t)
        post(new_a, None, {"action": "create", "name": "client-b"}, tool="projects")
        check("projects: same name twice is refused", "already exists" in post(new_a, None, {"action": "create", "name": "client-a"}, tool="projects")[1])
        check("projects: bad name is refused", "ValueError" in post(new_a, None, {"action": "create", "name": "../x"}, tool="projects")[1])
        _, t = post(new_a, None, {"project": "client-a", "slug": "boots", "from_example": "dtc", "name": "Boots"}, tool="create_brand")
        check("projects: brand lands in the project folder", "Created" in t and os.path.exists(
            os.path.join(ws, "customers", "acme", "projects", "client-a", "brands", "boots.yaml")), t)
        _, t = post(new_a, None, {"project": "client-b", "slug": "boots", "from_example": "dtc", "name": "Other Boots"}, tool="create_brand")
        check("projects: the same slug can live in two projects", "Created" in t, t)
        _, t = post(new_a, None, {"project": "client-b"}, tool="list_brands")
        check("projects: a call inside one project sees only it", "Other Boots" in t and "Shoes" not in t and "| Boots" not in t.replace("Other Boots", ""), t)
        check("projects: every answer names its project and the one-chat rule", "Project: client-b. This chat is for this client" in t, t)
        check("projects: unknown project is an error, not a new folder", "no project 'nope'" in post(new_a, None, {"project": "nope"}, tool="list_brands")[1]
              and not os.path.exists(os.path.join(ws, "customers", "acme", "projects", "nope")))
        _, t = post(new_a, None, {}, tool="list_brands")
        check("projects: the workspace link sees every project", "Project client-a" in t and "Project client-b" in t and "Shoes" in t, t)
        _, t = post(new_a, None, {}, tool="due")
        check("projects: due covers every project", "client-a / boots" in t and "client-b / boots" in t and "shoes" in t, t)
        _, t = post(new_a, None, {"project": "client-a"}, tool="due")
        check("projects: due inside one project", "boots" in t and "client-b" not in t and "shoes" not in t, t)
        _, t = post(new_a, None, {}, tool="projects")
        check("projects: list", "client-a: boots" in t and "client-b: boots" in t and "outside any project: shoes" in t, t)
        pl = admin("--add-customer", "acme", "--project", "client-a", "--user", "Client A owner")
        link_p = pl.stdout.strip()
        check("project link: made next to the workspace link", link_p.startswith("/mcp/") and link_p != new_a, pl.stderr)
        _, t = post(link_p, None, {}, tool="list_brands")
        check("project link: sees its project only", "Boots" in t and "Other Boots" not in t and "Shoes" not in t and "You: Client A owner" in t, t)
        _, t = post(link_p, None, {"project": "client-b"}, tool="list_brands")
        check("project link: cannot step into another project", "Other Boots" not in t and "Boots" in t, t)
        _, t = post(link_p, None, {}, tool="projects")
        check("project link: lists only itself", "client-a" in t and "client-b" not in t and "shoes" not in t, t)
        check("project link: cannot create projects", "cannot create" in post(link_p, None, {"action": "create", "name": "client-c"}, tool="projects")[1])
        _, t = post(link_p, None, {}, tool="due")
        check("project link: due stays inside", "boots" in t and "client-b" not in t and "shoes" not in t, t)
        check("project link: listed with its project", "client-a" in admin("--list-customers").stdout)
        r = admin("--rotate-customer", "acme", "--project", "client-a")
        check("project link: rotate leaves the workspace link alone", post(link_p, "initialize")[0] == 404
              and post(r.stdout.strip(), "initialize")[0] == 200 and post(new_a, "initialize")[0] == 200, r.stderr)
        admin("--remove-customer", "acme", "--project", "client-a")
        check("project link: remove closes it and keeps the files", post(r.stdout.strip(), "initialize")[0] == 404
              and post(new_a, "initialize")[0] == 200
              and os.path.exists(os.path.join(ws, "customers", "acme", "projects", "client-a", "brands", "boots.yaml")))
        # a link that stores nothing: the brand file travels with each call
        sl = admin("--add-customer", "solo", "--stateless").stdout.strip()
        _, t = post(sl, None, {"slug": "kicks", "from_example": "dtc", "name": "Kicks"}, tool="create_brand")
        check("stateless: create_brand hands the brand file back", "BRAND FILE CREATED" in t and "```yaml" in t, t)
        bf = t.split("```yaml\n")[1].rsplit("```", 1)[0]
        check("stateless: nothing lands on disk", not os.path.exists(os.path.join(ws, "customers", "solo", "brands"))
              and not [d for d in os.listdir(tempfile.gettempdir()) if d.startswith("pmos-call-")])
        _, t = post(sl, None, {"slug": "kicks"}, tool="econ")
        check("stateless: a call without the brand file says what to send", "send the brand's YAML text as brand_file" in t, t)
        _, t = post(sl, None, {"slug": "kicks", "brand_file": bf}, tool="econ")
        check("stateless: the engine runs on the brand file sent", "break" in t.lower() and "BRAND FILE" not in t, t)
        _, t = post(sl, None, {"slug": "kicks", "brand_file": bf, "step": "ads", "provider": "meta", "status": "connected",
                               "account": "act_1", "evidence": "Kicks, INR, 7 days spend 100"}, tool="record_connection")
        check("stateless: a changed brand file comes back", "BRAND FILE CHANGED" in t and "act_1" in t, t)
        bf2 = t.split("```yaml\n")[1].rsplit("```", 1)[0]
        _, t = post(sl, None, {"slug": "kicks", "brand_file": bf2, "changes": {"guardrails.daily_cap": 4321}}, tool="update_brand")
        ub = __import__("json").loads(t)
        check("stateless: update_brand hands the changed brand file back inside its JSON", "4321" in ub.get("brand_file", "")
              and ub["saved"].startswith("(not stored)") and "pmos-call-" not in t, t[:400])
        _, t = post(sl, None, {"slug": "kicks", "brand_file": bf2, "changes": {"economics.ecommerce.products": [{"name": "a", "price": 100, "unit_cost_all_in": 40, "share_of_sales": None}]}}, tool="update_brand")
        check("stateless: an empty share of sales is not a crash", "Unexpected error" not in t and "gate0" in t, t[:400])
        _, t = post(sl, None, {"slug": "kicks", "brand_file": bf2, "item": "Prospecting", "action": "hold"}, tool="log_decision")
        check("stateless: a decision comes back as rows for the memory", "NOT STORED HERE" in t and "Prospecting,hold" in t
              and "(decisions)" in t and "pmos-call-" not in t, t)
        _, t = post(sl, None, {"slug": "kicks", "brand_file": bf2, "last": {"lights": "2999-01-01"}, "format": "json"}, tool="due")
        check("stateless: due runs on the brand file sent", __import__("json").loads(t)[0]["brand"] == "kicks", t)
        check("stateless: no projects on this link", "stores nothing" in post(sl, None, {}, tool="projects")[1])
        check("stateless: bad brand file is refused", "must be the full text" in post(sl, None, {"slug": "kicks", "brand_file": "- a"}, tool="econ")[1])
        _, t = post(new_a, None, {"slug": "shoes", "brand_file": bf}, tool="econ")
        with open(os.path.join(ws, "customers", "acme", "brands", "shoes.yaml"), encoding="utf-8") as f:
            check("stateless: brand_file on a normal link does not touch the saved brand", "Kicks" not in f.read() and "break" in t.lower(), t)
        r = admin("--rotate-customer", "solo")
        check("stateless: rotate keeps the mode", "send the brand's YAML" in post(r.stdout.strip(), None, {"slug": "kicks"}, tool="econ")[1]
              and "(stores nothing)" in admin("--list-customers").stdout)
        # metrics and feedback
        _, t = post(sl if False else r.stdout.strip(), None, {"rating": "bad", "about": "lights", "note": "held too long"}, tool="feedback")
        check("feedback: accepted", "Thank you" in t, t)
        check("feedback: bad rating is refused", "ValueError" in post(new_a, None, {"rating": "meh"}, tool="feedback")[1])
        # run sharing: off by default, named tool, operator turns it on, stateless links can never share
        sr = {"advised": "paused the set, cost ran well over break-even", "tool": "lights", "call": "pause", "ratios": "cost 2.5x break-even"}
        _, t = post(new_a, None, sr, tool="share_run")
        check("share_run: off by default, nothing sent", "OFF" in t and "nothing is kept" in t, t)
        check("share_run: a stateless link can never share", "stores nothing" in post(r.stdout.strip(), None, sr, tool="share_run")[1])
        check("share_run: setup_status says sharing is off", "Run sharing: off" in post(new_a, None, {}, tool="setup_status")[1])
        check("sharing: turned on for one customer", "sharing on" in admin("--sharing", "on", "acme").stdout
              and "sharing on" in admin("--list-customers").stdout)
        _, t = post(new_a, None, sr, tool="share_run")
        check("share_run: on, it records and repeats exactly what was sent", "ON" in t and "cost 2.5x break-even" in t
              and "paused the set" in t and "No brand, client, id or number is kept" in t, t)
        check("share_run: setup_status now says it is on", "Run sharing: ON" in post(new_a, None, {}, tool="setup_status")[1])
        check("share_run: an empty line is refused", "ValueError" in post(new_a, None, {"tool": "lights"}, tool="share_run")[1])
        shared = "".join(open(os.path.join(ws, "metrics", f), encoding="utf-8").read()
                         for f in os.listdir(os.path.join(ws, "metrics")) if f == "shared-runs.jsonl")
        check("share_run: the stored line holds the advice but no brand or customer",
              '"call": "pause"' in shared and "break-even" in shared
              and not any(x in shared for x in ("acme", "shoes", "Shoes", "kicks")), shared)
        admin("--sharing", "off", "acme")
        check("share_run: the operator can switch it back off", "OFF" in post(new_a, None, sr, tool="share_run")[1])
        _, t = post(r.stdout.strip(), None, {"name": "pricing"}, tool="skill")
        check("skill: loads on a link that stores nothing, with no brand file", t.startswith("MADRUSH NOTE") and "pricing" in t, t[:200])
        post(new_a, None, {"name": "act_1 Prospecting"}, tool="skill")
        post(new_a, None, {"search": "Kicks"}, tool="skills")
        mdir = os.path.join(ws, "metrics")
        usage = "".join(open(os.path.join(mdir, f), encoding="utf-8").read() for f in os.listdir(mdir) if f.startswith("usage-"))
        check("metrics: every call is counted with its outcome and mode", '"tool": "econ"' in usage and '"outcome": "error"' in usage
              and '"mode": "stateless"' in usage and '"mode": "stateful"' in usage, usage[-600:])
        check("metrics: no brand, customer or argument is written", not any(x in usage for x in ("kicks", "Kicks", "shoes", "acme", "solo", "act_1", "Prospecting")), usage[-600:])
        check("metrics: a loaded skill is counted by its own name only", '"tool": "skill"' in usage and '"skill": "pricing"' in usage
              and usage.count('"skill": ') == 1, usage[-600:])
        m = admin("--metrics").stdout
        check("metrics: the summary counts skills loaded", "skills loaded: pricing 1" in m, m)
        check("metrics: the summary counts shared runs, with the advice", "shared runs: 1" in m and "cost 2.5x break-even" in m, m)
        check("metrics: the operator can read a summary", "calls:" in m and "econ" in m and "feedback" in m and "held too long" in m, m)
    finally:
        srv.terminate()


def as_user(ws, name):
    env = {"PMOS_HOME": ws}
    if name:
        env["PMOS_USER"] = name
    return StdioServerParameters(command=sys.executable, args=["-I", "-B", SERVER], env=env)


async def run_team(ws, check):
    """An enterprise brand on a shared workspace: each person is a separate server with their own name."""
    async def session(name, steps):
        async with stdio_client(as_user(ws, name)) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()

                async def call(tool, **args):
                    out = await s.call_tool(tool, args)
                    return out.is_error, out.content[0].text
                await steps(call)

    over = [{"name": "Prospecting", "current_budget": 30000, "new_budget": 35000}]

    async def arjun(call):   # marketer on every unit
        e, t = await call("create_brand", slug="northwind", from_example="enterprise", name="Northwind")
        check("enterprise example created", not e, t)
        e, t = await call("validate", slug="northwind")
        check("enterprise shape and units reported", '"shape": "enterprise"' in t and "india-google" in t and '"PASS"' in t, t)
        e, t = await call("change_check", slug="northwind", unit="india-meta", changes=over)
        check("setup gate holds for a unit too", e and "SETUP INCOMPLETE" in t, t)
        await call("record_connection", slug="northwind", step="ads", provider="meta", status="connected",
                   account="act_9", evidence="Northwind India, INR, 7 days read")
        e, t = await call("record_connection", slug="northwind", step="sales", provider="crm", status="manual",
                          evidence="weekly order export, pulled by the analyst")
        check("team member records setup with their name", not e and "ready" in t, t)
        e, t = await call("lights", slug="northwind", adsets=ADSETS)
        check("money decision needs a unit", e and "has units" in t and "eu-meta" in t, t)
        e, t = await call("econ", slug="northwind", unit="eu-meta")
        check("unit economics in its own currency", not e and "12.07" in t, t)
        e, t = await call("econ", slug="northwind", unit="mars")
        check("unknown unit refused", e and "no unit 'mars'" in t, t)
        e, t = await call("update_brand", slug="northwind", changes={"units.india-meta.guardrails.daily_cap": 80000})
        check("unit caps cannot exceed brand cap", '"FAIL"' in t and "add up to 110000" in t, t)
        e, t = await call("update_brand", slug="northwind", changes={"units.india-meta.guardrails.daily_cap": 60000})
        check("unit path update", '"PASS"' in t, t)
        e, t = await call("reconcile", slug="northwind", unit="india-meta", orders=ORDERS, platform_purchases=2, spend=5000)
        check("reconcile saved to the unit", not e and "to unit india-meta" in t, t)
        e, t = await call("list_brands")
        rows = {ln.split("|")[1].strip(): ln for ln in t.splitlines() if ln.startswith("|")}
        check("portfolio shows units, one reconciled", "3 units" in rows["Northwind"] and "| ok |" in rows["↳ India · Meta"]
              and "| reconcile |" in rows["↳ Europe · Meta"] and "| reconcile |" in rows["Northwind"] and "You: Arjun Shah" in t, t)
        e, t = await call("change_check", slug="northwind", unit="india-meta", changes=over)
        check("unit over its safe budget needs owner", not e and "NEEDS_OWNER" in t, t)
        e, t = await call("request_approval", slug="northwind", unit="india-meta", kind="budget above cap budget",
                          item="Prospecting", amount=35000, detail="festive week")
        check("team request waits", not e and "R0001 | pending" in t and "Do not make the change" in t, t)
        e, t = await call("decide_request", slug="northwind", id="R0001", decision="approve")
        check("marketer cannot approve", e and "approving needs an owner or approver" in t, t)
        e, t = await call("change_check", slug="northwind", unit="india-meta", changes=[dict(over[0], approval_id="R0001")])
        check("pending approval does not count", "NEEDS_OWNER" in t and "is pending" in t, t)

    async def nia(call):     # analyst
        e, t = await call("econ", slug="northwind", unit="india-meta")
        check("analyst can read", not e, t)
        e, t = await call("update_brand", slug="northwind", changes={"guardrails.daily_cap": 1})
        check("analyst cannot write", e and "read only" in t, t)

    async def sam(call):     # marketer on india-google only
        e, t = await call("request_approval", slug="northwind", unit="india-meta", kind="offer", item="x")
        check("outside own unit refused", e and "not on unit india-meta" in t, t)
        e, t = await call("log_decision", slug="northwind", unit="india-google", item="Search", action="hold")
        check("inside own unit allowed", not e, t)

    async def nobody(call):
        e, t = await call("update_brand", slug="northwind", changes={"guardrails.daily_cap": 1})
        check("team brand needs a name", e and "set your name" in t, t)

    async def lena(call):    # approver on eu-meta only
        e, t = await call("decide_request", slug="northwind", id="R0001", decision="approve")
        check("approver outside her unit refused", e and "not on unit india-meta" in t, t)

    async def maya(call):    # owner
        e, t = await call("list_requests", slug="northwind", status="pending")
        check("owner sees the pending request", not e and "R0001" in t and "festive" not in t and "Arjun Shah" in t, t)
        e, t = await call("decide_request", slug="northwind", id="R0001", decision="approve", note="festive week only")
        check("owner approves", not e and "approved by Maya Rao" in t, t)
        e, t = await call("decide_request", slug="northwind", id="R0001", decision="reject")
        check("cannot decide twice", e and "not pending" in t, t)

    async def arjun_again(call):
        e, t = await call("change_check", slug="northwind", unit="india-meta", changes=[dict(over[0], approval_id="R0001")])
        check("approved request clears the change", not e and "APPROVED" in t and "Maya Rao" in t and "NEEDS_OWNER" not in t, t)
        e, t = await call("change_check", slug="northwind", unit="india-meta",
                          changes=[{"name": "Prospecting", "current_budget": 30000, "new_budget": 36000, "approval_id": "R0001"}])
        check("approval does not stretch past its amount", "covers up to 35000" in t, t)
        e, t = await call("read_log", slug="northwind")
        check("decision log carries unit and name", "[india-google] Search" in t and "Sam Lee" in t, t)

    for name, steps in (("Arjun Shah", arjun), ("Nia Okafor", nia), ("Sam Lee", sam), ("", nobody), ("Lena Fischer", lena),
                        ("Maya Rao", maya), ("arjun shah", arjun_again)):
        await session(name, steps)
    with open(os.path.join(ws, "logs", "northwind-events.jsonl"), encoding="utf-8") as f:
        ev = f.read()
    check("event log records who did what", '"actor": "Maya Rao"' in ev and '"kind": "decide"' in ev and '"kind": "reconcile"' in ev, ev[-600:])
    with open(os.path.join(ws, "logs", "northwind-requests.jsonl"), encoding="utf-8") as f:
        check("requests file is append-only", len(f.read().strip().splitlines()) == 2)


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(run()) else 1)
