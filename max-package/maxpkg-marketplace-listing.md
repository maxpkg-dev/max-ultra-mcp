# Max Ultra MCP: maxpkg.dev listing

Paste-ready page texts for the Max Ultra MCP 1.9.0 beta, written on 2026-12-25. This file is the repository copy of the page text. It is not part of the MZP: `maxpkg-files.txt` does not list it.

These texts went live on maxpkg.dev on 2026-12-25 with the owner's approval; "Applied on the live page" below says what was done. Every statement was checked against the 1.9.0 sources (`README.md`, `CHANGELOG.md`, `docs/V1.md`, `docs/MAXPKG.md`, `python/max_ultra`, `scripts`). The rules for these texts are in `skills/max-ultra-maxpkg-publishing/references/listing-content.md`.

## Package facts

The site reads these from the uploaded MZP. They are listed for checking, not for pasting.

| Field | Value |
| --- | --- |
| Name | Max Ultra MCP |
| Version | 1.9.0, beta, released 2026-12-24 |
| 3ds Max | 2022 through 2027 |
| License | Free |
| Developer | 3DGROUND |
| Category | Productivity, Diagnostics & Dev Tools (no change; still in the site's category list on 2026-12-25) |
| Homepage and GitHub | `https://github.com/maxpkg-dev/max-ultra-mcp` (no change) |
| Documentation | `https://github.com/maxpkg-dev/max-ultra-mcp#readme` (no change) |

## Release channels on the page

On 2026-12-25 the page offers 1.7.1 as the latest stable release and 1.8.0 and 1.9.0 as betas. Use Local Models and the stock model packing skill came with the 1.8.0 beta, and the chat in the panel with the 1.9.0 beta. The texts below describe 1.9.0 and mark these features "1.8.0 beta and later" or "1.9.0 beta", the same marks the live FAQ answers use, so a visitor who installs the stable release is not promised them.

## Short description

Paste into **Short Description** on the Metadata page. 213 characters.

```text
Let an AI agent such as Codex or Claude Code work in your open 3ds Max: it creates and edits objects, sorts layers, checks materials, captures the viewport and starts renders from requests in plain language. Free.
```

Every version upload replaces this field with the `description` of the package manifest. That value comes from `scripts/prepare-maxpkg.ps1` and still holds the old text, "Control already-open Autodesk 3ds Max instances from MCP-compatible AI clients." Put the approved text there before the next release, or the next upload brings the old text back.

## Full description

Paste into **Full Description** on the Metadata page, replacing the whole field. 795 words.

The section **Before you install** was on the page before this text. It is the notice the MaxPkg Review audit asked for; its wording was checked against the code and must stay as it is.

```markdown
Max Ultra MCP lets an AI agent work inside your open Autodesk 3ds Max. You ask in plain language, and the agent creates and edits objects, sorts layers, checks materials, captures the viewport to check its own work, and starts renders. For example, write "Create a one-meter cube and show me the viewport": the agent finds your open 3ds Max, creates the cube and sends back a screenshot.

## What you can do with it

- Create and edit objects: primitives, custom polygon meshes, moving, copying, renaming and selecting.
- Tidy a scene: sort objects into layers, merge or remove layers after a preview, and find objects with missing or broken materials.
- Build walls, door and window openings and a floor from a floor plan image with dimensions.
- Set a view or camera, capture the viewport, start a render and get the picture back.
- Run MaxScript and operate the windows of other scripts inside 3ds Max.
- Call other installed MaxPkg tools that publish an API.

## Before you install

If the Codex or Claude Code command-line tool is missing, AI Client Setup can install it for you: after you confirm, it downloads the vendor's own installer script and runs it in PowerShell (`https://chatgpt.com/codex/install.ps1` for Codex, `https://claude.ai/install.ps1` for Claude Code). In the 1.9.0 beta, the chat built into the panel runs Claude Code or Codex without asking you to approve each action: Claude Code works in its automatic permission mode with the Max Ultra MCP tools allowed in advance, and Codex reviews its own approval requests automatically. Save your scene before a large task, and use the agent's own app when you want to confirm every step.

## How to use it

1. Install Max Ultra MCP through MaxPkg and start it in 3ds Max. **AI Client Setup** opens by itself when no AI client is connected yet.
2. Click **Codex**, **Claude Code** or **Antigravity**, then **Connect to** that client. For a model on your own computer, click **Use Local Models** and connect **OpenCode** or **T3 Code** (1.8.0 beta and later).
3. Restart or reconnect the AI client. Open the **Test prompt** tab, click **Copy**, and run the test in a new conversation. It only reads the scene.
4. Ask for what you need in your own words and check the result in the viewport. In the 1.9.0 beta you can also write to the agent in the panel: switch **Log** to **Chat**.

## Features

- **AI Client Setup**: one-click connection for Codex (also ChatGPT Desktop in Codex mode), Claude Code and Antigravity, a read-only test prompt, and a **Manual setup** tab for other clients.
- **Use Local Models** (1.8.0 beta and later): OpenCode and T3 Code with models that run on your computer through Ollama or LM Studio.
- **Chat in the panel** (1.9.0 beta) with Claude Code, Codex or OpenCode: file attachments, voice typing, a message queue, model and effort pickers, and the time and tokens of each reply.
- Works with several open copies of 3ds Max.
- Activity log of every operation, with search, filters and export.
- **Skills**: built-in workflows for floor plans, small houses, cameras, modeling, renderer settings, MaxPkg packaging and publishing; community skills with one-click install; import of your own. Stock model packing comes with the 1.8.0 beta.
- Seven color themes, panel opacity, **Hide Panel** and **Autostart with 3ds Max**.
- Automatic updates to new stable releases, with **Check Now** in **Settings**.

## Good to know

- The features marked beta are not in the stable release yet.
- ChatGPT Desktop reaches 3ds Max only in Codex mode, and the Claude desktop app only in a **Code > Local** session.
- A green **MCP Ready** status means the client is set up. Only the test prompt shows that the conversation is connected.
- The agent can change and delete things in your scene. Not every change can be undone.
- An operation that your renderer does not support is reported as unsupported.
- Scene information and screenshots that the agent asks for go to your AI client and may be sent to its provider. Max Ultra MCP does not upload the scene file by itself.
- Settings stay in your 3ds Max user scripts folder, and custom skills and the activity log in `%LOCALAPPDATA%\3DGROUND\MaxUltraMCP`. Updates keep them.
- Uninstalling through MaxPkg removes the package and its Codex and Claude Code connections. First turn off **Autostart with 3ds Max**, and remove the Max Ultra MCP entry from Antigravity, T3 Code or OpenCode yourself if you connected them.

## Requirements

- Windows and Autodesk 3ds Max 2022 through 2027.
- MaxPkg to install the package.
- One AI client with its own account or subscription: Codex, ChatGPT Desktop, Claude Code, Antigravity, or another client that supports local MCP servers.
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

Items 2, 3 and 4 were on the page before this text. They carry the answers corrected after the MaxPkg Review audit; their wording was checked against the code and must stay as it is.

### 1. Which versions of 3ds Max are supported?

Question stays. New answer:

```text
Autodesk 3ds Max 2022 through 2027 on Windows. Start Max Ultra MCP once in every open 3ds Max that the AI agent should work in.
```

### 2. Which AI clients are supported?

Already live, no change:

```text
AI Client Setup connects Codex (also used by ChatGPT Desktop in Codex mode), Claude Code and Antigravity with a Connect button. In the 1.8.0 beta and later, its Use Local Models page does the same for OpenCode and T3 Code, for models that run on your own computer through Ollama or LM Studio. Any other client that supports local MCP servers over STDIO can be connected with the values on the Manual setup tab.
```

### 3. How do I connect Codex or Claude Code?

Already live, no change:

```text
Start Max Ultra MCP and open AI Client Setup. Click the Codex or Claude Code button. If its command-line tool is missing, the button offers to install it and asks you to confirm first. Then click Connect to Codex or Connect to Claude Code. Restart or reconnect the AI client, open Test prompt, and run the copied test in a new conversation.
```

### 4. Does Max Ultra MCP modify AI client configuration files directly?

Already live, no change:

```text
For Antigravity, yes, and in the 1.8.0 beta and later also for T3 Code. These apps have no setup command, so Connect edits their settings file: it adds or updates only the Max Ultra MCP entry, keeps every other setting, and saves a backup copy of an existing file first. The files are .gemini\config\mcp_config.json (Antigravity) and .t3\userdata\settings.json (T3 Code) in your Windows user folder. Codex, ChatGPT Desktop, Claude Code and, in the beta, OpenCode are set up through their own official command-line tools, and Max Ultra MCP does not edit their files. Nothing is changed until you click Connect, and the Manual setup tab shows the values if you prefer to add them yourself.
```

### 5. Can AI operations damage my scene?

Question stays. New answer:

```text
Yes, when the request or the agent's plan is wrong: the agent can create, change and delete objects and run MaxScript. Deleting and merging layers shows a preview first, and many changes can be undone with the 3ds Max Undo, but not all. The AI client's own app can ask you to approve changes. The chat built into the panel (1.9.0 beta) runs them without asking each time. Save important scenes and keep backups before large tasks.
```

### 6. Is my complete 3ds Max scene uploaded automatically?

Question and answer stay as they are on the page:

```text
No. Max Ultra MCP does not upload the complete .max file by itself. It returns only the scene information, operation results, or screenshots requested by the connected AI client. The privacy policy of the selected AI provider still applies.
```

### 7. Is it free, and do I need to install anything else?

Replaces "Do I need to install Node.js?". New question and new answer:

```text
Max Ultra MCP is free. Node.js is included in the package and Python comes with 3ds Max, so the tool itself needs nothing else, and administrator rights are not needed. You need MaxPkg to install it and one AI client with its own account or subscription. For local models (1.8.0 beta and later) you also need Ollama or LM Studio.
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

## After the next release

The cleanup on uninstall (the Autostart entry and the Antigravity, T3 Code and OpenCode entries) is in the code but not in the published 1.9.0 package, so the texts above do not promise it. Once a release that contains it is on maxpkg.dev:

1. In **Good to know**, replace the last line with:

   ```markdown
   - Uninstalling through MaxPkg removes the package, its **Autostart with 3ds Max** entry and the Max Ultra MCP entry from Codex, Claude Code, Antigravity, T3 Code and OpenCode. Your custom skills stay.
   ```

2. Add this sentence to the end of FAQ answer 4:

   ```text
   Uninstalling through MaxPkg removes the Max Ultra MCP entry from Antigravity, T3 Code and OpenCode again and leaves the rest of those files as they were.
   ```

Once a stable release contains the chat in the panel, Use Local Models and the stock model packing skill, remove the beta marks from the description and the FAQ, and the first line of **Good to know**.

## Not covered here

- The cover, the 11 screenshots and the 5 videos on the page were not reviewed. Screenshots taken before 1.9.0 do not show the chat or Use Local Models.
- `README.md` does not describe the chat in the panel or Use Local Models yet.
