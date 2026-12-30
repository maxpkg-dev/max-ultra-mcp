# Changelog

## Unreleased

## 1.9.7 - 2026-12-30

- Fixed: The chat works with an older Codex. It stopped at once with "unexpected argument '--web-search'" when the Codex on the computer was an older one, such as 0.167.
- Fixed: When the agent in the chat is not signed in, the message now has a Sign in here link that opens its sign-in. Before, it asked to run a command in a terminal, which failed when the program was not in PATH.
- Fixed: Codex installed with npm is found when the Codex desktop app is installed too.

## 1.9.6 - 2026-12-30

- Fixed: The check for objects without a material works again. It failed in every scene with a MAXScript error, so the agent had to use a script of its own and red lines showed in the chat and the log. It also finds empty Multi/Sub-Object slots and missing bitmap files.
- Fixed: The resize corner of a window no longer covers the corner of the Donate button with a dark square.

## 1.9.5 - 2026-12-29

- Added: Keys in the chat. Esc stops the agent, also while there is text in the message box. Up in an empty box brings back the last sent message and Up again an earlier one; Down goes back. Typed text is never replaced.
- Added: Edit and Send Now on every queued chat message. Edit puts the message with its attachments back in the box. Send Now stops the reply that is running and sends that message next; the rest of the queue follows.
- Added: The time the agent has been working shows beside Thinking, Writing or Working in 3ds Max.
- Added: Rename in Chat History. The pencil on a chat's row turns its title into a text field; an empty name brings back the title from the first message.
- Added: Chat History search looks inside the messages too and shows the place it found. The search field appears with three chats.
- Improved: The chat keeps its own copy of each attached file up to 25 MB, so previews, Edit and Retry still work after the original was moved. The agent still works with the original file.
- Improved: The message box grows up to 12 lines when the panel is tall enough.
- Changed: Deleting a chat also removes its attachments. Copies are deleted; pictures pasted into the chat and viewport captures go to the Recycle Bin. The agent is told to copy such a picture to the scene's folder before the scene uses it.
- Fixed: Text copied from Excel or Word is pasted as text. The chat took the picture that these programs put beside it.
- Fixed: Esc in the chat no longer closes the panel.

## 1.9.4 - 2026-12-28

- Added: The Strata card in Use Local Models connects Strata in one click. Strata has a chat with tools of its own, so it needs no other client. While Strata is open the server is added through its local interface; while it is closed its settings file is backed up and only the Max Ultra MCP entry is added. Uninstalling through MaxPkg removes the entry again.
- Added: The Orca card connects Orca in one click. Orca takes its MCP servers from the agents it runs, so the card connects Codex, Claude Code and OpenCode where they are installed and not connected yet, and leaves connected ones as they are. It shows which agents are connected and which are left.
- Changed: The Strata and Orca cards show their real state, such as MCP Ready, Not connected or Partly connected. They scroll to their steps in the guide only when Strata or Orca, or an agent for Orca, is not installed.
- Improved: The colored groups in AI Client Setup have rounded corners.
- Fixed: The guide no longer says that Strata is only a model source and has to be used through another client.

## 1.9.3 - 2026-12-28

- Added: Small previews of pictures in the chat. A viewport capture or render the agent makes with Max Ultra MCP shows under its step, and a picture you attach shows above the message box instead of its file name. Clicking a preview opens the picture in the viewer Windows uses. The agent's pictures are kept with the chat in History and deleted with it.
- Added: A round arrow over the chat while you read further up. It returns to the latest message and hides at the end of the conversation.
- Added: A viewport button beside the paperclip in the chat attaches a picture of the active 3ds Max viewport as it is shown, as a normal attachment sent with the next message. It does not maximize the viewport or change the view, selection or layout.
- Added: When a chat reply ends, fails or stops while 3ds Max is in the background, the Max taskbar button flashes; while the panel shows Log, a small dot on Chat marks the finished reply until Chat is opened. No sound, no focus change, and no signal between queued messages.
- Added: Retry under a chat reply that failed, was stopped or could not start sends the same message with its attachments again, so text is not lost when the agent was missing. Edit next to Copy under your message puts its text and attachments back in the message box without sending and keeps a draft that is already there. Both are hidden in read-only chats and while a reply runs.
- Added: A model picker for OpenCode in the panel chat. It lists the models OpenCode reports on this computer (`opencode models`), local Ollama, LM Studio and vLLM models first and marked local, after Auto, which keeps OpenCode's own model. The list is read once per session in the background with a private OpenCode server that does not stay running, and Refresh Model List reads it again, for example after starting Ollama. While it loads or when it fails, the picker says so and the chat keeps OpenCode's own model. The chosen model is passed with `--model` for new and continued chats; a saved model that is no longer listed falls back to Auto. OpenCode does not report effort variants in its list, so no effort picker is shown for it.
- Added: Copy buttons and a context menu in the chat. A small copy icon under each finished reply copies the whole answer as its Markdown, code blocks included, without tool steps, times or notes; one under each of your messages copies its text. Right-clicking anywhere in the conversation opens the panel's menu with only what applies there: Copy for the selection, Copy Link over a link, Copy Code over a code block, Copy Message, Select All and Copy Chat, which copies the whole conversation as Markdown with who said what. The message box has Cut, Copy, Paste and Select All in the same style, and pasting still attaches files and pictures. A read-only chat from History gets the same menu without anything that edits.
- Added: Chat history in the panel. A History button next to New Chat lists earlier chats, newest first, with their title from the first message, agent and time; a search field appears once there are more than six. Clicking a chat opens it with its messages, and the next message continues the same Claude Code, Codex or OpenCode session. New Chat keeps the old chat in History instead of discarding it. A chat whose agent session no longer exists, or whose agent is no longer installed, opens read-only with Continue in New Chat, which starts a new chat that gets the old conversation as context. Chats can be deleted one at a time or all with Clear History, each after a confirmation in the list; this removes only the panel's own history, never the agents' own sessions. The newest 100 chats are kept in the package data folder, and the single conversation saved by 1.9 becomes the first chat in History.
- Improved: AI Client Setup shows what matters in colored groups: red for an error, amber when something is left to do, green when a client is ready. The same message is no longer shown twice.
- Changed: The Strata and Orca cards in Use Local Models scroll to their steps in the guide below and mark the heading for a moment, instead of opening a website. The steps still link the official pages.
- Fixed: The row with the model and effort pickers and the microphone under the message box is vertically centered in its strip, with equal room above and below at every panel size.
- Fixed: The note that a chat continues with another agent uses the chat's text size and wraps in a narrow panel; the model list opens as wide as its longest name.
- Fixed: OpenCode installed with the desktop app from opencode.ai is found in its real folder, `ai.opencode.desktop`, by AI Client Setup and by the chat in the panel. 1.9.1 looked only in folders whose name starts with OpenCode, and the chat did not look for the desktop app at all.
- Fixed: T3 Code stays connected after it saves its settings in its own format. AI Client Setup reads and writes that format, and uninstall removes the entry. T3 Code (Beta) is recognized too.
- Fixed: AI Client Setup no longer shows OpenCode as not connected when a freshly started OpenCode reports no servers on its first answer.

## 1.9.1 - 2026-12-25

- Fixed: T3 Code no longer shows "Restart required" for good. A server started by an agent inside T3 Code now counts as T3 Code's, so quitting and reopening T3 Code clears the message, and the card asks for that instead of a new agent session. "Restart required" also no longer sticks for hours on computers in a time zone west of where the package was built: the install time of a new build is taken from when Max Ultra MCP first sees it, not from the file date stored in the MZP.
- Fixed: OpenCode is found after any usual install without restarting 3ds Max: the desktop app from opencode.ai (its built-in CLI), the install script, npm, pnpm, bun, mise, scoop and WinGet.
- Fixed: The OpenCode and T3 Code cards in Use Local Models no longer cut their captions to "Download Open…" or "Connect to T3 C…". A card shows the client name, its state below, and the action in its tooltip.
- Changed: Use Local Models states the core profile as about 3,500 tokens of tool descriptions, as measured since 1.8.0.
- Fixed: Uninstalling through MaxPkg no longer leaves the Autostart with 3ds Max entry behind. It used to stay in the 3ds Max startup folder and point at a file that was gone.
- Fixed: Uninstalling also removes the Max Ultra MCP server from Antigravity, T3 Code and OpenCode, which kept an entry for a server that no longer existed. Only the entry of the removed installation is taken out; other servers and settings in those files stay exactly as they were.

## 1.9.0 - 2026-12-24

- Added: Chat in the Max Ultra MCP panel. A Log and Chat switch at the top of the panel chooses between the activity log and a chat with the AI agent you already use, so no separate agent window is needed. Claude Code runs in the background with your own sign-in and reaches 3ds Max through the Max Ultra MCP tools it is connected to; it may use only those tools. Replies stream in as they are written and show Markdown: bold, lists, tables, links in the theme color, and code blocks with highlighting in the theme colors and a Copy action. Each tool call appears as one compact line with its state. Stop ends the agent and the MCP server it started, New Chat starts over, and the conversation is kept until 3ds Max closes. A missing client, a client that is not signed in or not connected to Max Ultra MCP gets a clear message in the chat, where AI Client Setup is a link that opens that window on the right page. An empty chat offers four suggestions: Check the scene and Find missing textures only read the scene and start at once; Sort objects into layers and Remove empty layers first say what will change and wait for Yes. The panel remembers the last mode and agent after a restart. The message box sits inside the chat and grows with its text; Enter sends, Shift+Enter starts a new line. Codex and OpenCode can be chosen in the same list; their adapters are tested with recorded output only.
- Added: A microphone button in the chat opens Windows voice typing (Win+H) for the message box, so you can dictate to the agent. The conversation is saved and comes back, with the same agent session, after the panel restarts.
- Added: Messages written while the agent works go to a queue above the message box and are sent one by one when it finishes. Each can be removed before it starts; Stop or an error pauses the queue until you press Send Queued.
- Added: The chat works like a normal Claude Code session: the agent runs in automatic permission mode, so it can open web pages you link, search the web and read files, and risky actions are refused. Attach images, PDFs and other files with the paperclip, by dropping them on the chat or by pasting a picture.
- Added: Codex in the chat also gets live web search, automatic review of approvals and attached pictures. The command-line Codex that comes with the Codex desktop app is found automatically, and a model that only the desktop app may use is replaced with one Codex lists for the command line.
- Added: Each chat reply ends with how long it took, the tokens it used and, for Claude Code, its price in US dollars at API rates; from the second priced reply the line also shows the chat total. Every tool step shows its own time. The chat agent is told to read the matching Max Ultra MCP skill before work of several steps.
- Added: Small model and effort pickers under the chat message box, next to the microphone, each as wide as its text. Auto, the default model, keeps the agent's own choice; for Codex it falls back to the first model Codex lists when its configured model is app-only. Claude Code offers its model aliases and effort levels, Codex its command-line models with High effort by default. The choice is remembered for each agent.
- Added: After a chat reply that ran three minutes or longer, a short request to support the project with an orange Donate button appears under it, at most once in 15 minutes.
- Added: The Claude Code model picker names versions, such as Fable 5.2 and Opus 5.6, and updates them from the model the agent reports, so a new release shows without an update. A new chat notes in small type that the agent's own app has more features than the built-in chat.
- Added: Codex replies show an approximate price, marked with ≈, estimated from OpenAI API prices for GPT-6-Luna and GPT-5.6-Luna; other Codex models show tokens only.
- Changed: The time, tokens, price and chat total under a chat reply are small black badges with white text. Hovering one shows a themed card that explains it: the token split, that the price is what the API would bill and a subscription does not charge per message, and for a local model in OpenCode how much the same tokens would cost on an API. OpenCode replies that end normally now finish without an error and report their tokens.
- Fixed: The panel can no longer be made so short that the chat message box, its pickers and the footer overlap. The minimum height follows the size tier and the shown mode: the header, the footer and a usable log or chat with room for about two lines.
- Changed: Hide Panel is a small button at the end of the scene details row, away from the close button.

## 1.8.0 - 2026-12-24

- Added: Use Local Models in AI Client Setup. A wide button switches the window between cloud agents (Codex, Claude Code, Antigravity) and local models, and remembers the choice. In local mode, OpenCode (through its CLI) and T3 Code (through its settings file) connect in one click with the core tool profile, and the window gives step-by-step setup for Ollama or LM Studio models, Strata and Orca. The server also accepts `--profile` and `--port` arguments for clients whose MCP settings have no environment block.
- Added: A stock model packing skill. Name the stock site, and the agent picks that site's Model Packer preset, checks the selected model (textures, cameras, lights, smoothing, names, pivot, scale), collects only what the preset needs, and packs it with your installed 3DGROUND Model Packer through its own API. It can install or update Model Packer through MaxPkg after you agree, reopens your saved scene after packing, and checks the archive. Uploading to the stock site happens only after a separate yes and your own sign-in.
- Improved: Agents finish tasks in fewer steps. The AI client now sees about 20 everyday tools instead of the whole profile, so each request carries about 3,500 tokens of tool descriptions instead of about 19,000; every other tool stays available through two new tools, max_tools_find and max_tool_call. Set MAX_ULTRA_MCP_TOOL_LIST=full to list all tools again.
- Improved: MaxScript calls are no longer rejected over a missing or generic activity name, which used to cost the agent an extra step. The call still appears in the activity log, under its own name or as Unnamed operation.
- Improved: Replies are shorter. max_execute no longer repeats the full 3ds Max instance details on every call, and the reply text is compact JSON.
- Improved: In a narrow Max Ultra MCP window the activity log hides the time and the category label, so each line shows more of the message. The line color still shows the category, and the tooltip shows the full line with time and category.

## 1.7.1 - 2026-12-02

- Fixed: AI Client Setup shows "Restart required" only for the client that still runs a Max Ultra MCP server from before an update. Connecting Claude Code no longer leaves the Codex card asking for a restart, and the other way round, so both clients show MCP Ready side by side. A client connected again while it still runs the previous server now shows "Restart required" instead of "MCP Ready".

## 1.7.0 - 2026-12-02

- Added: Installed tool APIs. Three new tools let the agent see which installed MaxPkg tools publish a `max-ultra-mcp-api.json` description for the selected 3ds Max, read one tool's operations, and call an operation with parameters checked by the server, without writing MaxScript. The folder scan runs in the background and is cached, so it does not slow the server.
- Changed: The built-in Max Ultra MCP skill and server instructions tell the agent to check installed tool APIs before writing custom MaxScript and to show a dry run before a real scene change.
- Changed: Release preparation follows the MaxPkg Packager 2.x project layout: packager settings, the changelog, the package icon and the standard install and uninstall windows live in the max-package folder.
- Fixed: The MaxPkg packaging skill reads the official guidance from its current location in the MaxPkg repository and prepares projects for MaxPkg Packager 2.x, including its headless mode.

## 1.6.0 - 2026-11-13

- Changed: One Skills window replaces the separate Skills and Community Skills windows. Skills are cards in a responsive grid of up to three per row at the default size, with a shared search field and two filters: Community, which is always selected on opening and lists installed skills above the ones that are not installed, and Built-in.
- Added: The Skills window shows built-in and installed skills at once, without a loading step; the community catalog loads in the background without blocking it.
- Added: Skills installed from Community update automatically to a newer catalog version. Copies you imported or edited are kept and only report the available version.
- Added: View details opens one reusable details window with the skill's metadata, instructions, folder and online page. Instructions are rendered inside the window and appear at once.
- Added: View details for a community skill that is not installed shows its published description from the catalog site, with Open Online Page as the fallback when it cannot be loaded.
- Improved: The result of installing, deleting or importing a skill is shown in a colored banner that can be dismissed, instead of a plain line of text.
- Improved: Installing, deleting and importing skills and loading the catalog start the bundled runtime directly, without a PowerShell wrapper, so each action begins seconds sooner.
- Changed: The community catalog no longer requests publication dates from a second service, which could delay the list by tens of seconds; skill cards no longer show a date.
- Changed: Import Folder and Import ZIPs sit beside the Skills search field; How to Create and Import Skills, Submit Your Skill and Open Online Catalog are links in the bottom row next to Donate.

## 1.5.6 - 2026-11-06

- Improved: The maxpkg.dev publishing skill prefers your own signed-in Chrome through a browser extension such as Claude in Chrome, which attaches files of any size directly, and asks whether to set it up when it is missing.
- Improved: The maxpkg.dev publishing skill uploads large MZP files, such as packages with a bundled runtime, through the browser relay in SHA-256 verified chunks.

## 1.5.5 - 2026-11-06

- Added: A maxpkg.dev publishing skill. After a package build, the agent offers to publish it. After your explicit yes and your own sign-in, it uploads the MZP, description, tags, FAQ, links, cover and screenshots in the browser and verifies each step.
- Improved: The MaxPkg packaging skill guards against the packager's silent 3ds Max 2012 minimum fallback and offers publication after a successful build.
- Improved: The read-only Test prompt now tells the AI to stop and explain how to switch to Codex mode in ChatGPT or to a Claude Code Local session in the Claude desktop app when it is pasted into an ordinary chat without Max Ultra MCP tools.

## 1.5.4 - 2026-10-28

- Improved: The README now opens with requirements, the download link, step-by-step setup for each AI client and example requests, and shows the main panel.

## 1.5.3 - 2026-10-17

- Added: Click scene-status badges to copy the PID, full scene path (or Untitled), object count, or selection count, with a check icon and two-second Copied feedback.
- Improved: Compact scene-status badges use smaller vertical padding while preserving generous horizontal spacing.
- Fixed: The activity log corner radius and viewport clipping now match the buttons, including the smallest layout.
- Fixed: A host SQLite import failure now uses file-backed activity history instead of preventing the Python controller from starting.

## 1.5.1 - 2026-10-13

- Changed: The in-Max controller, transport and owned windows now use embedded Python and Qt; the Node.js MCP server, protocol and MZP entry point are preserved.
- Added: A responsive interface with compact icon-only actions, larger controls above 1250 and at 1800 logical pixels, native window shadows, SVG icons and rounded journal and progress surfaces.
- Added: Seven editable JSON color themes, including the user's 3ds Max colorMan palette, applied immediately across open windows.
- Added: A paged, searchable and exportable full-session journal with colored categories, wide-window wrapping and preserved reading position.
- Added: Persistent 20-100% panel opacity, modal Settings with inactive-window overlays, monitor-constrained status mini-panel and a Skills loading overlay.
- Improved: Familiar AI setup and Skills layouts, inline help with copy feedback, protected built-in skills, navigation and scheduled support messages.
- Added: An in-app Community Skills catalog with verified downloads, explicit installation, publication dates, detail links, download progress and elapsed time.
- Improved: Skills tables support sorting by name, description, author and date, plus context actions for information, opening folders and deleting custom skills.
- Improved: Responsive Skills buttons retain readable help labels, and compact scene-status capsules preserve counts while showing only the scene filename.
- Improved: Manual Setup uses compact fields, consistent spacing, aligned actions and runtime verification colors.
- Fixed: The Python bootstrap waits for confirmed MaxPkg installation before launching an updated package; pending updates retain visible retry status on failure.
- Added: Optional translucent category backgrounds in the journal, enabled by default with a persistent Settings switch.
- Improved: Shared themed dropdowns, rounded text fields, consistent button labels and adaptive journal spacing.
- Added: A dedicated About window with product information, version, author and website links, available above Donate in the main panel.
- Changed: The main refresh action reconnects the bridge before checking AI clients; redundant Reconnect and Stop / Exit buttons were removed.
- Fixed: Resizing during Skills HTML loading no longer duplicates the introductory metadata block.
- Removed: Unmodified obsolete 1.4.7 PNG assets and the C# folder-picker source are removed by a bounded install hook; modified files and durable user data are preserved.

## 1.4.7 - 2026-10-07

- Improved: AI Client Setup installs missing Codex and Claude Code CLIs through confirmed official installers, verifies them, and keeps MCP connection setup as a separate action.
- Changed: Desktop apps and setup CLIs are detected separately. Missing desktop apps open their official download pages for manual installation; Antigravity requires no extra CLI. Guidance explains Refresh status and Connect on the same client card.
- Fixed: CLI discovery supports PowerShell wrappers, refreshed user PATH, and standalone Codex locations; failed probes remain distinct from missing components.
- Fixed: Installation progress remains continuous during automatic work and stops and hides on completion, failure, or browser handoff. Cancellation and bounded timeouts preserve honest outcomes.
- Improved: The setup log shows only the current action, with stable local timestamps, automatic scrolling, blue information, green verified success, red errors, and amber warnings. Unrelated client errors no longer color its guidance.

## 1.4.6 - 2026-10-05

- Added: Thirteen core layer tools with scene-bound references, hierarchy and property reads, bulk assignment, selection, and state-bound preview/apply for deletion, merging and empty-layer cleanup. Native hierarchy Undo limitations are reported explicitly.
- Fixed: Semantic object producers return INode handles compatible with NodeRef consumers and layer assignment, instead of animation handles.
- Added: Orange Community Skills link between Submit Your Skill and Donate in the Skills window, opening the community ZIP download catalog.
- Fixed: Community Skills uses a left-aligned native text hyperlink without a WinForms background or button styling.

## 1.4.5 - 2026-09-30

- Changed: Missing Codex and Claude Code detection identifies the unavailable CLI, explains the command-line tool requirement, and links to each client's official installation instructions with a reminder to refresh status.

## 1.4.4 - 2026-09-28

- Fixed: Downloaded updates use native MAXScript-compatible path validation at staging and installation, avoiding the `StartsWith` callback error. Update-processing errors are reported without stopping the MCP bridge timer.

## 1.4.3 - 2026-09-27

- Removed: Donate button from the restore mini-panel; the title now provides a wider drag area.
- Changed: AI Client Setup opens after each startup check that confirms no supported client is configured, even if Setup was dismissed in an earlier run. Closing it still dismisses it for the current run.
- Fixed: AI Client Setup distinguishes missing runtime files, launch failures, timeouts, unsupported versions, and invalid version responses; local probe failures no longer erase saved client registration status.
- Fixed: Runtime checks wait for redirected output to finish and continue to available fallback runtimes after an individual probe timeout. Manual setup includes the checked path and diagnostic reason.
- Changed: AI Client Setup has a third Manual setup tab with instructions, copyable STDIO settings, and runtime diagnostics. Setup shows complete, scrollable client statuses and directs users to manual setup when needed.

## 1.4.2 - 2026-09-22

- Fixed: Skills previews use the existing timer for header scrolling and Back-link focus instead of HtmlWindow event subscriptions that can fail in 3ds Max 2027.

## 1.4.1 - 2026-09-22

- Fixed: Windows PowerShell discovery checks executable file attributes instead of a trailing-slash directory probe, preserving native system-path selection and rejecting directories named powershell.exe.

## 1.4.0 - 2026-09-19

- Added: Skills manager for browsing built-in workflows and importing instruction-only custom skill folders or multiple ZIPs, with independent validation and a persistent success/error report for each import.
- Added: Durable custom-skill storage and discovery adapters for Codex, Claude Code, and Antigravity; deleting a custom skill removes its owned copy and client entries while preserving the original source.
- Added: Offline max_skills_list and max_skill_read tools expose skill instructions, paged references, and image assets without requiring a connected 3ds Max instance.
- Added: Copy Skill Creation Prompt, local creation/import documentation, and a submission guide with explicit copy feedback help turn a successful AI conversation into a reusable skill.
- Improved: Skills previews support reference navigation with Back and scroll restoration, passive themed Markdown and images, readable compact badges, and layouts sized to the display work area.
- Improved: Skills selection responds to rapid changes without showing stale results; built-in/custom categories show counts and retain the selected category between openings.
- Improved: Architectural detailing workflows cover floors, ceilings, openings, joinery, molding, and ornaments, with attributed source terms and synchronized client skill adapters.
- Added: Automatic Antigravity 2.x detection and MCP setup using backed-up, verified settings updates that preserve other servers; repeated setup is idempotent and malformed or concurrently changed settings are rejected.
- Improved: AI Client Setup uses individual Codex, Claude Code, and Antigravity logo buttons with clear availability, progress, configuration, and error statuses; repeated or conflicting installation actions are guarded.
- Fixed: Setup centers each logo/name pair with spacing and a lower vertical position, shows all manual STDIO values above Copy, and adjusts window height without overlapping controls.
- Changed: Manual / Other STDIO clients starts collapsed on every fresh Setup opening; Refresh status, Test prompt, Donate, and manual copying remain available.
- Improved: GitHub release notes include the complete reviewed changelog for the published version.

## 1.3.4 - 2026-09-15

- Changed: Automatic update checks run on bridge starts 1, 4, 7 and so on within each Max session; manual checks remain immediate.
- Improved: Activity timestamps are bold italic; compact status badges use visually centered labels and aligned brackets while preserving the original palette.
- Fixed: Persistent transport reads complete frames without StreamReader read-ahead stalls, bounds connect/read/write waits and partial frames, and closes the shared socket on cancellation.
- Fixed: Nested timer dispatch is rejected; reload waits asynchronously for the current callback and worker to finish before replacing the facade.
- Added: Request admission and queue size limits, pre-dispatch deadlines, explicit unknown-outcome timeout wording, and isolated transport/lifecycle regression fixtures. Real-Max soak and native-crash validation remain required.

## 1.3.3 - 2026-09-09

- Improved: README and website setup guidance explain the required Codex mode in ChatGPT Desktop and clarify that automatic Claude registration targets Claude Code.

## 1.3.2 - 2026-09-08

- Added: A small-house detailing skill adapts architectural guidance supplied by Yuriy Bobak for editable roofs, timber UVs, fitted furniture, import verification, and delivery checks while preserving the focused floor-plan workflow.
- Improved: Camera composition guidance checks transform handedness before correcting an apparently mirrored architectural view.

## 1.3.1 - 2026-09-07

- Fixed: Bootstrap, update, AI Setup, shutdown, uninstall, image/UI helpers, and batch launchers resolve Windows executables from checked system paths instead of relying on PATH. Missing system executables and unavailable package working directories have distinct diagnostics.

## 1.3.0 - 2026-09-07

- Added: Read-only Max-owned UI diagnostics combine bounded UI Automation, native HWND trees, and WebBrowser layout, scroll, zoom, and DPI metrics.
- Added: A client-neutral diagnostics CLI discovers packaged skills, checks live health and capabilities, audits client registration, and prints setup commands without changing client configuration or scenes.
- Added: A ChatGPT and Codex plugin packages all eight workflow skills and routes natural 3ds Max requests in any language to the registered MCP tools.
- Added: A dedicated armchair workflow covers reference proportions, upholstery, seams, curvature-following subdivision topology, simple rails, clean contact joints, and stock-delivery checks.
- Improved: Direct native HWND capture supports Max-owned child and MAXScriptDialog windows, with ownership validation and actionable recovery hints.
- Fixed: AI-client STDIO hosts survive same-port daemon replacement and reconnect through one bounded, verified attempt on the next tool call.
- Changed: Interrupted calls are never replayed automatically; they report BRIDGE_DOWN with an unknown-outcome warning. Selection and jobs reset after reconnect, and a new scene-revision epoch rejects stale NodeRefs.
- Improved: The fixed 720-by-621 main panel has compact toolbox chrome, four borderless zones, aggregate AI readiness, concise server context, and packaged 16-pixel Lucide icons.
- Improved: Client readiness is checked once after startup and on manual refresh; inconclusive failures remain visible, and dismissing Setup suppresses only its automatic opening.
- Improved: Hide and Expand preserve the live panel, position, connection, and reminder schedule; the compact restore panel keeps a reachable title strip near the taskbar.
- Improved: Activity entries use aligned colored badges, six-pixel margins, compact spacing, and automatic scrolling that preserves the read-only caret and review position.
- Fixed: Rolling Activity-log trimming retains 30 entries through an empty RTF stream while preserving badge and link formatting and read-only protection.
- Fixed: Rooted fonts, reused icons, and theme-aware label backgrounds avoid invalid GDI+ painting in 3ds Max 2022; server labels avoid the unstable tooltip-notification path in 3ds Max 2027.
- Improved: The footer rotates linked project promotions without retaining text-input focus. Clickable Donate reminders appear at bounded intervals, and Settings About uses a centered native layout.
- Changed: Removed adaptive panel sizing, saved dimensions, the separate AI setup button, and the redundant Connect only action.
- Improved: Release preparation synchronizes product and plugin versions, preserves the reviewed Donate metadata, and generates the complete production file list from the canonical allowlist.
- Fixed: Machine-local Packager INIs stay out of version control, and UI test fixtures stay out of production archives.

## 1.2.5 - 2026-08-27

- Improved: MaxScript tools now require an exact privacy-safe operation name and reject missing or generic activity labels instead of logging an ambiguous action.
- Improved: Activity messages now use concise professional wording, with successful outcomes in green and ordinary system lifecycle events in a distinct system color.
- Improved: PREPARE_RELEASE.bat now reads the intended version from version.ini by default while retaining an optional explicit override.

## 1.2.4 - 2026-08-27

- Improved: GitHub release publication now uses a concise Y/N confirmation prompt.
- Changed: Missing MaxPkg tooling now bootstraps from the current official revision while existing self-updated tooling is preserved.
- Fixed: Release preparation preserves the reviewed maxpkg-icon.svg instead of overwriting it from a secondary asset copy.
- Fixed: Release preparation no longer replaces an existing self-updated MaxPkg Packager.

## 1.2.3 - 2026-08-27

- Fixed: Release, update, and portable-runtime helpers use a self-contained .NET SHA-256 implementation when PowerShell module autoloading is unavailable.
- Improved: The panel title and About page now load the installed package version from manifest.ini, with version.ini as the source-development fallback.
- Changed: Release preparation now uses the permanent Free license without requiring a repeated command-line argument.
- Changed: The default release handoff stops before MaxPkg build, commits, push, or publication unless the maintainer requests those actions explicitly.

## 1.2.2 - 2026-08-27

- Improved: Long activity-log entries wrap onto additional lines instead of being clipped at the right edge.

- Added: The main panel includes a header Donate action, left-aligned maxpkg.dev and 3dground.net footer links, and a linked maxpkg.dev package-manager entry in About.

- Fixed: MaxPkg uninstall preserves quoted package-root paths that end in a backslash, allowing the focused cleanup helper to start correctly.
- Fixed: A stale detached shutdown helper can no longer terminate a replacement daemon that reuses the same loopback port with a different owner token.

## 1.2.1 - 2026-08-26

- Changed: Release tooling is pinned to the official MaxPkg Packager 1.2.0 revision and exact SHA-256.
- Improved: MaxPkg-assisted builds now use the official automation API through MCP and retain UI automation only for older packager compatibility.
- Improved: MaxScript results preserve valid large MaxPkg API responses up to 500,000 characters and report explicit truncation metadata.

- Fixed: Update checks preserve quoted package-root paths that end in a backslash, allowing the hidden helper to receive its result-file argument.
- Improved: Update-check startup failures now report the helper exit code when no result file was produced.
- Fixed: Update and onboarding status labels now use the ColorMan rollout background instead of the rollout-title color.

## 1.2.0 - 2026-08-26

- Added: Deterministic release preparation and publishing safeguards from one version source.
- Added: Verified automatic updates from stable GitHub Releases through MaxPkg with automatic restart.
- Added: MaxPkg marketplace preparation guidance for listing copy, FAQ, sanitized assets, and upload workflow.
- Changed: The main panel title now includes the product version and no longer uses the First Step label.
- Fixed: Automatic update checks now start correctly in supported 3ds Max versions.
- Fixed: MaxPkg production archives include required Node package metadata and linked user and agent documentation.
- Fixed: Release preparation can be rerun safely after a verification failure without duplicating its changelog section.
- Fixed: UI Automation safely normalizes non-finite Qt element bounds instead of failing during window-tree inspection.
- Fixed: MaxPkg launches resolve the active bootstrap from the installed package entry instead of a previously loaded source file.
- Fixed: Control authentication now uses installation-stable per-user state so MaxPkg updates can restart the shared daemon safely.
- Fixed: Verified daemon replacement tolerates transient probe responses while the previous listener is closing.
- Changed: Release builds now pin the official MaxPkg Packager 1.1.7 revision and verify its exact SHA-256.

## 1.1.0 - 2026-08-26

- Added: Session-owned common jobs and read-only material diagnostics.
- Added: Privacy-safe semantic activity labels in the 3ds Max panel.
- Added: Identity-verified server restart and cleanup behavior.
- Added: Clean maximized viewport review captures with restored display settings.
- Added: Floor-plan wall, opening, normal, corner, and slab reliability improvements.
- Changed: Destructive plan/apply workflows bind reusable validation tokens to their exact context.
- Fixed: Viewport framing uses supported 3ds Max commands.
