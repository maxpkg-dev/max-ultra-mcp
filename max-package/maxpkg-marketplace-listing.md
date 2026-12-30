# Max Ultra MCP: maxpkg.dev listing

Paste-ready page texts for Max Ultra MCP 1.9.7, written on 2026-12-25 for the 1.9.0 beta and updated on 2026-12-29 for the stable release and on 2026-12-30 for 1.9.6 and 1.9.7. This file is the repository copy of the page text. It is not part of the MZP: `maxpkg-files.txt` does not list it.

These texts went live on maxpkg.dev on 2026-12-25, 2026-12-29 and 2026-12-30 with the owner's approval; "Applied on the live page" below says what was done. Every statement was checked against the 1.9.7 sources (`README.md`, `CHANGELOG.md`, `docs/V1.md`, `docs/MAXPKG.md`, `python/max_ultra`, `scripts`). The rules for these texts are in `skills/max-ultra-maxpkg-publishing/references/listing-content.md`.

## Package facts

The site reads these from the uploaded MZP. They are listed for checking, not for pasting.

| Field | Value |
| --- | --- |
| Name | Max Ultra MCP |
| Version | 1.9.7, stable, released 2026-12-30 |
| 3ds Max | 2022 through 2027 |
| License | Free |
| Developer | 3DGROUND |
| Category | Productivity, Diagnostics & Dev Tools (no change; still in the site's category list on 2026-12-25) |
| Homepage and GitHub | `https://github.com/maxpkg-dev/max-ultra-mcp` (no change) |
| Documentation | `https://github.com/maxpkg-dev/max-ultra-mcp#readme` (no change) |

## Release channels on the page

Since 2026-12-30 the page offers 1.9.7 as the latest stable release. It contains everything the 1.8.0 and 1.9.x betas introduced, so the texts below carry no beta marks.

## Short description

Paste into **Short Description** on the Metadata page. 213 characters.

```text
Let an AI agent such as Codex or Claude Code work in your open 3ds Max: it creates and edits objects, sorts layers, checks materials, captures the viewport and starts renders from requests in plain language. Free.
```

Every version upload replaces this field with the `description` of the package manifest. That value comes from `scripts/prepare-maxpkg.ps1`, which sets this same text. Change the two together, or the next upload brings the manifest text back to the page. The MaxPkg installer window shows the manifest text as well.

## Full description

Paste into **Full Description** on the Metadata page, replacing the whole field. 1040 words.

The section **Before you install** was on the page before this text. It is the notice the MaxPkg Review audit asked for; its wording was checked against the code and must stay as it is.

```markdown
Max Ultra MCP lets an AI agent work inside your open Autodesk 3ds Max. You ask in plain language, and the agent creates and edits objects, sorts layers, checks materials, captures the viewport to check its own work, and starts renders. For example, write "Create a one-meter cube and show me the viewport": the agent finds your open 3ds Max, creates the cube and sends back a screenshot. Write to the agent in its own app or in the chat built into the Max Ultra MCP panel.

## What you can do with it

- Create and edit objects: primitives, custom polygon meshes, moving, copying, renaming and selecting.
- Tidy a scene: sort objects into layers, merge or remove layers after a preview, and find objects with missing or broken materials.
- Build walls, door and window openings and a floor from a floor plan image with dimensions.
- Set a view or camera, capture the viewport, start a render and get the picture back.
- Run MaxScript and operate the windows of other scripts inside 3ds Max.
- Call other installed MaxPkg tools that publish an API.
- Check the selected model and pack it for a stock site with 3DGROUND Model Packer.

## What's new in version 1.9

- **Chat in the panel.** Talk to Claude Code, Codex or OpenCode without leaving 3ds Max. The agent's steps, pictures and answers appear right there.
- **Attach what you see.** One button adds a picture of the current viewport. Files and pictures can also be dropped or pasted into the chat.
- **Chat History.** Earlier chats are kept. Search them, rename them and continue where you stopped.
- **Message queue.** Write the next request while the agent is still working. You can edit a waiting message or send it at once.
- **Use Local Models.** OpenCode, T3 Code, Strata and Orca connect in one click, for models that run on your own computer.
- **Fewer tokens.** The AI client gets a short list of everyday tools and finds the others when it needs them.
- **Clean uninstall.** Removing the package also removes its autostart entry and its entries in the connected AI clients.
- **Material check fixed in 1.9.6.** The agent again finds objects without a material, empty Multi/Sub-Object slots and missing bitmap files.
- **Chat fixes in 1.9.7.** The chat works with older Codex versions, and when an agent is not signed in, a link in the message opens its sign-in.

## Before you install

If the Codex or Claude Code command-line tool is missing, AI Client Setup can install it for you: after you confirm, it downloads the vendor's own installer script and runs it in PowerShell (`https://chatgpt.com/codex/install.ps1` for Codex, `https://claude.ai/install.ps1` for Claude Code). The chat built into the panel runs Claude Code or Codex without asking you to approve each action: Claude Code works in its automatic permission mode with the Max Ultra MCP tools allowed in advance, and Codex reviews its own approval requests automatically. Save your scene before a large task, and use the agent's own app when you want to confirm every step.

## How to use it

1. Install Max Ultra MCP through MaxPkg and start it in 3ds Max. **AI Client Setup** opens by itself when no AI client is connected yet.
2. Click **Codex**, **Claude Code** or **Antigravity**, then **Connect to** that client. For a model on your own computer, click **Use Local Models** and connect **OpenCode**, **T3 Code**, **Strata** or **Orca**.
3. Restart or reconnect the AI client. Open the **Test prompt** tab, click **Copy**, and run the test in a new conversation. It only reads the scene.
4. Ask for what you need in your own words and check the result in the viewport. You can also write to the agent in the panel: switch **Log** to **Chat**.

## Features

- **AI Client Setup**: one-click connection for Codex (also ChatGPT Desktop in Codex mode), Claude Code and Antigravity, a read-only test prompt, and a **Manual setup** tab for other clients.
- **Use Local Models**: OpenCode and T3 Code with models that run on your computer through Ollama or LM Studio, Strata with its own models, and Orca, which runs other agents.
- **Chat in the panel** with Claude Code, Codex or OpenCode: file and viewport attachments, picture previews, voice typing, a message queue, chat history with search, copy buttons, a model picker, and the time and tokens of each reply.
- Works with several open copies of 3ds Max.
- Activity log of every operation, with search, filters and export.
- **Skills**: built-in workflows for floor plans, small houses, cameras, modeling, renderer settings, stock model packing, MaxPkg packaging and publishing; community skills with one-click install; import of your own.
- Seven color themes, panel opacity, **Hide Panel** and **Autostart with 3ds Max**.
- Automatic updates to new stable releases, with **Check Now** in **Settings**.

## Good to know

- ChatGPT Desktop reaches 3ds Max only in Codex mode, and the Claude desktop app only in a **Code > Local** session.
- A green **MCP Ready** status means the client is set up. Only the test prompt shows that the conversation is connected.
- The agent can change and delete things in your scene. Not every change can be undone.
- An operation that your renderer does not support is reported as unsupported.
- Scene information and screenshots that the agent asks for go to your AI client and may be sent to its provider. Max Ultra MCP does not upload the scene file by itself.
- Settings stay in your 3ds Max user scripts folder, and custom skills and the activity log in `%LOCALAPPDATA%\3DGROUND\MaxUltraMCP`. Updates keep them.
- Uninstalling through MaxPkg removes the package, its **Autostart with 3ds Max** entry and the Max Ultra MCP entry from Codex, Claude Code, Antigravity, T3 Code, OpenCode and Strata. Your custom skills stay.

## Requirements

- Windows and Autodesk 3ds Max 2022 through 2027.
- MaxPkg to install the package.
- One AI client with its own account or subscription: Codex, ChatGPT Desktop, Claude Code, Antigravity, or another client that supports local MCP servers. For local models: OpenCode or T3 Code with Ollama or LM Studio, or Strata.
- Internet access for cloud AI clients, community skills and update checks.
- Nothing else to install and no administrator rights: Node.js is included, and Python comes with 3ds Max.
- Free.
```

## Tags

Set on the Metadata page, five at most. The page had only `mcp` before.

```text
AI
mcp
automation
ChatGPT
Claude Code
```

`AI`, `mcp` and `automation` were already used in the catalog. `ChatGPT` and `Claude Code` are product names a visitor types in the search; the site had no such tag in any spelling, so both were created on 2026-12-25.

## FAQ

Eight visible items, in this order, on the FAQ page. Questions and answers are plain text. The note above each answer says how it differs from the page as it was before 2026-12-25, when it had 20 items.

Items 2, 3 and 4 were on the page before this text and carry the answers corrected after the MaxPkg Review audit. On 2026-12-29 items 2, 4, 5 and 7 lost their beta marks and got Strata, Orca and the cleanup on uninstall. Check any new wording against the code.

### 1. Which versions of 3ds Max are supported?

Question stays. New answer:

```text
Autodesk 3ds Max 2022 through 2027 on Windows. Start Max Ultra MCP once in every open 3ds Max that the AI agent should work in.
```

### 2. Which AI clients are supported?

Updated on 2026-12-29:

```text
AI Client Setup connects Codex (also used by ChatGPT Desktop in Codex mode), Claude Code and Antigravity with a Connect button. Its Use Local Models page does the same for OpenCode, T3 Code, Strata and Orca, for models that run on your own computer. Any other client that supports local MCP servers over STDIO can be connected with the values on the Manual setup tab.
```

### 3. How do I connect Codex or Claude Code?

Already live, no change:

```text
Start Max Ultra MCP and open AI Client Setup. Click the Codex or Claude Code button. If its command-line tool is missing, the button offers to install it and asks you to confirm first. Then click Connect to Codex or Connect to Claude Code. Restart or reconnect the AI client, open Test prompt, and run the copied test in a new conversation.
```

### 4. Does Max Ultra MCP modify AI client configuration files directly?

Updated on 2026-12-29:

```text
For Antigravity and T3 Code, yes. These apps have no setup command, so Connect edits their settings file: it adds or updates only the Max Ultra MCP entry, keeps every other setting, and saves a backup copy of an existing file first. The files are .gemini\config\mcp_config.json (Antigravity) and .t3\userdata\settings.json (T3 Code) in your Windows user folder. Strata is connected through its own local interface while it is open; while it is closed, its settings file is edited in the same way, with a backup. Codex, ChatGPT Desktop, Claude Code and OpenCode are set up through their own official command-line tools, and Max Ultra MCP does not edit their files to connect them. Nothing is changed until you click Connect, and the Manual setup tab shows the values if you prefer to add them yourself. Uninstalling through MaxPkg removes the Max Ultra MCP entry again and leaves the rest of those files as they were.
```

### 5. Can AI operations damage my scene?

Question stays. New answer:

```text
Yes, when the request or the agent's plan is wrong: the agent can create, change and delete objects and run MaxScript. Deleting and merging layers shows a preview first, and many changes can be undone with the 3ds Max Undo, but not all. The AI client's own app can ask you to approve changes. The chat built into the panel runs them without asking each time. Save important scenes and keep backups before large tasks.
```

### 6. Is my complete 3ds Max scene uploaded automatically?

Question and answer stay as they are on the page:

```text
No. Max Ultra MCP does not upload the complete .max file by itself. It returns only the scene information, operation results, or screenshots requested by the connected AI client. The privacy policy of the selected AI provider still applies.
```

### 7. Is it free, and do I need to install anything else?

Replaces "Do I need to install Node.js?". New question and new answer:

```text
Max Ultra MCP is free. Node.js is included in the package and Python comes with 3ds Max, so the tool itself needs nothing else, and administrator rights are not needed. You need MaxPkg to install it and one AI client with its own account or subscription. For local models you need OpenCode or T3 Code with Ollama or LM Studio, or Strata, which runs the model itself.
```

### 8. Where are my settings and skills kept, and do they survive an update?

New item:

```text
Outside the package folder, so updates keep them. Panel settings are in the MaxUltraMCP folder inside your 3ds Max user scripts folder. Custom skills and the activity log are in %LOCALAPPDATA%\3DGROUND\MaxUltraMCP. Uninstalling keeps your custom skills too. Automatic checks for new stable releases can be turned off in Settings.
```

### Hidden items

The description now covers what these twelve older answers said. They are hidden on the FAQ page, not deleted: the dashboard keeps each one with a grey status dot, and the public page does not show them.

- What is Max Ultra MCP?
- What does MCP mean?
- Do I need administrator rights?
- Does it work without an internet connection?
- Can it work with multiple open 3ds Max instances?
- Can it create geometry?
- Can it create a house plan from an image?
- Can it write MaxScript tools?
- Can it control third-party script windows?
- Can it control renders?
- Can the AI inspect what it created?
- Can I hide the main window?

A thirteenth, "Can Max Ultra MCP start automatically?", gave its place to item 8, because the page holds at most 20 items, hidden ones included. To delete a hidden item for good, click its remove button on the FAQ page and confirm the question the browser asks.

## Applied on the live page

Done on 2026-12-25 in the developer dashboard:

1. Metadata: the Short Description and the Full Description were replaced, and the five tags were set.
2. FAQ: the answers of items 1 and 5 were replaced, "Do I need to install Node.js?" was rewritten into item 7, "Can Max Ultra MCP start automatically?" was rewritten into item 8, the eight items were dragged into the order above, and the twelve older items were hidden. Items 2, 3, 4 and 6 were not edited.
3. The public page was read afterwards: no "What's new in 1.5.1", no "Download release 1.5.1" link, no Thanks List, eight FAQ items in the order above, five tags.

Name, category, license, links, cover, screenshots and videos were not changed.

Done on 2026-12-29 for the stable 1.9.5: the Full Description got "What's new in version 1.9" and lost the beta marks, and FAQ items 2, 4, 5 and 7 were updated. Nothing else on the page was changed.

Done on 2026-12-30 for the stable 1.9.6: the MZP was uploaded, "What's new in version 1.9" got the line about the material check, and twelve new screenshots of 1.9.5 were added in front of the old ones. The cover stayed.

Done on 2026-12-30 for the stable 1.9.7: the MZP was uploaded and "What's new in version 1.9" got the line about the chat fixes. Nothing else on the page was changed.

## After the next release

Replace or rename the section **What's new in version 1.9** when a later version brings something larger, so that it does not go stale.

## Not covered here

- The cover, the 11 screenshots and the 5 videos on the page were not reviewed. Screenshots taken before 1.9.0 do not show the chat or Use Local Models.
- `README.md` does not describe the chat in the panel or Use Local Models yet.
