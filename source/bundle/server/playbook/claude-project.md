# One Claude project per brand

This is the way to run Performance Marketing OS with nothing of the brand's stored on a server. It suits a marketer whose own logins reach every client's ad account and store.

## The two layers

| | Layer 1: skill + connectors | Layer 2: skill + connectors + backend |
|---|---|---|
| What runs the rules | The Performance Marketing OS link in "stores nothing" mode, or `scripts/pmos.py` in Claude's sandbox | The Performance Marketing OS server or extension |
| Where the brand file lives | In the Claude project's files | In the workspace on the server or computer |
| Who reads ads and store | Claude's own connectors | Claude's own connectors |
| Memory between chats | Only what is in the project's files | Kept by the backend |
| To maintain | Nothing | A server, links, backups |

Both layers use the same engine and the same rules. A brand can start on layer 1 and move to layer 2 later with the same brand file.

Which one are you on:

- Tools named `lights`, `econ` and so on are available, and a call without `brand_file` answers "this link stores nothing": layer 1 through the link. Send the brand file's YAML text as `brand_file` on every call, with `slug`. Use the tools where this page says "script command". Save whatever an answer hands back: a changed brand file, rows for the memory, approvals text.
- Those tools are available and work without `brand_file`: layer 2. Use them and ignore this page.
- No such tools: layer 1 through the script, as below.

## Layer 1 setup, once per brand

1. The user makes a Claude project named after the brand and adds this skill.
2. In a chat in that project, run setup from `references/setup.md` with the script commands. Read the ad account and the store back through the connectors, read only.
3. Write `brands/<slug>.yaml` in the working folder. Fill `stack.ads` and `stack.store` with the account id and the store handle that were read back.
4. When `validate` passes, give the user the brand file and ask them to add it to the project's files. This is the only step where the user moves a file.

## Every chat

1. Copy the brand file from the project's files to `brands/<slug>.yaml` in the working folder. No brand file in the project means setup is not done.
2. Check the sources before reading any number (next section).
3. Pull rows through the connectors, save them as CSV, run the script command.
4. If the brand file changed in this chat, give the user the new file and ask them to replace the one in the project. Say plainly that the change is lost otherwise.

## Check the sources first

One project is one brand. Before reading orders or ad rows:

- Read the active store with the store connector. Its handle must match `stack.store` in the brand file. If it does not, switch the connector to the right store. If you cannot, stop and say which store is active and which one the brand expects.
- Use only the ad account id saved in `stack.ads`. Never pick an account by name.
- If the user asks about a different brand, do not run it here. Ask them to open that brand's project.

## What layer 1 cannot remember

Nothing is kept between chats unless it is written somewhere Claude can read again. Connect a memory store at setup: a sheet, a database or a doc that Claude can write to through a connector the user already has. `memory.md` says what goes in it and when.

| Feature | With a memory store | With none |
|---|---|---|
| Decision log | Claude appends and reads it | Give the user the rows as a file to keep in the project |
| Wait between budget changes | From the last change in the log | From the ad account's own activity history |
| What is due | `due` with the last run dates from the store | Follow `rhythm.md` by the calendar |
| Tracking status | The last reconcile row, valid 7 days | Reconcile again |
| Lessons from past decisions | `learn` weekly, lessons kept and read each chat | Not available |
| All brands in one view | One chat can read every brand's store | Not available |
| Approval by a second person | A row the owner fills in. Anyone with access can edit it, so it is a record, not a lock. | The owner approves in the chat |

When a team needs approvals that cannot be edited afterwards, or a history of every brand file change, move to layer 2.
