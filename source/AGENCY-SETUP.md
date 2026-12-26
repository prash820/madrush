# Performance Marketing OS: agency setup

Two files:
- `perf-marketing-os.mcpb`: the extension. Runs on your computer and does every calculation and check. Your client data stays in one folder on your machine.
- `perf-marketing-os.skill`: the method. Tells Claude how to run the system: gates, growth ladder, routines, reports.

The extension is what makes it run locally. The skill helps Claude use it well. Install both.

## 1. Before you start
- **Claude desktop app** on Mac or Windows.
- **Python 3.8 or newer.** No packages to install.
  - Mac: open Terminal and run `python3 --version`. If you're asked to install the command line developer tools, accept. Or install Python from python.org.
  - Windows: install Python from python.org and tick "Add python.exe to PATH" during setup. Check with `python --version` in Command Prompt.

## 2. Install the extension
1. Open the Claude desktop app.
2. Double-click `perf-marketing-os.mcpb`, or drag it into the app's Extensions settings. Install it.
3. Choose a **workspace folder**, for example `Documents/PerformanceMarketingOS`. Every client's files live here:
   - `brands/<client>.yaml`: one config file per client. Earlier versions are kept in `brands/.history/`.
   - `data/<client>/`: saved exports, the latest audit and the creator tracker.
   - `logs/<client>-decisions.csv`: the decision log.
4. Back this folder up. It is the agency's record.
5. Enter **your name**. It is written on every change, request and approval. A solo founder can leave it empty.

### Working as a team
Choose a shared folder as the workspace (Google Drive, Dropbox, OneDrive or SharePoint). Every person installs the extension, points it at the same folder and enters their own name. Who can open a client's files is decided by the shared folder's permissions, not by this tool.

## 3. Add the skill
Upload `perf-marketing-os.skill` in the Claude app's skills settings, if your organization allows custom skills. Without it, the extension still works: it carries its own short instructions and the full playbook.

## 4. Connect your data sources
Connect the connectors your clients use, such as Meta Ads and Shopify. Claude pulls the numbers and passes them to the extension. The extension never connects to the internet itself.

## 5. First client
Ask Claude:

> Onboard a new client, Acme Footwear, with Performance Marketing OS.

Or pick the `onboard_brand` prompt from the extension. Claude will ask who runs the account, the capital tier and the real numbers. It then creates the brand file, checks it, runs the hygiene audit, and places the brand on the growth ladder with a budget plan and a 14-day plan.

To study the system first, ask Claude to create a brand from the fictional example: `create_brand` with `from_example: dtc`, `leadgen` or `enterprise`.

### One system, three sizes
You do not choose a mode. The client file decides:
- **Solo founder:** one person is owner and marketer. Requests are approved on the spot and recorded.
- **Agency client:** the owner and the marketer are different people. Owner-only actions wait for the owner.
- **Enterprise client:** the brand is split into units (markets, product lines, channels) with their own caps and numbers, and a named team with roles. Requests wait for an owner or an approver of that unit.

A client grows from one to the next by adding lines to its file.

## 6. Daily, weekly, monthly
- **Daily:** "Daily check for acme." Spend against the cap, scale or pause per ad set, creatives inside ad sets, incidents.
- **Weekly:** "Weekly review for acme." Tracking check, creators and ad rights, hygiene, growth stage, client report.
- **Monthly:** refresh the economics, run the full audit, plan next month's budget.
- **Portfolio:** "Which clients need attention today?" lists every brand with what's blocking it.

## 7. Claude Code (optional)
Rename `perf-marketing-os.mcpb` to `.zip` and unzip it, then run:
```
claude mcp add pmos -e PMOS_HOME="$HOME/Documents/PerformanceMarketingOS" -- python3 /path/to/unzipped/server/main.py
```

## 8. Updating
Install the new `.mcpb` over the old one. The workspace folder is not touched.

## Ground rules the system enforces
- No client file, no work. A client file that fails its checks blocks every decision.
- The store or CRM counts sales. Ad platform numbers are a guide.
- No scaling or pausing on ad-platform data while tracking is broken or unchecked for 7 days.
- Budget changes go through change control: a raise above 20%, a second change within 72 hours, or going over the cap is blocked or sent to the client.
- Anything the client must approve goes through a request. The person who asked cannot approve it, and an approval covers one item, up to one amount, for 7 days.
- Ads that use a creator video without valid written rights are flagged to pause.
- Offers, prices, site publishes and budgets above the cap need the client's approval.
