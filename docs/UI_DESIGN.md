# Qt interface design and implementation

This document describes the current Python/Qt interface of **3DGROUND - Max Ultra MCP**, including the decisions made while replacing the earlier WinForms UI. It is a maintenance guide to implemented behavior, not a claim that every supported Max version has been visually tested.

## Foundation

The interface uses Qt Widgets supplied by 3ds Max: PySide2 for Max 2022-2024 and PySide6 for Max 2025-2027. `python/max_ultra/qt.py` provides the compatibility imports. The script uses Max's existing Qt application; users do not install another Python or Qt runtime.

The familiar layout was retained: AI Client Setup, Refresh and Hide panel at the top; scene context and a flexible journal in the middle; Skills and Settings below; promotions and Donate at the bottom. Refresh reconnects the bridge before checking AI client status, with repeated clicks disabled during the operation. The main close button stops the script. Layouts allocate the remaining height to the journal instead of positioning every control at fixed coordinates.

Background helpers perform I/O. Qt widgets and Max APIs are updated on the main thread. Long blocking Max operations can still pause the embedded interface.

## Responsive main panel

The initial size is 640 x 480, with a minimum of 240 x 180. Width thresholds use **Qt logical pixels**, not physical screen pixels. Fonts use points and SVGs render at the device pixel ratio, so these rules work alongside Windows DPI scaling.

`Panel.update_compact_layout()` in `python/max_ultra/widgets.py` sets these sizes:

| Main window width | Button text | Heading | Context and promotions | Button icon | Minimum button height | Scrollbar width |
| --- | --- | --- | --- | --- | --- | --- |
| Below 300 | 9 pt | 9 pt | 8 pt | 14 px | 24 px, fixed | 7 px |
| 300-519 | 11 pt | 12 pt | 11 pt | 20 px | 32 px | 9 px |
| 520-1250 | 11 pt | 12 pt | 11 pt | 20 px | 32 px | 13 px |
| Above 1250, below 1800 | 14 pt | 16 pt | 14 pt | 26 px | 44 px | 17 px |
| 1800 and above | 18 pt | 20 pt | 18 pt | 34 px | 56 px | 21 px |

Horizontal scrollbar thickness follows the same values. Close buttons remain smaller than action buttons: 14, 18, 24 or 30 px depending on the mode.

Outer margins progress from `(4, 3, 4, 3)` in the smallest mode to `(8, 6, 8, 6)`, `(12, 9, 12, 9)` and `(16, 12, 16, 12)`. Vertical layout spacing is 3, 6, 9 or 12 px. Action-row spacing is 3, 8, 12 or 16 px. Resizing back restores the previous mode rather than accumulating scale changes.

These breakpoints belong to the main panel. Auxiliary dialogs use their own layouts and scrolling; they do not inherit the main panel's size mode.

### Removing button labels when space is limited

- The bottom action row measures its text requirements and switches to icon-only buttons when the row no longer fits.
- Hide panel becomes icon-only below 520 px.
- Donate becomes icon-only below 400 px.
- Below 520 px, the AI button uses the shorter `Setup AI Client` label.
- Refresh is always icon-only.
- The Skills import actions become icon-only, and its help links become icons, below a dialog width of 720 px.

Tooltips and accessible names retain the meaning of icon-only actions. Promotions choose a full or short message using actual font measurements; text is elided only when the short version still does not fit. The smallest mode deliberately uses smaller click targets to leave more room for the log.

## Journal typography and wrapping

`Panel.update_journal_density()` controls the Consolas journal font separately:

1. Width at least 1800: 18 pt, with 8 px of extra row height.
2. Width above 1250: 14 pt, with 6 px extra.
3. Width below 300: 8 pt, with 1 px extra.
4. Width below 420 or height below 300: 9 pt, with 2 px extra.
5. Width below 520 or height below 380: 10 pt, with 3 px extra.
6. Otherwise: 11 pt, with 4 px extra.

Rows use colored timestamps, category badges and message text. System, success, warning, error, information and support messages have separate palette roles. Donation messages use the support color and a clickable Donate link.

At a journal viewport width of 600 logical pixels or more, long messages can occupy multiple lines. Narrow views retain single-line elision. Continuation lines can use the full row width, including the space below the timestamp and badge.

`JournalDelegate` paints and measures rows. `JournalView` measures visible rows rather than every record. `JournalModel` pages the disk-backed history. Automatic scrolling follows new messages only while the user is already at the bottom; reading older entries preserves position and exposes a jump-to-latest action.

## SVG icons

Interface action icons come from **Lucide Icons**, stored in `assets/icons`, with their license included. Use the packaged SVG assets instead of redrawing action icons or substituting font symbols.

`ActionButton` renders SVG glyphs at the required device resolution, tints them using the current text color, and centers them vertically beside the label. Client brand logos are separate vector assets in `assets/client-logos`; they are not Lucide icons. Their geometry is preserved, with consistent monochrome presentation and balanced display sizes.

Copy actions temporarily display `Copied` with a check icon, then restore their original caption and copy icon after two seconds. Enabled buttons and other interactive controls use the pointing-hand cursor.

Button captions use title case, preserving acronyms and lowercase short connecting words such as `to`, `and`, `a` and `the`. Skills and Settings share the same width in the main action row.

Changes to a shared control must apply across all windows. `ThemedComboBox` provides the same rounded dropdown and Lucide chevron with a transparent arrow area for the journal filter and Settings theme picker. `SEARCH_STYLE` keeps the main journal and Skills search fields consistent; checkbox appearance comes from the shared window stylesheet.

## Colors and themes

Colors live in `assets/themes/*.json`, separately from dimensions and layout rules. The available themes are Warm Graphite, Forest, Muted Plum, Coffee, Deep Teal, Burgundy and the user's 3ds Max colors. See [Editing interface themes](THEMES.md).

`themes.py` resolves named color roles into styles and HTML. Selecting a theme reloads its file, persists the choice and updates open script windows immediately. The Max theme reads `colorMan` with fallbacks; it does not change Max's own colors.

Status colors remain meaningful: green for readiness, amber for pending work or issues, red for errors. Donate has a shared style across windows. Hover, focus, disabled and pressed states are explicitly styled rather than left to the default blue system appearance.

## Rounded surfaces, tabs and scrollbars

The visual direction uses subtle rounded corners rather than large pill shapes:

| Surface | Current rounding |
| --- | --- |
| Action buttons | 4 px; 3 px in the smallest mode |
| Settings groups and checkbox indicators | 3 px |
| Main journal field | 8 px, with a rounded widget mask to clip child backgrounds |
| Tab content pane | 5 px |
| Tab upper corners | 4 px |
| Help code-block container | 4 px |
| Normal scrollbar track / thumb | 6 px / 4 px |
| Compact scrollbar track / thumb | 4 px / 2 px |
| Smallest scrollbar track / thumb | 3 px / 2 px |

Not every Qt text field currently has an explicit corner radius. The journal and help code container do; generic text editors retain their shared field styling. Skill metadata intentionally keeps its square HTML frame. Preserve this distinction when describing or extending the design.

`JoinedTabBar` and `TabHeading` draw a continuous active-color baseline across the tab heading, leaving the selected tab visually joined to its content.

Scrollbars use a recessed track, a lighter contrasting thumb and a separate hover color. Pressing uses the text color. Native arrows, page fills and square scroll-area backing containers are cleared or transparent so no blue patterned backing remains behind the rounded track. The relevant roles are `recessed_background`, `scrollbar_thumb`, `scrollbar_hover` and `text`.

## Window chrome, shadows and opacity

The shared `Window` class uses a custom header with `Qt.Tool | Qt.FramelessWindowHint`, parented to Max. Native edge hit testing preserves resizing. There is no global topmost flag.

`qt.enable_window_shadow()` requests Windows DWM non-client rendering and extends a one-pixel frame to obtain a native outer shadow. It runs on show and after DWM composition changes. If the cosmetic request is unavailable, the window still opens normally. Windows controls native outer-corner rounding; the code does not enforce a universal rounded window shape on every Windows version.

Settings is modal and covers other script windows with a full-window translucent veil, without reducing their window opacity. Main-panel opacity is saved and limited to 20-100%. Dragging its slider temporarily hides the veil to preview the real opacity; releasing the mouse restores the veil. The mini-panel remains constrained to monitor work areas, including the taskbar boundary.

Donate is the preferred main-panel focus target at startup and restoration. Status refreshes should not steal focus from editing or journal reading.

## Skills window

`python/max_ultra/skills_window.py` holds one window for built-in, installed and community skills, and one reusable details window. The initial size is 1180 x 820 with a minimum of 360 x 300.

The top row holds the search field with Import Folder, Import ZIPs and an icon-only Refresh beside it. Below it are two filter chips: Community first, then Built-in. Community is always selected when the window opens; the choice is deliberately not saved. A chip shows its counter only once its list is known. The bottom row holds the text links How to Create and Import Skills, Submit Your Skill and Open Online Catalog, with Donate on the right. Below a window width of 720 logical pixels the import actions show icons only, the three links are replaced by icon-only actions with the same names in their tooltips, and the chips use less padding.

The content is one scroll area. The Community filter shows the Installed group first and the Not installed group below it, each with a heading, a counter and a rule; the Built-in filter shows its cards without a heading. Each group has an optional hint line and a `CardGrid`. The grid fits as many equal columns as its width allows with a 280 px minimum card width and a 10 px gap, up to four columns; the default window shows three. Every row is as tall as its tallest card. The vertical scrollbar track is always present so that the column count does not change while cards reflow. A search looks through every group regardless of the selected chip, by title, description and author; each matching group then appears under its heading, and a group without matches is hidden.

A card shows a bold title, a wrapping row of capsule badges (status, author, version), a description limited to three lines with the full text in its tooltip, and an action row. Every card uses the same layout, so a built-in card is as tall as an installed or community card with the same content; its action row keeps the height of a button although it holds only View details. Built-in and installed cards use the card surface; community cards that are not installed use a transparent surface, a dashed outline and muted text, with a green Install action. Installed cards have a red icon-only delete action on the right; built-in cards have none. A badge wider than its card is elided instead of widening the card.

Built-in and installed skills are on the local disk, so the window reads their metadata directly (`read_local_skills()`: the bundled `skills` folders and the user store's `registry.json`) when it is created, when it is opened again and on Refresh. No helper process is involved, and there is no loading state for them. Cards are built per group when it is first shown, each widget directly inside its final parent, so opening does not pay for the hidden filter or for reparenting styled widgets; data that changes nothing on screen does not rebuild the cards.

The community catalog is the only thing that loads in the background. The last catalog comes from `skills-cache.json` in the script state folder and is shown at once; a read-only helper in its own slot then asks for the feed, after the window has painted, shown by a small rotating arc in the Not installed heading. A catalog checked within the last ten minutes is not requested again when the window is reopened; Refresh always asks. The helper makes one request, for the feed, so no second service can delay it. Nothing covers the window. Install, automatic update, import and delete disable only the actions that change skills; reading, search and navigation stay available. The progress and result of an operation appear in `StatusBanner`, a closable strip between the filter chips and the cards: a rounded panel in the journal's category colors (information for progress, success, warning for a partial result, error), with wrapping text and a Dismiss action on the right. A new message replaces the previous one, and the banner is cleared when the window is opened again. Install and update also show the progress bar and elapsed time below it. An action requested while the operation slot is busy waits for it and then runs.

Skill operations start the bundled Node.js runtime directly on `core/skills-cli.js` (`launch_node()`), owned by the same job object as other helpers. This avoids the start-up time of a PowerShell wrapper on every install, delete, import and catalog request. A checkout without the bundled runtime falls back to `scripts/skills-manager.ps1`.

View details opens `SkillDetailsWindow`. It is created once and reused: choosing another skill replaces its title, badges, metadata line and document. Local skills show their instructions with Back navigation and Open Folder. The document is read from disk and rendered by Qt's own Markdown import (`render_markdown()`) inside the window, so it appears at once, without a helper process or a loading state. Raw HTML in a skill is shown as text and never interpreted, the browser loads no resources, and only text files inside the skill folder can be opened. A file that cannot be read keeps the previous document and reports the reason below it. A failed import shows its report in the same window.

A community skill that is not installed has no local files, so the window shows its published description instead: one bounded request for `docs/skills/<id>.md` on the catalog site, started through its own helper slot (`page_operation()`), rendered by the same Markdown path. While it loads, `LoadingOverlay` covers only the document area: the recessed theme color at alpha 175/255, a faint circular track and an accent-colored arc advanced 12 degrees by a 40 ms Qt timer. A description read once is kept for the session and shown again without a request; an answer for a skill that is no longer shown is ignored. Relative links open in the browser and only inside the catalog site. When the description cannot be loaded, the document is replaced by one centered sentence and a centered Open Online Page action.

## AI Client Setup messages

The message area of AI Client Setup keeps ordinary steps as plain lines in the journal colors. Text that matters stands in a group (`message_card()` in `dialogs.py`): a block on `log_<kind>_background` with a 4 px bar in `log_<kind>` and 7 px rounded corners. Qt rich text cannot round corners, so `SetupJournal` paints the block under the text. A failed step is red and a warning step amber. Each client has one group, colored by its state (`STATE_KINDS`): green when ready, amber when it has to be connected or restarted, red when a check or setup failed, and the information color when it is only not installed. The guide for local models stays outside the groups. The newest step is not repeated above the list.

All four cards of Use Local Models connect in one click. The Orca card stands for the agents Orca runs, so it can also read Partly connected (amber: some agents are left, a click connects them) and No agents found. When Strata, Orca or an agent for Orca is not installed, that card scrolls to its steps in the guide and marks the heading (`GUIDED_CLIENTS`), because the steps say what is needed first.

## Chat

`python/max_ultra/chat.py` holds the chat page of the main panel; `python/max_ultra/agents.py` runs the agent. A segmented Log and Chat switch with two equal halves (`ModeSwitch`, the action-button height, `recessed_background` with the selected half in `selection_background`) sits in the top row after Refresh. Hide Panel is a small icon button at the end of the scene pills row, away from the close button. They show the journal or the chat in the panel's flexible area and remember the choice in `[panel] mode`. Search and Go to Latest belong to the journal and are hidden in chat. When a reply ends, fails or is stopped and no queued message follows (no signal between queued messages), the panel signals without sound and without taking the focus: if 3ds Max is not the active application, its main window's taskbar button flashes (`QApplication.alert` on the `qtmax` main window) until Max is activated; if the panel shows Log, a round `accent` dot (a quarter of the half's height, at least 5 px) appears in the top right corner of the Chat half, its tooltip says a reply finished, and opening Chat clears it.

The chat field uses the journal's background and border with an 8 px radius. Its top row holds the agent picker (`ThemedComboBox`), History and New Chat; below a rule is the conversation, a scroll area without a horizontal scrollbar, and at the bottom the message box: a rounded `field_background` frame with the focus color as its border while it has focus, the input and Send inside it. The input grows from one to twelve lines, wrapped lines included, then scrolls; it takes at most 40% of the chat field's height, but six lines are always allowed. Enter sends, Shift+Enter starts a new line, Esc stops the agent and is never passed on (the panel closes on Esc). Up in an empty box recalls the last sent message, Up again an earlier one, Down goes back; typed text is never replaced. A clipboard with both text and a picture (Excel, Word) is pasted as text, unless the text is only an address (a picture copied in a browser). Before the paperclip, a viewport icon (`viewport-capture`, scan corners around a cube; tooltip: the active viewport only, not the screen) saves the active viewport as it is shown with `gw.getViewportDib()` on the main thread, without maximizing it or changing the view, selection or layout, as `viewport-<time>.png` in `chat/attachments` and adds it as a normal attachment; nothing is sent until Send, and a failure shows its reason in a tooltip at the button and in the log. It has the paperclip's size and is disabled in a read-only chat. A paperclip before the microphone attaches files; files dropped on the chat or pasted, and pasted pictures (saved as PNG in `chat/attachments` of the state folder), are attached too. Attached pictures show above the message box as small rounded previews (4.4 times the text size high, cropped to at most 1.9:1) with a round remove button in the corner; other files, and pictures Qt cannot read, show as removable pills. Both wrap onto more rows in a narrow panel. The agent receives their paths, always the original ones, so a texture it assigns stays where the user keeps it. The chat also keeps its own copy of each file up to 25 MB as `chat/attachments/file-<time>-<number>` (`copies` in the history entry), used for the preview and, once the original is gone, for Edit and Retry. Deleting a chat deletes its copies and moves its pasted pictures and viewport captures to the Recycle Bin, because a scene may use one; files another chat names stay, and chats dropped by the limit of 100 leave pasted pictures alone. The bubble shows only their names and small previews of attached pictures. Tool steps name the page or file a web or file tool opened, never a full local path. Each step shows its time at the right in muted type, and a finished reply ends with a wrapping row of small black pill badges with white type two points smaller, without separators, each with a themed hover card (rounded, dropdown background, bold title, muted lines) instead of the system tooltip: time, tokens (input, cached input and output in the tooltip), the price in US dollars when the agent reports one (Claude Code, at API rates; the tooltip says a subscription is not billed per message) and, from the second priced reply, the chat total. Codex reports tokens only, so its price is estimated from a table of OpenAI API prices per model (`CODEX_PRICES`) and shown with ≈; a model missing from the table shows tokens only. Times and the line are kept in the history. Under the message box a miniature row holds the model picker, the effort picker and the microphone: borderless, muted text, a hover background, one small height per size tier (16, 20, 24, 30 px), each picker as wide as its chosen entry. The row sits in the middle of its strip: the gap from the message box border above it equals the gap to the chat field border below it (4, 5, 7 and 9 px per tier), and the pickers' text and arrows and the microphone glyph share one center line. Auto keeps the agent's own model or effort; a picker with a single entry hides itself. The open list is as wide as its longest entry, up to the window's edge. OpenCode's model list comes from `opencode models --standalone` (one `provider/model` per line in OpenCode 2.6), run once per session as a hidden owned process on a worker thread with a 45-second timeout; local providers (Ollama, LM Studio, vLLM, llama.cpp) come first as `name (Ollama, local)`, others as `name (provider)`. A disabled Loading models... or No model list entry shows the state, with the reason in the tooltip, and Refresh Model List at the end reads the list again; lines that are not plain model ids, or that the command shim check would refuse, are skipped. OpenCode has no effort picker because its list reports no variants. The paperclip and Send stay inside the message box. Claude Code gets `--model` and `--effort`, Codex `-m` and `--effort`; each agent keeps its own last choice in the chat settings. Claude Code entries are aliases that follow the newest release; their labels name the version from a built-in table, replaced by the model the agent reports at the start of each run (`resolved_<agent>` in the chat settings), and Auto shows the version it opened last. Under the suggestions, the empty chat says in muted type two points smaller that the agent's own app has more features than this built-in chat. A reply that finished normally after three minutes or more gets a recessed support card under its stats line: the time it took, one sentence asking for support and the shared orange Donate button (icon only in the tiny tier). The card appears at most once in 15 minutes, tracked by `supportShownAt` in the chat settings, and is not kept in the history. A microphone button before Send focuses the input and presses Win+H, which opens Windows voice typing for it; no audio passes through the script. Each chat and its agent session are saved in `chat/chats/<id>.json` in the state folder after each reply, listed in `chat/index.json` (newest 100 kept), and the chat that was open is opened again when the panel starts; a 1.9 `chat/history.json` is moved in once. History opens a popup under its button in the dropdown colors with a rounded border, as wide as the chat field allows up to about 34 characters times the point size: a bold heading with the chat count, a search field once there are more than two chats that searches titles and messages (a chat found by its messages shows the found place instead of the agent), up to eight rows (title elided to one line, agent and time two points smaller and muted, the open chat on the selection color, a pencil and a bin icon on hover; the pencil turns the title into a text field in place, Enter or a click elsewhere keeps it, Esc does not, an empty name restores the automatic title) and a footer with a small red Clear History. Deleting one chat or all of them asks in a warning card inside the popup with a green Keep and a red Delete, and says that pasted pictures go to the Recycle Bin and the agents keep their own sessions. A chat whose session the agent no longer has (Claude Code `projects/*/<id>.jsonl`, Codex `sessions/**/*<id>.jsonl`, or a resume error) shows a recessed note above the message box with a small green Continue in New Chat (Continue in the tiny tier) and disables the message box; the new chat sends the old transcript as context with its first message. While the agent works, Send becomes a red Stop in the shared destructive style and the agent picker is disabled. Text typed meanwhile turns the button into Queue: Enter or a click adds the message to a recessed queue list above the message box, one row per message with Send Now (stops the running reply and sends this message next), Edit (back into the message box with its attachments) and a close button that removes it. After a reply that finished normally the next queued message is sent; Stop or an error leaves the queue waiting, and the button reads Send Queued while the box is empty. New Chat clears the queue.

An empty chat shows one muted sentence and four suggestion chips in two columns. Check the scene and Find missing textures only read the scene, so a click sends them at once. Sort objects into layers and Remove empty layers change the scene: a click shows an inline card in the warning colors that names the change, with a red Cancel and a green Yes, Change the Scene; only Yes sends. Each chip's tooltip holds the full prompt and whether it changes the scene. In notices and the empty sentence, AI Client Setup is a link that opens that window (local models for OpenCode, cloud agents otherwise) and web addresses open the browser. The agent choice is saved in `[chat] client`.

Your messages are right-aligned bubbles (button background, 10 px radius, at most 80% of the width). A reply starts with the agent's name in muted text. Its text is split into Markdown segments and fenced code segments. Markdown is imported by Qt (`QTextDocument.setMarkdown`, GitHub dialect, raw HTML not interpreted, no resources loaded) and restyled from the theme: text, `support_link` underlined links, inline code in Consolas on `recessed_background`, headings 1.45/1.25/1.1 times the text size, 135% line height, tables with `pane_border` cell borders and a `recessed_background` header. Only http, https and mailto links open. A code segment is a `recessed_background` frame with a 6 px radius, the language and Copy on its header row, and unwrapped Consolas text with a compact horizontal scrollbar when needed. Highlighting uses existing roles: keywords `accent`, strings `log_success`, numbers `log_warning`, comments italic `muted_text`, function names `log_info`, constants `log_system`; it knows Python, MAXScript, JavaScript and TypeScript, JSON, PowerShell and shell. Consecutive tool calls form one recessed list with a spinner, a green check or a red cross per call, the tool name in Consolas and its activity label; a failed call shows its first error line. Notices and errors use `StatusBanner`. While the agent runs, a spinner line says Thinking, Writing or Working in 3ds Max, followed by the time since the message was sent.

Pictures that a Max Ultra MCP step returns (viewport captures, window captures, renders) show under that step as previews 7.5 times the text size high; a click on any preview opens the file in the default viewer. Pictures from the agent's own file tools are not repeated. They are stored as `chat/pictures/shot-<time>-<number>`, named in the step's history entry and removed with their chat. While the end of the conversation is out of view, a round `arrow-down` button (20, 28, 34 or 38 px by size tier) floats centered over the bottom of the conversation and returns to the latest message; it takes no room in the layout.

A finished reply with text starts its badge row with a small muted copy icon (`copy_action`, icon only, the badge height) that copies the reply's Markdown; a user message has the same icon under its bubble at the right edge, always visible. The reply's icon does not appear while it is being written. A reply that failed, was stopped or could not start (agent missing, start error) gets a muted Retry icon (`rotate-ccw`) in the same row, which sends the message it answers again with its attachments that still exist, as a new message. A user message shows a muted Edit icon (`pencil`) before Copy; it puts the typed text and the attachments back in the message box without sending. A draft already in the box is kept: the message goes below it, selected, so one key replaces or removes it. Its tooltip says that sending adds a new message and the earlier conversation stays as it is. Retry and Edit are hidden in a read-only chat and while a reply runs. Saved chats keep the typed text (`message`) and whether a reply failed (`failed`). Right-clicks anywhere in the conversation, including tool steps and empty space, open one menu in the Skills window's rounded `SkillsMenu` style with only the items that apply: Copy (the selection, as plain text with table cells on their own lines), Copy Link, Copy Code, Copy Message, then Select All and Copy Chat (the conversation as Markdown: `**You**` and the agent's name before each message, dividers in italics, no steps, stats or notes). The message box menu has Cut, Copy, Paste and Select All with their shortcuts; Paste goes through the box's own paste, so files and pictures are still attached; a read-only chat drops Paste and disables Cut.  History, New Chat and Send show only icons, the confirmation buttons read Cancel and Yes, and the placeholder shortens to Ask the agent. On the warning card Cancel is red and Yes green, both smaller than the panel's buttons. Text sizes follow the journal's point size for the panel width (8 to 18 pt); code is half a point smaller, labels one or two points smaller. Fonts are set through style sheets, because the shared window style sheet overrides `setFont()`. Streaming re-renders only the last segment at most every 50 ms, and existing segment widgets are kept while the reply grows, so text does not flicker. The view follows new text only while it is scrolled to the bottom.

QTextBrowser was chosen over Qt WebEngine: both exist in 3ds Max 2022 (PySide2) and 2027 (PySide6), but WebEngine starts a Chromium process, needs initialization before the application exists, and would not share the panel's Qt styling. QTextBrowser renders identically in every supported version.

The agent is a hidden process started suspended and placed in a kill-on-close job before it resumes, the same way as other helpers, so Stop and closing the script end it together with the MCP stdio server it started. The prompt goes through standard input, never a command line. Reader threads put parsed events in a queue; a 50 ms Qt timer on the main thread is the only consumer, so 3ds Max is never touched from another thread. Claude Code runs as `claude -p --output-format stream-json --verbose --include-partial-messages --permission-mode auto --allowedTools mcp__max-ultra-mcp`, the automatic permission mode of an interactive session, so web pages, web search, file reading and commands work without prompts while risky actions are refused with a short system prompt naming this 3ds Max process, and later messages add `--resume` with the session id. Codex runs as `codex exec --json --web-search live --approve-for-me` (a follow-up uses `codex exec resume` with `--approvals-reviewer auto-review`), so web search, pages, commands and attached pictures (`--image`) work without prompts. An older Codex, such as 0.167, does not know `--web-search`, `--effort` and `--approvals-reviewer` and stops before the request; the chat then starts it once more with the same settings as `-c` config values and remembers this for that program. When an agent reports that nobody is signed in, the notice has a **Sign in here** link that starts the agent's own sign-in command (`claude auth login`, `codex login`, `opencode auth login`) by full path in a console window; the account page opens in the browser and the panel never sees the account. The command-line Codex is also found inside the Codex desktop app package and its `OpenAI\Codex\bin` folder, newest first. When the model in the user's Codex config is missing from Codex's own model list (an app-only model a ChatGPT account cannot use from the command line), the first listed model is passed with `-m`. Codex web, shell and picture handling were checked with a real run outside Max; its Max Ultra MCP calls need the connection from AI Client Setup. The OpenCode (`opencode run --format json`) adapter has been tested with recorded output only. The conversation lives in memory for the 3ds Max session.

## Rules for every new window, page or control

Check each new piece of interface against these rules before it is reported as done. They were broken once in the chat and are easy to miss when a view is built from scratch.

- **Everything scales with the window.** Text, icons, button heights, paddings, radii and spacing follow the tier table in Responsive main panel, including the smallest tier below 350 px: a narrow window shows more information in smaller type, never the normal-size controls cut off. A new view takes the panel's size tier (`set_controls`, `set_points` or an equivalent) and is checked at 240, 300, 420, 760 and 1800 px wide.
- **Fonts go through style sheets.** The shared window style sheet overrides `setFont()` and `QTextDocument.setDefaultFont()`, so a size that only goes through them looks right at 11 pt and wrong everywhere else.
- **Nothing is clipped or wraps by accident.** Rows that cannot fit move to their own line or drop to icons, button labels shorten, grids drop to one column, and placeholders stay on one line.
- **No grey buttons on a colored surface.** On a warning, success, error or other tinted card, buttons use colored styles: green (`INSTALL_STYLE`) to go ahead, red (`DESTRUCTIVE_STYLE`) to cancel or delete. Buttons inside a card are smaller than the panel's action buttons.
- **Reuse before inventing.** Use the shared controls, roles and styles of the existing windows; a new color or size needs a reason.
- **Look at it.** Take screenshots in at least the narrowest and a normal width, in a dark and a light theme, and compare them with the existing windows before calling the work finished.
- A window's minimum height comes from its content, not a fixed number: the panel sets it from its header, footer and the shown log or chat (toolbar, message box with its rows and about two lines of conversation) after every size-tier change and mode switch.

## Where to make changes

| File or symbol | Responsibility |
| --- | --- |
| `python/max_ultra/widgets.py: STYLE` | Shared Qt style rules, rounding, responsive style selectors |
| `Panel.update_compact_layout()` | Main-panel button, icon, label, margin and scrollbar sizes |
| `Panel.update_journal_density()` | Log font size and base row height |
| `ActionButton`, `JournalDelegate`, `JournalView` | Custom icon/text rendering and journal layout |
| `Window`, `LoadingOverlay` | Common window behavior and the document loading veil |
| `python/max_ultra/dialogs.py` | Settings, AI setup, skill help and the shared skill document browser |
| `python/max_ultra/chat.py`, `python/max_ultra/agents.py` | Chat page, Markdown and code rendering, the background agent and its adapters |
| `python/max_ultra/skills_window.py` | Skills cards, filter chips, catalog loading, automatic updates and the details window |
| `python/max_ultra/qt.py` | Qt compatibility, native shadow and keyboard integration |
| `python/max_ultra/themes.py`, `assets/themes/` | Theme loading, named colors and live application |
| `tests/qt-ui-fixture.py` | Breakpoint transitions, icons, journal behavior and sizing |
| `tests/qt-dialog-fixture.py` | Dialog layouts, opacity, skill cards and the details window |
| `tests/qt-chat-fixture.py`, `tests/chat-agent-test.py` | Chat rendering, mode switch, message box, agent events, Stop and failures |
| `tests/qt-community-fixture.py` | Skills catalog, cached opening, automatic updates, busy states and the import report |

Verify changes in both PySide2 and PySide6. Test shrinking after enlargement, theme switching, visible scrollbars, long messages, DPI scaling and keyboard interaction. Standalone Qt fixture results do not replace real-Max checks of ownership, focus, modal dialogs and multi-monitor behavior. Keep required runtime assets in `maxpkg-files.txt` when adding new files.

The main panel uses its smallest control tier below 350 logical pixels: 24-pixel action height, 14-pixel icons, 8-point journal text and a 7-pixel scrollbar. At 350 pixels and above the existing normal/large tiers remain unchanged. Skills document padding is independent of this main-panel breakpoint.
