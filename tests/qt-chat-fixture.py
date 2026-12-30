# Chat page of the panel with a scripted agent: Markdown, code, tool steps, mode switch and the growing message box.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from max_ultra.qt import QtWidgets, QtCore, QtGui, Qt
from max_ultra import themes
from max_ultra import chat
from max_ultra.chat import split_markdown, tokenize, MarkdownSegment, CodeSegment, ToolSteps, UserMessage
from max_ultra.journal import Journal
from max_ultra.settings import Settings
from max_ultra.widgets import Panel

REPLY = "Done. **Table** created:\n\n| Object | Size |\n|---|---|\n| Top | 1.2 m |\n\n```maxscript\nfor o in selection do o.wirecolor = color 150 110 70 -- wood\n```\n\nSee [the site](https://3dground.net) and `max_render_start`."


class ScriptedRun:
    """Stands in for AgentRun: the same poll() contract, with no process."""
    started = []

    def __init__(self, adapter, executable, prompt, session, system, cwd, launcher=None):
        ScriptedRun.started.append((prompt, session, system))
        ScriptedRun.adapters = getattr(ScriptedRun, "adapters", []) + [adapter]
        self.adapter = types.SimpleNamespace(session="synthetic-session")
        self.finished = False
        self.stopped = False
        self.queue = [{"kind": "session", "id": "synthetic-session"}, {"kind": "thinking"},
                      {"kind": "tool", "id": "1", "name": "max_create_box", "detail": "Table top"},
                      {"kind": "tool_done", "id": "1", "ok": True, "detail": ""},
                      {"kind": "tool", "id": "2", "name": "max_material_assign", "detail": "Oak"},
                      {"kind": "tool_done", "id": "2", "ok": False, "detail": "Material not found"},
                      {"kind": "text", "text": REPLY[:40]}, {"kind": "text", "text": REPLY[40:]},
                      {"kind": "done", "ok": True, "error": "", "usage": {"input": 300, "cached": 15000, "output": 420, "cost": 0.042}}]

    def poll(self):
        if self.stopped:
            self.finished = True
            return [{"kind": "done", "ok": False, "stopped": True, "error": ""}]
        events, self.queue = self.queue[:3], self.queue[3:]
        self.finished = not self.queue
        return events

    def stop(self):
        self.stopped = True


def pump(application, view, count=20):
    for _ in range(count):
        view.tick()
        application.processEvents()


def options_row_metrics(view):
    """Visible gaps above and below the row under the message box, and how far each control's ink is off the row's center line."""
    field = view.field
    shown = [widget for widget in (view.model_picker, view.effort_picker, view.mic_button) if widget.isVisibleTo(view)]
    rects = [QtCore.QRect(widget.mapTo(field, QtCore.QPoint(0, 0)), widget.size()) for widget in shown]
    top = min(rect.top() for rect in rects)
    bottom = max(rect.bottom() for rect in rects)
    composer_bottom = view.composer.mapTo(field, QtCore.QPoint(0, view.composer.height() - 1)).y()
    above = top - composer_bottom - 1
    below = (field.height() - 1) - bottom - 1
    image = field.grab().toImage()
    ratio = image.devicePixelRatio() or 1.0
    background = image.pixelColor(int(2 * ratio), int((composer_bottom + 2) * ratio))
    center = (top + bottom + 1) / 2.0
    offsets = []
    for rect in rects:
        if rect.height() != bottom - top + 1:
            offsets.append(99.0)
        inked = []
        for y in range(rect.top(), rect.bottom() + 1):
            for x in range(rect.left() + 1, rect.right()):
                color = image.pixelColor(int(x * ratio), int(y * ratio))
                if abs(color.red() - background.red()) + abs(color.green() - background.green()) + abs(color.blue() - background.blue()) > 90:
                    inked.append(y)
                    break
        offsets.append(((min(inked) + max(inked) + 1) / 2.0 - center) if inked else 99.0)
    return above, below, offsets


def run():
    application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    # Fenced code is split from prose; an unclosed fence while streaming stays code.
    assert [segment[0] for segment in split_markdown("a\n\n```py\nx = 1\n```\nb")] == ["markdown", "code", "markdown"]
    assert split_markdown("text\n```python\nprint(1)")[-1] == ("code", "print(1)", "python")
    assert split_markdown("~~~\nraw\n~~~")[0] == ("code", "raw", "")
    roles = {line[start:start + length]: role for line in ["for o in selection do print \"x\" -- note"] for start, length, role in tokenize(line, "maxscript")}
    assert roles["for"] == "keyword" and roles["selection"] == "constant" and roles["\"x\""] == "string" and roles["-- note"] == "comment"
    roles = {"def x(): return 'a#b'  # c"[start:start + length]: role for start, length, role in tokenize("def x(): return 'a#b'  # c", "py")}
    assert roles["def"] == "keyword" and roles["'a#b'"] == "string" and roles["# c"] == "comment" and roles["x"] == "function"
    assert tokenize("anything", "unknown-language") == []

    folder = Path(tempfile.mkdtemp())
    journal = Journal(folder / "journal.sqlite3")
    saved = {}
    callback = lambda *args, **kwargs: None
    settings = types.SimpleNamespace(get=lambda section, key, default="": saved.get(section, {}).get(key, default) if key in ("current", "model_opencode") else default,
                                     boolean=lambda section, key, default=False: default)
    client = types.SimpleNamespace(root=ROOT, version="Qt preview", journal=journal, status="ok", disposed=True, integration=None,
        ai_status=lambda: ("Claude Code | MCP Ready", "ready"), refresh_agents=callback, donate=callback, show_onboarding=callback,
        reconnect=callback, reconnect_and_refresh=callback, close=callback, show_skills=callback, show_settings=callback, show_about=callback,
        hide_panel=callback, show_panel=callback, storage_failure=callback, settings=settings,
        save_setting=lambda section, values: saved.setdefault(section, {}).update(values) or True,
        client_state=lambda identifier: "configured", instance_id="max-2027-pid-4242-1", state_directory=folder, log=callback,
        scene_context="PID 4242 | Scene untitled | Objects 0 | Selection 0", scene_path="")
    opened = []
    onboarding = types.SimpleNamespace(mode="cloud")
    onboarding.toggle_mode = lambda: setattr(onboarding, "mode", "local" if onboarding.mode == "cloud" else "cloud")
    client.dialogs = {"onboarding": onboarding}
    client.show_onboarding = lambda: opened.append("local" if view.client_id == "opencode" else "cloud")
    original_run, original_find = chat.AgentRun, chat.find_executable
    chat.AgentRun = ScriptedRun
    # Tests never flash the taskbar.
    chat.flash_taskbar = lambda widget: None
    # Tests never run the real OpenCode to list its models.
    listing_starts = []
    original_listing_start = chat.OPENCODE_MODELS.start
    chat.OPENCODE_MODELS.start = lambda *args, **kwargs: listing_starts.append(True) or True
    chat.OPENCODE_MODELS.state, chat.OPENCODE_MODELS.models, chat.OPENCODE_MODELS.error = "ready", ["ollama/qwen3:8b", "openai/gpt-6.1-sol"], ""
    # Tests never look at the real agents' session folders.
    unknown_session = classmethod(lambda cls, session: None)
    original_exists = {adapter: adapter.__dict__.get("session_exists") for adapter in chat.ADAPTERS}
    for adapter in chat.ADAPTERS:
        adapter.session_exists = unknown_session
    try:
        panel = Panel(client, None)
        panel.resize(760, 860)
        panel.show()
        application.processEvents()
        assert panel.mode == "activity" and panel.log.isVisible() and not panel.chat.isVisible()
        panel.mode_switch.chips["chat"].click()
        application.processEvents()
        assert panel.mode == "chat" and panel.chat.isVisible() and not panel.log.isVisible()
        assert saved["panel"]["mode"] == "chat"
        view = panel.chat
        # The message box lives inside the chat field and grows with its lines, up to twelve in a tall panel.
        assert view.field.isAncestorOf(view.input)
        view.input.setPlainText("one")
        application.processEvents()
        single = view.input.height()
        view.input.setPlainText("one\ntwo\nthree")
        application.processEvents()
        assert view.input.height() > single
        view.input.setPlainText("\n".join(str(index) for index in range(20)))
        application.processEvents()
        spacing = view.input.fontMetrics().lineSpacing()
        lines_shown = lambda: (view.input.height() - 2 - 2 * view.input.document().documentMargin()) / spacing
        assert view.input.height() <= single * 13
        size = panel.size()
        for height, least, most in ((1500, 11.9, 12.1), (400, 1, 6.1)):
            panel.resize(size.width(), height)
            pump(application, view, 3)
            assert least <= lines_shown() <= most, (height, view.field.height(), lines_shown())
        panel.resize(size)
        pump(application, view, 3)
        # A missing client is a clear error in the conversation, and no process starts.
        chat.find_executable = lambda adapter: None
        view.input.setPlainText("Hello")
        view.send()
        banners = [widget for widget in view.messages[-1].parts if isinstance(widget, chat.StatusBanner)]
        assert banners and "was not found" in banners[0].text()
        # AI Client Setup in a notice is a link that opens that window on the agent's page.
        assert chat.SETUP_LINK in banners[0].label.text() and "claude.ai/download" in banners[0].label.text()
        assert themes.style("@support_link") in banners[0].label.text()
        banners[0].label.linkActivated.emit(chat.SETUP_LINK)
        assert opened == ["cloud"]
        # A missing sign-in offers a link that starts that agent's own sign-in, also after another agent was selected.
        signed_out = chat.link_text(chat.adapter_for("openai")().failure_hint("401 Unauthorized"))
        assert chat.SIGN_IN_LINK + "openai" in signed_out
        assert chat.SIGN_IN_LINK not in chat.link_text("Sign in here")
        sign_ins, original_sign_in = [], chat.start_sign_in
        chat.start_sign_in = lambda adapter, executable: sign_ins.append((adapter.identifier, executable))
        view.open_link(chat.SIGN_IN_LINK + "openai")
        assert sign_ins == []
        chat.find_executable = lambda adapter: adapter.executable + ".exe"
        view.open_link(chat.SIGN_IN_LINK + "openai")
        view.open_link(chat.SIGN_IN_LINK + "unknown")
        assert sign_ins == [("openai", "codex.exe")]
        chat.start_sign_in, chat.find_executable = original_sign_in, lambda adapter: None
        view.client_id = "opencode"
        view.open_setup()
        assert opened == ["cloud", "local"] and onboarding.mode == "local"
        view.client_id = "claudeCode"
        assert chat.SETUP_LINK in view.empty_label.text()
        assert view.run is None and not ScriptedRun.started
        # The failed reply offers Retry, which sends the same text once the agent is there; the text was not lost.
        failed = view.messages[-1]
        application.processEvents()
        assert failed.failed and failed.retry_button.isVisibleTo(view) and "same message" in failed.retry_button.toolTip()
        chat.find_executable = lambda adapter: "claude.exe"
        users_before = len([widget for widget in view.messages if isinstance(widget, UserMessage)])
        failed.retry_button.click()
        assert ScriptedRun.started[-1][0] == "Hello" and len([widget for widget in view.messages if isinstance(widget, UserMessage)]) == users_before + 1
        # While a reply runs neither Retry nor Edit is offered.
        assert not failed.retry_button.isVisibleTo(view) and not view.messages[0].actions_allowed
        pump(application, view)
        assert failed.retry_button.isVisibleTo(view) and view.messages[0].actions_allowed and not view.messages[-1].failed
        assert not view.messages[-1].retry_button.isVisibleTo(view)
        # A stopped reply can be retried too.
        view.input.setPlainText("Stop me")
        view.send()
        view.stop()
        pump(application, view)
        assert view.messages[-1].failed and view.messages[-1].retry_button.isVisibleTo(view)
        view.messages[-1].retry_button.click()
        assert ScriptedRun.started[-1][0] == "Stop me"
        pump(application, view)
        # Edit puts the text and attachments back without sending; a draft in the box is kept.
        attached = Path(tempfile.mkdtemp()) / "plan.txt"
        attached.write_text("plan", encoding="utf-8")
        view.attachments.add(attached)
        view.input.setPlainText("Use this plan")
        view.send()
        pump(application, view)
        sent = [widget for widget in view.messages if isinstance(widget, UserMessage)][-1]
        assert sent.message == "Use this plan" and sent.label.text().endswith("Attached: plan.txt")
        assert "new message" in sent.edit_button.toolTip() and "stays as it is" in sent.edit_button.toolTip()
        started = len(ScriptedRun.started)
        sent.edit_button.click()
        assert view.input.toPlainText() == "Use this plan" and [Path(path) for path in view.attachments.files] == [attached]
        assert len(ScriptedRun.started) == started
        view.attachments.take()
        view.input.setPlainText("My draft")
        sent.edit_button.click()
        assert view.input.toPlainText() == "My draft\n\nUse this plan" and view.input.textCursor().selectedText() == "Use this plan"
        sent.edit_button.click()
        assert [Path(path) for path in view.attachments.files] == [attached]
        view.input.clear()
        view.attachments.take()
        # Saved chats keep the typed text and the failed state.
        entries = view.history_entries()
        assert any(entry.get("message") == "Use this plan" for entry in entries) and any(entry.get("failed") for entry in entries)
        assert chat.strip_caption("Attached: plan.txt", [attached]) == "" and chat.strip_caption("Hi\n\nAttached: plan.txt", [attached]) == "Hi"
        # A read-only chat offers neither.
        view.set_read_only("Gone.")
        assert not failed.retry_button.isVisibleTo(view) and not sent.actions_allowed
        view.set_read_only("")
        assert failed.retry_button.isVisibleTo(view) and sent.actions_allowed
        # The viewport button attaches the active viewport as a picture, like any attachment, and sends nothing.
        captured, original_capture = [], chat.capture_viewport
        def fake_capture(path):
            captured.append(Path(path))
            image = QtGui.QImage(64, 40, QtGui.QImage.Format_RGB32)
            image.fill(0xff3a6ea5)
            image.save(str(path), "PNG")
        chat.capture_viewport = fake_capture
        try:
            started = len(ScriptedRun.started)
            assert view.composer_actions.indexOf(view.viewport_button) == view.composer_actions.indexOf(view.attach_button) - 1
            assert "viewport" in view.viewport_button.toolTip() and "not the screen" in view.viewport_button.toolTip()
            view.viewport_button.click()
            assert len(captured) == 1 and captured[0].name.startswith("viewport-") and captured[0].suffix == ".png"
            assert [Path(path) for path in view.attachments.files] == captured and len(ScriptedRun.started) == started
            def broken(path):
                raise RuntimeError("no viewport")
            chat.capture_viewport = broken
            view.viewport_button.click()
            assert [Path(path) for path in view.attachments.files] == captured
            view.attachments.take()
            view.set_read_only("Gone.")
            assert not view.viewport_button.isEnabled()
            view.set_read_only("")
            assert view.viewport_button.isEnabled()
            # It fits a narrow panel: the three buttons stay inside the message box and the input keeps room.
            for width in (240, 300, 760, 1800):
                panel.resize(width, 900 if width >= 1800 else 640)
                application.processEvents()
                box = view.composer.rect()
                for button in (view.viewport_button, view.attach_button, view.send_button):
                    assert box.contains(QtCore.QRect(button.mapTo(view.composer, QtCore.QPoint(0, 0)), button.size())), (width, button.text())
                assert view.viewport_button.size() == view.attach_button.size() and view.input.width() >= 60, (width, view.input.width())
            panel.resize(760, 640)
            application.processEvents()
        finally:
            chat.capture_viewport = original_capture
        # A finished reply flashes Max on the taskbar when Max is in the background and marks Chat while the log shows.
        flashes, active = [], [False]
        original_active, original_flash = chat.max_is_active, chat.flash_taskbar
        chat.max_is_active = lambda: active[0]
        chat.flash_taskbar = lambda widget: flashes.append(widget)
        try:
            panel.set_mode("activity")
            view.input.setPlainText("Work while I look away")
            view.send()
            assert not flashes and not panel.mode_switch.dot.isVisibleTo(panel)
            # Queued messages run on without a signal in between; one signal when the queue is done.
            view.input.setPlainText("Then this")
            view.send_or_stop()
            assert view.queue.items
            pump(application, view, 40)
            assert ScriptedRun.started[-1][0] == "Then this" and not view.queue.items and len(flashes) == 1
            dot = panel.mode_switch.dot
            assert dot.isVisibleTo(panel) and "reply finished" in panel.mode_switch.chips["chat"].toolTip()
            chip = panel.mode_switch.chips["chat"]
            assert chip.rect().contains(dot.geometry()) and dot.width() == dot.height() >= 5
            panel.mode_switch.chips["chat"].click()
            application.processEvents()
            assert not dot.isVisibleTo(panel)
            # Max active and the chat shown: nothing to signal. A stopped reply signals too.
            active[0] = True
            view.input.setPlainText("Quiet")
            view.send()
            pump(application, view)
            assert len(flashes) == 1 and not dot.isVisibleTo(panel)
            active[0] = False
            view.input.setPlainText("Stop it")
            view.send()
            view.stop()
            pump(application, view)
            assert len(flashes) == 2 and not dot.isVisibleTo(panel)
        finally:
            chat.max_is_active, chat.flash_taskbar = original_active, original_flash
        # A read-only suggestion is sent at once; one that changes the scene asks first and Cancel sends nothing.
        view.new_chat()
        started = len(ScriptedRun.started)
        changing = [item for item in chat.SUGGESTIONS if item[2]][0]
        view.suggestions[chat.SUGGESTIONS.index(changing)].click()
        assert view.confirm.isVisible() and "changes the open scene" in view.confirm_text.text() and len(ScriptedRun.started) == started
        view.confirm_no.click()
        assert not view.confirm.isVisible() and len(ScriptedRun.started) == started
        view.suggestions[chat.SUGGESTIONS.index(changing)].click()
        view.confirm_yes.click()
        assert ScriptedRun.started[-1][0] == changing[1]
        pump(application, view)
        reading = [item for item in chat.SUGGESTIONS if not item[2]][0]
        view.new_chat()
        view.suggestions[chat.SUGGESTIONS.index(reading)].click()
        assert ScriptedRun.started[-1][0] == reading[1] and "Do not change anything" in reading[1]
        pump(application, view)
        view.new_chat()
        view.input.setPlainText("Create a table")
        view.send()
        assert view.send_button.text() == "Stop" and not view.picker.isEnabled()
        prompt, session, system = ScriptedRun.started[-1]
        assert prompt == "Create a table" and session == "" and "3ds Max 2027" in system
        pump(application, view)
        assert view.session == "synthetic-session" and view.send_button.text() == "Send" and view.run is None
        message = view.messages[-1]
        steps = [part for part in message.parts if isinstance(part, ToolSteps)][0]
        assert [row[0].state for row in steps.rows.values()] == ["ok", "failed"]
        assert steps.rows["2"][3].text() == "Material not found"
        segments = message.findChildren(MarkdownSegment)
        codes = message.findChildren(CodeSegment)
        assert len(codes) == 1 and codes[0].language == "maxscript" and codes[0].source.startswith("for o in selection")
        document = segments[0].document()
        tables = [frame for frame in document.rootFrame().childFrames() if isinstance(frame, QtGui.QTextTable)]
        assert tables and tables[0].format().border() == 1
        assert tables[0].cellAt(0, 0).format().background().color().name() == themes.style("@recessed_background")
        links = []
        block = segments[-1].document().begin()
        while block.isValid():
            iterator = block.begin()
            while not iterator.atEnd():
                if iterator.fragment().charFormat().isAnchor():
                    links.append(iterator.fragment().charFormat().foreground().color().name())
                iterator += 1
            block = block.next()
        # No default Qt blue: links use the theme's link color.
        assert links and set(links) == {themes.style("@support_link")}
        # The next message resumes the same agent session.
        view.input.setPlainText("And chairs")
        view.send()
        assert ScriptedRun.started[-1][1] == "synthetic-session"
        view.stop()
        pump(application, view)
        assert any(isinstance(part, QtWidgets.QLabel) and part.text() == "Stopped." for part in view.messages[-1].parts)
        # Theme changes recolor code and Markdown that are already shown.
        for identifier in ("forest", "graphite"):
            themes.select(identifier)
            themes.apply_all([panel])
            view.apply_theme()
            application.processEvents()
            assert codes[0].highlighter.formats["keyword"].foreground().color().name() == themes.style("@accent")
        # Each reply says how long it took, its tokens and price; each step its own time; the chat total from the second reply.
        replies = [widget for widget in view.messages if isinstance(widget, chat.AssistantMessage) and widget.stats.isVisibleTo(view)]
        text = replies[0].stats_text()
        assert replies and " s" in text and "15.7k tokens" in text and "$0.042" in text and "\u00b7" not in text
        badges = replies[0].badges
        assert len(badges) == 3 and all(badge.height() == badges[0].height() for badge in badges)
        assert "subscription" in " ".join(badges[2].tip_lines)
        # Hovering a badge shows the chat's own tooltip card with a title and lines.
        badges[1].enterEvent(QtGui.QEnterEvent(QtCore.QPointF(2, 2), QtCore.QPointF(2, 2), QtCore.QPointF(2, 2)))
        tip = chat.hover_tip()
        assert tip.isVisible() and tip.title.text() == "Tokens" and "Cached input" in tip.body.text()
        badges[1].leaveEvent(QtCore.QEvent(QtCore.QEvent.Leave))
        assert not tip.isVisible()
        assert "\u2248$0.004" in chat.reply_stats(1, {"input": 1, "cached": 0, "output": 1, "cost": 0.004, "approximate": True}, None, "gpt-6-luna")
        assert "chat $0.084" in chat.reply_stats(2, {"input": 1, "cached": 0, "output": 1, "cost": 0.042}, 0.084)
        saved_line = chat.reply_badges(5, {"input": 1000, "cached": 0, "output": 1000, "cost": None, "saved": 0.0014})
        assert saved_line[-1][0].startswith("saved") and "local model" in saved_line[-1][1]
        steps = [part for part in replies[0].parts if isinstance(part, chat.ToolSteps)][0]
        assert all(clock.text().endswith(" s") for clock in steps.clocks.values())
        assert chat.format_seconds(72) == "1 min 12 s" and chat.format_tokens(1500) == "1.5k" and chat.format_cost(0.0004) == "<$0.001"
        # A long reply asks for support once, with the orange Donate button; a short one or a second one within the hour does not.
        donated = []
        client.donate = lambda: donated.append(True)
        stored_support = {}
        original_setting = view.setting
        view.setting = lambda key, default="": stored_support.get(key, default) if key == "supportShownAt" else original_setting(key, default)
        original_save = client.save_setting
        client.save_setting = lambda section, values: stored_support.update(values) or original_save(section, values)
        chat.SUPPORT_AFTER_SECONDS = 0
        try:
            for attempt in range(2):
                view.input.setPlainText("Long task " + str(attempt))
                view.send_or_stop()
                pump(application, view)
            notes = [part for widget in view.messages if isinstance(widget, chat.AssistantMessage) for part in widget.parts if isinstance(part, chat.SupportNote)]
            assert len(notes) == 1 and "support" in notes[0].label.text() and "supportShownAt" in stored_support
            notes[0].button.click()
            assert donated == [True]
        finally:
            chat.SUPPORT_AFTER_SECONDS = 180
            view.setting = original_setting
            client.save_setting = original_save
        # The conversation survives a restart: a new chat view shows it and resumes the same agent session.
        saved_session = view.session
        saved_count = len(view.messages)
        assert saved_count and view.chat_id and (folder / "chat" / "chats" / (view.chat_id + ".json")).is_file()
        assert not (folder / "chat" / "history.json").exists() and saved["chat"]["current"] == view.chat_id
        restored = chat.ChatView(client, None)
        assert len(restored.messages) == saved_count and restored.session == saved_session and not restored.empty.isVisible()
        assert any(isinstance(widget, chat.AssistantMessage) and "Table" in widget.plain_text() for widget in restored.messages)
        assert any(isinstance(part, chat.ToolSteps) and part.rows for widget in restored.messages if isinstance(widget, chat.AssistantMessage) for part in widget.parts)
        assert any("tokens" in widget.stats_text() for widget in restored.messages if isinstance(widget, chat.AssistantMessage))
        assert any(clock.text().endswith(" s") for widget in restored.messages if isinstance(widget, chat.AssistantMessage)
                   for part in widget.parts if isinstance(part, chat.ToolSteps) for clock in part.clocks.values())
        assert restored.chat_id == view.chat_id
        restored.dispose()
        restored.deleteLater()
        # Copy buttons and the conversation's menu put exactly the right text on the clipboard; the user's clipboard comes back.
        clipboard = QtWidgets.QApplication.clipboard()
        kept_clipboard = clipboard.mimeData()
        kept_clipboard = {fmt: bytes(kept_clipboard.data(fmt)) for fmt in kept_clipboard.formats()} if kept_clipboard is not None else {}
        labels = lambda menu: [item.text() for item in menu.actions() if not item.isSeparator()]
        pick = lambda menu, label: [item for item in menu.actions() if item.text() == label][0].trigger()
        try:
            answer = [widget for widget in view.messages if isinstance(widget, chat.AssistantMessage) and "Table" in widget.plain_text()][-1]
            user = [widget for widget in view.messages if isinstance(widget, UserMessage)][-1]
            assert not answer.copy_button.isHidden() and answer.copy_button.height() == answer.badges[0].height() or answer.copy_button.height() >= 14
            answer.copy_button.click()
            assert clipboard.text() == answer.plain_text() and "```maxscript" in clipboard.text() and "Material not found" not in clipboard.text()
            assert answer.copy_button.text() == "Copied" and answer.stats_layout.indexOf(answer.copy_button) == 0
            # Copy and Edit stay visible under the bubble, without hovering.
            assert not user.copy_button.isHidden() and not user.edit_button.isHidden()
            assert user.copy_button.geometry().top() >= user.bubble.geometry().bottom() and user.copy_button.geometry().right() == user.bubble.geometry().right()
            user.copy_button.click()
            assert clipboard.text() == user.label.text()
            # No copy while a reply is still being written, and none for a reply without text.
            writing = chat.AssistantMessage(ROOT, "Claude Code")
            writing.set_running(True)
            writing.add_text("Half an answer")
            writing.update_stats_row()
            assert writing.copy_button.isHidden()
            writing.finish(True)
            assert not writing.copy_button.isHidden()
            silent = chat.AssistantMessage(ROOT, "Claude Code")
            silent.finish(True)
            assert silent.copy_button.isHidden() and silent.stats.isHidden()
            # Agent text: Copy (the selection), Copy Message, Select All, Copy Chat; over a link also Copy Link.
            segments = [widget for part in answer.parts if isinstance(part, chat.TextPart) for widget in part.widgets]
            markdown = segments[0]
            markdown.selectAll()
            point = markdown.viewport().mapToGlobal(QtCore.QPoint(2, 2))
            menu = view.build_context_menu(markdown.viewport(), point)
            assert labels(menu) == ["Copy", "Copy Message", "Select All", "Copy Chat"]
            assert all(item.icon().isNull() is False for item in menu.actions() if not item.isSeparator())
            pick(menu, "Copy")
            assert clipboard.text() and clipboard.text() in markdown.toPlainText()
            pick(menu, "Copy Message")
            assert clipboard.text() == answer.plain_text()
            menu.deleteLater()
            linked = [widget for widget in segments if isinstance(widget, chat.MarkdownSegment) and "the site" in widget.toPlainText()][0]
            found = linked.document().find("the site")
            cursor = QtGui.QTextCursor(linked.document())
            cursor.setPosition(found.selectionStart() + 2)
            spot = linked.cursorRect(cursor).center()
            menu = view.build_context_menu(linked.viewport(), linked.viewport().mapToGlobal(spot))
            assert "Copy Link" in labels(menu) and "Copy" not in labels(menu)
            pick(menu, "Copy Link")
            assert clipboard.text() == "https://3dground.net"
            menu.deleteLater()
            # A code block adds Copy Code; tool steps and empty space offer only what applies there.
            code = [widget for widget in segments if isinstance(widget, chat.CodeSegment)][0]
            menu = view.build_context_menu(code.editor.viewport(), code.editor.viewport().mapToGlobal(QtCore.QPoint(3, 3)))
            assert labels(menu) == ["Copy Code", "Copy Message", "Select All", "Copy Chat"]
            pick(menu, "Copy Code")
            assert clipboard.text() == code.source and "wirecolor" in clipboard.text()
            pick(menu, "Select All")
            assert code.editor.textCursor().selectedText().replace("\u2029", "\n") == code.source
            menu.deleteLater()
            steps = [part for part in answer.parts if isinstance(part, chat.ToolSteps)][0]
            menu = view.build_context_menu(steps, steps.mapToGlobal(QtCore.QPoint(3, 3)))
            assert labels(menu) == ["Copy Message", "Copy Chat"]
            menu.deleteLater()
            menu = view.build_context_menu(view.content, view.content.mapToGlobal(QtCore.QPoint(1, 1)))
            assert labels(menu) == ["Copy Chat"]
            pick(menu, "Copy Chat")
            whole = clipboard.text()
            assert whole.startswith("**You**") and "**Claude Code**" in whole and answer.plain_text() in whole and user.label.text() in whole
            assert "Material not found" not in whole and "tokens" not in whole
            menu.deleteLater()
            # A user message: Copy Message and Select All of its text.
            menu = view.build_context_menu(user.label, user.label.mapToGlobal(QtCore.QPoint(2, 2)))
            assert labels(menu) == ["Copy Message", "Select All", "Copy Chat"]
            pick(menu, "Select All")
            assert user.label.selectedText() == user.label.text()
            pick(menu, "Copy Message")
            assert clipboard.text() == user.label.text()
            menu.deleteLater()
            menu = view.build_context_menu(user.label, user.label.mapToGlobal(QtCore.QPoint(2, 2)))
            assert labels(menu) == ["Copy", "Copy Message", "Select All", "Copy Chat"]
            menu.deleteLater()
            # The message box: Cut, Copy, Paste, Select All; Paste still attaches files instead of typing paths.
            view.input.setPlainText("hello there")
            view.input.selectAll()
            menu = view.input.edit_menu(ROOT)
            assert labels(menu) == ["Cut", "Copy", "Paste", "Select All"]
            pick(menu, "Copy")
            assert clipboard.text() == "hello there"
            menu.deleteLater()
            attachment = folder / "pasted-from-menu.txt"
            attachment.write_text("notes", encoding="utf-8")
            data = QtCore.QMimeData()
            data.setUrls([QtCore.QUrl.fromLocalFile(str(attachment))])
            clipboard.setMimeData(data)
            view.input.setPlainText("")
            menu = view.input.edit_menu(ROOT)
            assert [item.isEnabled() for item in menu.actions() if not item.isSeparator()] == [False, False, True, False]
            pick(menu, "Paste")
            assert [Path(path).name for path in view.attachments.files] == ["pasted-from-menu.txt"] and view.input.toPlainText() == ""
            view.attachments.take()
            menu.deleteLater()
            # A read-only chat from the history keeps the menu without anything that edits.
            view.input.setPlainText("draft")
            view.input.selectAll()
            view.set_read_only("Claude Code no longer has this conversation.")
            menu = view.input.edit_menu(ROOT)
            assert "Paste" not in labels(menu) and not [item for item in menu.actions() if item.text() == "Cut"][0].isEnabled()
            menu.deleteLater()
            assert "Copy Chat" in labels(view.build_context_menu(view.content, view.content.mapToGlobal(QtCore.QPoint(1, 1))))
            view.set_read_only("")
            view.input.setPlainText("")
        finally:
            restored_data = QtCore.QMimeData()
            for fmt, payload in kept_clipboard.items():
                restored_data.setData(fmt, QtCore.QByteArray(payload))
            clipboard.setMimeData(restored_data)
        # New Chat keeps the old chat in History; a click there reopens it and the next message resumes its session.
        first_id = view.chat_id
        assert len(view.store.entries()) >= 1
        # The earlier parts of this test left more saved chats; keep only this one.
        for entry in view.store.entries():
            if entry["id"] != first_id:
                view.store.delete(entry["id"])
        assert len(view.store.entries()) == 1
        view.new_chat()
        assert view.chat_id == "" and not view.messages and len(view.store.entries()) == 1 and saved["chat"]["current"] == ""
        view.input.setPlainText("Make a chair\nwith four legs")
        view.send_or_stop()
        pump(application, view)
        second_id = view.chat_id
        assert second_id and second_id != first_id and [entry["id"] for entry in view.store.entries()] == [second_id, first_id]
        assert view.store.entries()[0]["title"] == "Make a chair" and view.store.entries()[0]["client"] == "claudeCode"
        view.show_history()
        application.processEvents()
        popup = view.history_popup
        assert popup.isVisible() and [row.entry["id"] for row in popup.rows] == [second_id, first_id]
        assert popup.rows[0].property("current") is True and popup.rows[1].property("current") is False
        assert popup.width() <= view.field.width() and "Claude Code" in popup.rows[0].meta.text() and popup.count.text() == "2 chats"
        assert not popup.search.isVisible() and not popup.rows[0].delete.isVisible()
        popup.choose(first_id)
        application.processEvents()
        assert not popup.isVisible() and view.chat_id == first_id and len(view.messages) == saved_count
        assert view.session == saved_session and not view.read_only and not view.resume_bar.isVisible() and saved["chat"]["current"] == first_id
        count = len(ScriptedRun.started)
        view.input.setPlainText("Continue")
        view.send_or_stop()
        pump(application, view)
        assert ScriptedRun.started[count][1] == saved_session and view.store.entries()[0]["id"] == first_id
        popup.show_for(view.history_button)
        popup.search.setText("chair")
        by_title = [row.entry["id"] for row in popup.rows if "snippet" not in row.entry]
        assert by_title == [second_id] and all("chair" in row.entry["snippet"].lower() for row in popup.rows if row.entry["id"] != second_id), [row.entry for row in popup.rows]
        popup.search.setText("nothing like this")
        assert not popup.rows and popup.empty.isVisible() and "match" in popup.empty.text()
        popup.hide()
        # A chat whose agent session is gone stays readable and goes on in a new chat that gets it as context.
        chat.adapter_for("claudeCode").session_exists = classmethod(lambda cls, session: False)
        view.open_chat(second_id)
        assert view.read_only and view.resume_bar.isVisible() and not view.input.isEnabled() and not view.send_button.isEnabled()
        assert "no longer has this conversation" in view.resume_label.text()
        chat.adapter_for("claudeCode").session_exists = unknown_session
        view.resume_button.click()
        assert not view.read_only and view.chat_id == "" and view.session == "" and "Make a chair" in view.context_note
        view.input.setPlainText("Go on")
        view.send_or_stop()
        pump(application, view)
        prompt, session, _ = ScriptedRun.started[-1]
        assert "Earlier conversation" in prompt and "Make a chair" in prompt and session == "" and view.context_note == ""
        third_id = view.chat_id
        assert len(view.store.entries()) == 3 and view.store.entries()[0]["id"] == third_id
        # Delete asks first inside the list and says the agents keep their own sessions; Keep cancels.
        popup.show_for(view.history_button)
        row = [row for row in popup.rows if row.entry["id"] == second_id][0]
        popup.ask_delete(row.entry)
        assert popup.confirm.isVisible() and "Recycle Bin" in popup.confirm_text.text() and "keep their own sessions" in popup.confirm_text.text() and "Make a chair" in popup.confirm_text.text()
        popup.keep_button.click()
        assert not popup.confirm.isVisible() and len(view.store.entries()) == 3
        popup.ask_delete(row.entry)
        popup.delete_button.click()
        assert second_id not in [entry["id"] for entry in view.store.entries()] and not (folder / "chat" / "chats" / (second_id + ".json")).exists()
        assert view.chat_id == third_id and len(popup.rows) == 2
        # Deleting the open chat empties the view; Clear History removes every chat after its own confirmation.
        popup.ask_delete([row for row in popup.rows if row.entry["id"] == third_id][0].entry)
        popup.delete_button.click()
        assert view.chat_id == "" and not view.messages and view.empty.isVisible()
        popup.ask_delete(None)
        assert popup.delete_button.text() == "Delete All" and "Delete all 1 chat " in popup.confirm_text.text()
        popup.delete_button.click()
        assert view.store.entries() == [] and not list((folder / "chat" / "chats").glob("*.json")) and popup.empty.isVisible()
        assert not popup.clear_button.isVisible() and "No saved chats" in popup.empty.text()
        popup.hide()
        # History keeps the newest chats up to its limit, and a 1.9 conversation becomes the first saved chat.
        limited = chat.ChatStore(folder / "limited", limit=3)
        for number in range(5):
            limited.save({"client": "openai", "session": "", "messages": [{"role": "user", "text": "Task %d" % number}]})
        assert [entry["title"] for entry in limited.entries()] == ["Task 4", "Task 3", "Task 2"] and len(list((folder / "limited" / "chats").glob("*.json"))) == 3
        legacy = folder / "legacy" / "history.json"
        legacy.parent.mkdir()
        legacy.write_text('{"version": 1, "client": "openai", "session": "abc-123", "messages": [{"role": "user", "text": "Old one"}]}', encoding="utf-8")
        migrated = chat.ChatStore(folder / "legacy")
        identifier = migrated.migrate(legacy)
        assert identifier and not legacy.exists() and migrated.entries()[0]["title"] == "Old one" and migrated.load(identifier)["session"] == "abc-123"
        (folder / "legacy" / "index.json").write_text("not json", encoding="utf-8")
        assert [entry["id"] for entry in migrated.entries()] == [identifier]
        assert chat.format_when(0, now=86400 * 400).endswith("1970") and chat.format_when(1000, now=1000).startswith("Today")
        # Suggestion chips are pills: the radius is half their height.
        assert all("border-radius:%dpx" % (chip.height() // 2) in chip.styleSheet() for chip in view.suggestions)
        # Messages written while the agent works wait in a queue: removable, sent one by one, paused by Stop.
        view.new_chat()
        started = len(ScriptedRun.started)
        view.input.setPlainText("First task")
        view.send_or_stop()
        assert view.busy() and view.send_button.text() == "Stop"
        for text in ("Second task", "Third task", "Fourth task"):
            view.input.setPlainText(text)
            assert view.send_button.text() == "Queue"
            view.input.submitted.emit()
        assert view.queue.items == ["Second task", "Third task", "Fourth task"] and view.queue.isVisible() and view.busy()
        view.queue.rows[1].remove_button.click()
        assert view.queue.items == ["Second task", "Fourth task"]
        pump(application, view, 3)
        assert ScriptedRun.started[-1][0] == "Second task" and view.queue.items == ["Fourth task"] and view.busy()
        view.send_or_stop()
        pump(application, view, 3)
        assert not view.busy() and view.queue.items == ["Fourth task"] and view.send_button.text() == "Send Queued"
        assert len(ScriptedRun.started) == started + 2
        view.send_or_stop()
        pump(application, view)
        assert ScriptedRun.started[-1][0] == "Fourth task" and not view.queue.items and not view.queue.isVisible()
        view.new_chat()
        # Edit takes a queued message back into the box with its files; Send Now stops the reply, sends that one next and the rest follows.
        note = folder / "queued-note.txt"
        note.write_text("size 40", encoding="utf-8")
        started = len(ScriptedRun.started)
        for text in ("Long task", "Alpha", "Beta", "Gamma"):
            view.input.setPlainText(text)
            if text == "Beta":
                view.attachments.add(note)
            view.send_or_stop()
        assert view.queue.items == ["Alpha", "Beta", "Gamma"] and view.busy()
        application.processEvents()
        for row in view.queue.rows:
            buttons = [row.send_button, row.edit_button, row.remove_button]
            sizes = [(button.size(), button.geometry(), row.rect()) for button in buttons]
            assert all(button.width() == button.height() and row.rect().contains(button.geometry()) for button in buttons), sizes
        view.queue.rows[1].edit_button.click()
        assert view.queue.items == ["Alpha", "Gamma"] and view.input.toPlainText() == "Beta" and view.attachments.files == [note] and view.busy()
        view.input.clear()
        view.attachments.take()
        view.queue.rows[1].send_button.click()
        assert view.queue.items == ["Gamma", "Alpha"] and view.run.stopped
        pump(application, view, 1)
        assert ScriptedRun.started[-1][0] == "Gamma" and view.queue.items == ["Alpha"] and view.busy()
        pump(application, view)
        assert [entry[0] for entry in ScriptedRun.started[started:]] == ["Long task", "Gamma", "Alpha"] and not view.queue.items and not view.busy()
        # The time runs beside Thinking, and Esc in the box stops the agent even with text in it.
        view.input.setPlainText("Another task")
        view.send_or_stop()
        running = view.messages[-1]
        assert running.clock_label.text() == ""
        running.started -= 75
        view.tick()
        assert running.clock_label.text() == "1 min 15 s" and not running.status.isHidden(), running.clock_label.text()
        view.input.setPlainText("A thought for later")
        press = lambda key, modifiers=Qt.NoModifier: application.sendEvent(view.input, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, key, modifiers))
        press(Qt.Key_Escape)
        assert view.run.stopped and view.input.toPlainText() == "A thought for later" and not view.queue.items
        pump(application, view, 3)
        assert not view.busy() and running.status.isHidden()
        press(Qt.Key_Escape)
        assert panel.isVisible() and view.input.toPlainText() == "A thought for later", "Esc without a running agent changes nothing"
        # Up brings back sent messages in an empty box only, Down goes the other way, typed text is never replaced.
        press(Qt.Key_Up)
        assert view.input.toPlainText() == "A thought for later"
        view.input.clear()
        seen = []
        for key in (Qt.Key_Up, Qt.Key_Up, Qt.Key_Up, Qt.Key_Down, Qt.Key_Down, Qt.Key_Down):
            press(key)
            seen.append(view.input.toPlainText())
        assert seen == ["Another task", "Alpha", "Gamma", "Alpha", "Another task", ""], seen
        press(Qt.Key_Up)
        view.input.insertPlainText(" again")
        press(Qt.Key_Up)
        assert view.input.toPlainText() == "Another task again"
        view.input.clear()
        # Text copied from Excel or Word arrives with a picture of itself and is pasted as text; a picture copied in a browser stays a picture.
        cells = QtCore.QMimeData()
        cells.setText("Wall\t120\nDoor\t90")
        cells.setImageData(QtGui.QImage(8, 8, QtGui.QImage.Format_RGB32))
        view.input.insertFromMimeData(cells)
        assert view.input.toPlainText() == "Wall\t120\nDoor\t90" and not view.attachments.files
        view.input.clear()
        web = QtCore.QMimeData()
        web.setText("https://example.com/chair.png")
        web.setImageData(QtGui.QImage(8, 8, QtGui.QImage.Format_RGB32))
        view.input.insertFromMimeData(web)
        assert view.input.toPlainText() == "" and len(view.attachments.files) == 1
        view.attachments.take()
        view.new_chat()
        # The chat keeps a copy of an attached file, the agent gets the original; the copy stands in once the original is gone.
        drawing = folder / "sofa.png"
        QtGui.QImage(40, 20, QtGui.QImage.Format_RGB32).save(str(drawing), "PNG")
        view.attachments.add(drawing)
        view.input.setPlainText("Model a green velvet sofa")
        view.send_or_stop()
        pump(application, view)
        sent = view.messages[0]
        copy = sent.copies[0]
        assert str(drawing) in ScriptedRun.started[-1][0] and copy.name not in ScriptedRun.started[-1][0]
        assert copy.parent == folder / "chat" / "attachments" and copy.read_bytes() == drawing.read_bytes() and sent.previews[0].path == copy
        view.edit_message(sent)
        view.send_or_stop()
        pump(application, view)
        assert view.messages[2].copies == [copy], "The same file is copied once"
        pasted_picture = QtCore.QMimeData()
        pasted_picture.setImageData(QtGui.QImage(8, 8, QtGui.QImage.Format_RGB32))
        view.input.insertFromMimeData(pasted_picture)
        pasted_only = view.attachments.files[0]
        view.send_or_stop()
        pump(application, view)
        sofa_chat = view.chat_id
        view.new_chat()
        drawing.unlink()
        view.open_chat(sofa_chat)
        assert view.messages[0].previews[0].valid() and view.messages[0].available_files() == [copy] and "sofa.png" in view.messages[0].label.text()
        # Rename: in place, kept by later replies and by reopening; an empty name brings the first message back.
        view.show_history()
        popup = view.history_popup
        application.processEvents()
        row = [row for row in popup.rows if row.entry["id"] == sofa_chat][0]
        height, updated = row.height(), row.entry["updated"]
        application.sendEvent(row, QtGui.QEnterEvent(QtCore.QPointF(5, 5), QtCore.QPointF(5, 5), QtCore.QPointF(5, 5)))
        assert row.rename.isVisible() and row.delete.isVisible() and row.rename.geometry().right() < row.delete.geometry().left() + 1
        row.rename.click()
        application.processEvents()
        assert row.editor.isVisible() and row.editor.text() == "Model a green velvet sofa" and row.height() == height and row.rect().contains(row.editor.geometry())
        assert row.editor.height() >= row.editor.fontMetrics().height() + 2 and row.editor.geometry().bottom() <= row.meta.geometry().top(), (row.editor.geometry(), row.meta.geometry())
        row.editor.setText("Client  sofa")
        application.sendEvent(row.editor, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
        application.processEvents()
        entry = [entry for entry in view.store.entries() if entry["id"] == sofa_chat][0]
        assert entry["title"] == "Client sofa" and entry["updated"] == updated and popup.isVisible() and view.chat_id == sofa_chat
        row = [row for row in popup.rows if row.entry["id"] == sofa_chat][0]
        row.start_rename()
        row.editor.setText("Not this")
        application.sendEvent(row.editor, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
        application.processEvents()
        assert popup.isVisible() and "Client sofa" in [row.entry["title"] for row in popup.rows]
        # Search looks into the messages too and shows the place it found.
        popup.search.setText("velvet")
        assert [row.entry["id"] for row in popup.rows] == [sofa_chat] and "velvet" in popup.rows[0].entry["snippet"] and "velvet" in popup.rows[0].meta.text()
        application.processEvents()
        clear = popup.search.findChild(QtWidgets.QToolButton)
        assert abs(clear.geometry().center().y() - popup.search.rect().center().y()) <= 1 and popup.search.rect().contains(clear.geometry()), (clear.geometry(), popup.search.rect())
        popup.search.setText("client velvet")
        assert [row.entry["id"] for row in popup.rows] == [sofa_chat]
        popup.search.setText("client")
        assert [row.entry["id"] for row in popup.rows] == [sofa_chat] and "snippet" not in popup.rows[0].entry
        popup.hide()
        view.input.setPlainText("And a table")
        view.send_or_stop()
        pump(application, view)
        view.new_chat()
        view.open_chat(sofa_chat)
        assert view.chat_name == "Client sofa" and view.store.entries()[0]["title"] == "Client sofa"
        view.rename_chat(sofa_chat, "")
        assert view.chat_name == "" and view.store.entries()[0]["title"] == "Model a green velvet sofa"
        # Deleting the chat deletes its copies and moves what was pasted to the Recycle Bin; a file another chat uses stays.
        recycled = []
        view.store.recycle = lambda path: recycled.append(path.name) or path.unlink()
        other = view.store.save({"client": "claudeCode", "messages": [{"role": "user", "text": "Shared", "files": [str(pasted_only)]}]})
        view.store.delete(sofa_chat)
        assert not copy.exists() and pasted_only.exists() and not recycled
        view.store.delete(other)
        assert recycled == [pasted_only.name] and not pasted_only.exists() and note.exists()
        view.new_chat(save=False)
        # Dropped files and pasted pictures are attached: the agent gets their paths, the bubble only their names.
        document = folder / "chair-dimensions.pdf"
        document.write_bytes(b"%PDF-1.4 fixture")
        dropped = QtCore.QMimeData()
        dropped.setUrls([QtCore.QUrl.fromLocalFile(str(document))])
        view.input.insertFromMimeData(dropped)
        picture = QtGui.QImage(8, 8, QtGui.QImage.Format_ARGB32)
        picture.fill(QtGui.QColor("#a07040"))
        pasted = QtCore.QMimeData()
        pasted.setImageData(picture)
        view.input.insertFromMimeData(pasted)
        assert len(view.attachments.files) == 2 and view.attachments.isVisible() and view.input.toPlainText() == "", (view.attachments.files, view.attachments.isVisible(), view.isVisible(), view.input.toPlainText())
        # The picture shows as a small preview, the PDF as a pill; the corner button removes the picture.
        kinds = [isinstance(chip, chat.PictureChip) for chip in view.attachments.chips]
        assert kinds == [False, True] and not view.attachments.chips[1].thumbnail.pixmap().isNull()
        chip = view.attachments.chips[1]
        assert chip.rect().contains(chip.close_button.geometry())
        kept = view.attachments.files[1]
        chip.close_button.click()
        assert kept not in view.attachments.files and len(view.attachments.chips) == 1
        view.attachments.add(kept)
        unreadable = folder / "broken.png"
        unreadable.write_bytes(b"not a picture")
        view.attachments.add(unreadable)
        assert not isinstance(view.attachments.chips[-1], chat.PictureChip)
        view.attachments.remove(unreadable)
        pasted_file = view.attachments.files[1]
        assert pasted_file.parent == folder / "chat" / "attachments" and pasted_file.suffix == ".png" and pasted_file.is_file()
        view.input.setPlainText("Model this chair")
        view.send_or_stop()
        prompt = ScriptedRun.started[-1][0]
        assert prompt.startswith("Model this chair") and str(document) in prompt and str(pasted_file) in prompt
        bubble = [widget for widget in view.messages if isinstance(widget, chat.UserMessage)][-1]
        assert "chair-dimensions.pdf" in bubble.label.text() and str(folder) not in bubble.label.text()
        assert len(bubble.previews) == 1 and bubble.previews[0].pixmap() is not None and not bubble.previews[0].pixmap().isNull()
        assert not view.attachments.files and not view.attachments.isVisible()
        for width in (300, 560, 760):
            panel.resize(width, 640)
            pump(application, view, 3)
            assert bubble.previews[0].size() == bubble.previews[0].wanted
            assert bubble.label.height() >= bubble.label.heightForWidth(bubble.label.width()), (width, bubble.label.height(), bubble.label.heightForWidth(bubble.label.width()))
        panel.resize(760, 860)
        pump(application, view)
        view.new_chat()
        # Pictures returned by a Max Ultra MCP step show small under that step, are saved with the chat and come back with it.
        returned = QtGui.QImage(1600, 700, QtGui.QImage.Format_RGB32)
        returned.fill(0xff3a6ea5)
        returned.save(str(folder / "returned.png"), "PNG")
        shot = ((folder / "returned.png").read_bytes(), ".png")
        original_queue = ScriptedRun.__init__
        def with_pictures(self, *args, **kwargs):
            original_queue(self, *args, **kwargs)
            self.queue = [{"kind": "tool", "id": "shot", "name": "max_capture_viewport", "detail": "Check the chair"},
                          {"kind": "tool_done", "id": "shot", "ok": True, "detail": "", "images": [shot]},
                          {"kind": "tool", "id": "read", "name": "Read", "detail": "photo.png"},
                          {"kind": "tool_done", "id": "read", "ok": True, "detail": "", "images": [shot]},
                          {"kind": "text", "text": "\n\n".join("Line {}".format(number) for number in range(60))},
                          {"kind": "done", "ok": True, "error": ""}]
        ScriptedRun.__init__ = with_pictures
        view.input.setPlainText("Show me the chair")
        view.send_or_stop()
        pump(application, view)
        ScriptedRun.__init__ = original_queue
        steps = [part for part in view.messages[-1].parts if isinstance(part, chat.ToolSteps)][0]
        assert list(steps.pictures) == ["shot"] and len(steps.pictures["shot"]) == 1
        small = steps.pictures["shot"][0]
        # The size on screen is the wanted one, at every panel width, and no message is cut.
        for width in (300, 560, 760):
            panel.resize(width, 640)
            pump(application, view, 3)
            assert small.size() == small.wanted and small.height() >= 48, (width, small.size(), small.wanted)
        panel.resize(760, 860)
        pump(application, view, 3)
        assert small.isVisibleTo(view) and small.height() <= 120 and small.width() <= small.height() * 2 and small.path.parent == folder / "chat" / "pictures"
        opened_pictures, original_open = [], QtGui.QDesktopServices.openUrl
        QtGui.QDesktopServices.openUrl = lambda url: opened_pictures.append(url.toLocalFile()) or True
        small.click()
        QtGui.QDesktopServices.openUrl = original_open
        assert [Path(path) for path in opened_pictures] == [small.path]
        # The round arrow shows only while the end of the conversation is out of view, and returns to it.
        bar = view.scroll.verticalScrollBar()
        assert bar.maximum() > 0 and view.latest_button.isHidden()
        bar.setValue(0)
        application.processEvents()
        assert not view.latest_button.isHidden() and view.scroll.rect().contains(view.latest_button.geometry())
        view.latest_button.click()
        application.processEvents()
        assert bar.value() == bar.maximum() and view.latest_button.isHidden() and view.following
        picture_chat, picture_file = view.chat_id, small.path
        view.new_chat()
        assert view.latest_button.isHidden()
        view.open_chat(picture_chat)
        again = [part for part in view.messages[-1].parts if isinstance(part, chat.ToolSteps)][0]
        assert [thumbnail.path for thumbnails in again.pictures.values() for thumbnail in thumbnails] == [picture_file]
        view.new_chat()
        view.store.delete(picture_chat)
        assert not picture_file.exists()
        # The microphone focuses the message box and opens Windows voice typing; no keys are sent in the fixture.
        pressed = []
        original_press = chat.press_voice_typing
        chat.press_voice_typing = lambda: pressed.append(True)
        view.mic_button.click()
        application.processEvents()
        QtCore.QThread.msleep(200)
        application.processEvents()
        chat.press_voice_typing = original_press
        assert pressed and view.mic_button.height() == view.model_picker.height() < view.send_button.height()
        # The agent picker and New Chat share one height.
        assert view.picker.height() == view.new_button.height()
        # Model and effort pickers follow the agent, sit beside it in a wide panel and reach the agent's command.
        assert [view.model_picker.itemData(index) for index in range(view.model_picker.count())] == ["", "fable", "opus", "sonnet", "haiku"]
        assert view.model_picker.currentText() == "Auto" and view.effort_picker.currentText() == "Auto" and view.effort_picker.count() == 6
        # Under the message box, miniature and as wide as the chosen text, with the microphone beside them.
        assert [view.options_bar.indexOf(widget) for widget in (view.model_picker, view.effort_picker, view.mic_button)] == [0, 1, 2]
        assert view.toolbar.indexOf(view.model_picker) < 0 and view.model_picker.height() == view.effort_picker.height() < view.picker.height()
        narrow = view.model_picker.width()
        assert view.model_picker.itemText(view.model_picker.findData("fable")) == "Fable 5.2"
        view.remember_model("opus", "claude-opus-6-0")
        assert view.model_picker.itemText(view.model_picker.findData("opus")) == "Opus 6.0" and "resolved_claudeCode" in saved["chat"]
        assert view.empty_hint.text().startswith("This built-in chat has fewer features than the Claude Code app")
        assert view.picker.toolTip() == view.empty_hint.text()
        view.model_picker.setCurrentIndex(view.model_picker.findData("opus"))
        view.effort_picker.setCurrentIndex(view.effort_picker.findData("high"))
        assert view.model_picker.width() != narrow and view.model_picker.width() < 120
        assert saved["chat"]["model_claudeCode"] == "opus" and saved["chat"]["effort_claudeCode"] == "high"
        view.input.setPlainText("Use the chosen model")
        view.send_or_stop()
        assert ScriptedRun.adapters[-1].model == "opus" and ScriptedRun.adapters[-1].effort == "high"
        pump(application, view)
        # OpenCode lists the models it reports, local ones first, after Auto; then a way to refresh the list.
        view.picker.setCurrentIndex(view.picker.findData("opencode"))
        application.processEvents()
        values = [view.model_picker.itemData(index) for index in range(view.model_picker.count())]
        assert values == ["", "ollama/qwen3:8b", "openai/gpt-6.1-sol", view.REFRESH_MODELS] and view.model_picker.isVisible()
        assert view.model_picker.itemText(1) == "qwen3:8b (Ollama, local)" and view.effort_picker.isHidden()
        view.model_picker.setCurrentIndex(1)
        assert saved["chat"]["model_opencode"] == "ollama/qwen3:8b"
        view.input.setPlainText("Use the local model")
        view.send_or_stop()
        assert ScriptedRun.adapters[-1].model == "ollama/qwen3:8b"
        pump(application, view)
        # Refresh starts a new background listing and keeps the chosen model; the list fills in when it arrives.
        view.model_picker.setCurrentIndex(view.model_picker.findData(view.REFRESH_MODELS))
        assert listing_starts and view.model_picker.currentData() == "ollama/qwen3:8b"
        chat.OPENCODE_MODELS.state = "loading"
        view.fill_model_pickers()
        assert view.model_picker.findText("Loading models...") > 0 and "listing" in view.model_picker.toolTip()
        loading_item = view.model_picker.model().item(view.model_picker.findText("Loading models..."))
        assert not loading_item.isEnabled()
        chat.OPENCODE_MODELS.state, chat.OPENCODE_MODELS.models = "ready", ["openai/gpt-6.1-sol"]
        view.check_models()
        # The saved local model is gone (Ollama stopped): Auto, and the chat still sends without --model.
        assert view.model_picker.currentData() == "" and view.model_picker.findData("ollama/qwen3:8b") < 0
        view.input.setPlainText("Model gone")
        view.send_or_stop()
        assert ScriptedRun.adapters[-1].model == ""
        pump(application, view)
        # A failed listing says why in the picker and its tooltip; the chat keeps OpenCode's own model.
        chat.OPENCODE_MODELS.state, chat.OPENCODE_MODELS.models, chat.OPENCODE_MODELS.error = "failed", [], "OpenCode did not list its models within 45 seconds."
        view.fill_model_pickers()
        assert [view.model_picker.itemText(index) for index in range(view.model_picker.count())] == ["Auto", "No model list", "Refresh Model List"]
        assert "within 45 seconds" in view.model_picker.toolTip() and view.picked_model() == ""
        chat.OPENCODE_MODELS.state, chat.OPENCODE_MODELS.models, chat.OPENCODE_MODELS.error = "ready", ["ollama/qwen3:8b", "openai/gpt-6.1-sol"], ""
        view.picker.setCurrentIndex(view.picker.findData("claudeCode"))
        application.processEvents()
        assert view.model_picker.findData(view.REFRESH_MODELS) < 0
        # The row under the message box is centered in its strip at every size tier, with two pickers, one or none.
        for width in (240, 300, 420, 760, 1400, 1800):
            panel.resize(width, 900 if width >= 1800 else 640)
            for case in ("claudeCode", "opencode", "none"):
                view.picker.setCurrentIndex(view.picker.findData("opencode" if case == "none" else case))
                if case == "opencode":
                    view.model_picker.setCurrentIndex(0)
                if case == "none":
                    view.model_picker.hide()
                    view.effort_picker.hide()
                for _ in range(3):
                    application.processEvents()
                above, below, offsets = options_row_metrics(view)
                expected = [2, 1, 0][["claudeCode", "opencode", "none"].index(case)]
                shown = [widget for widget in (view.model_picker, view.effort_picker) if widget.isVisibleTo(view)]
                assert len(shown) == expected, (width, case, len(shown))
                assert above == below and above >= 3, (width, case, above, below)
                # Ink of text without descenders, arrows and the microphone glyph share the row's center line.
                assert all(abs(offset) <= 1.0 for offset in offsets), (width, case, offsets)
        view.picker.setCurrentIndex(view.picker.findData("claudeCode"))
        panel.resize(760, 640)
        application.processEvents()
        # Narrow panels keep the scene pills, mode switch and message box usable.
        panel.resize(300, 520)
        application.processEvents()
        assert view.send_button.toolButtonStyle() == QtCore.Qt.ToolButtonIconOnly
        assert panel.mode_switch.isVisible() and panel.scene_label.isVisible()
        # A tiny panel gives the switch its own row and shrinks the chat type like the journal.
        assert panel.top_row.indexOf(panel.mode_switch) >= 0 and panel.status_row.indexOf(panel.hide_button) >= 0
        assert panel.mode_switch.chips["activity"].width() == panel.mode_switch.chips["chat"].width() and panel.mode_switch.height() == panel.ai.height()
        assert all(panel.mode_switch.contentsRect().contains(chip.geometry()) for chip in panel.mode_switch.chips.values())
        assert view.model_picker.height() == view.mic_button.height() < view.picker.height()
        assert view.model_picker.geometry().right() < view.effort_picker.geometry().left() < view.mic_button.geometry().left()
        assert view.points == 8 and all(segment.points == 8 for segment in view.findChildren(chat.MarkdownSegment) if segment.source and segment.isVisibleTo(view))
        view.new_chat()
        application.processEvents()
        assert view.suggestion_columns == 1 and view.input.placeholderText() == "Ask the agent"
        # The window cannot get shorter than its header, footer and a usable chat: nothing overlaps.
        for _ in range(4):
            panel.resize(panel.width(), 100)
            application.processEvents()
        assert panel.height() == panel.minimumHeight() > 180
        assert view.composer.height() >= view.composer.sizeHint().height() and view.scroll.height() > 20
        panel.resize(760, 860)
        application.processEvents()
        assert panel.mode_switch.chips["activity"].text() == "Log" and view.suggestion_columns == 2 and view.points == 11
        panel.resize(300, 520)
        application.processEvents()
        assert not view.messages and view.session == "" and view.empty.isVisible()
        panel.mode_switch.chips["activity"].click()
        assert panel.log.isVisible() and not view.isVisible()
        panel.chat.dispose()
        panel.close()
        # The last mode and agent come back after a restart, from the real settings file.
        stored = Settings(folder / "panel-ui.ini")
        client.settings = stored
        client.save_setting = lambda section, values: stored.set_many(section, values) or True
        first = Panel(client, None)
        first.mode_switch.chips["chat"].click()
        first.chat.picker.setCurrentIndex(first.chat.picker.findData("opencode"))
        first.chat.dispose()
        first.close()
        client.settings = Settings(folder / "panel-ui.ini")
        second = Panel(client, None)
        assert second.mode == "chat" and second.chat.client_id == "opencode" and second.chat.picker.currentData() == "opencode"
        second.chat.dispose()
        second.close()
    finally:
        chat.AgentRun, chat.find_executable = original_run, original_find
        chat.OPENCODE_MODELS.start = original_listing_start
        for adapter, method in original_exists.items():
            if method is None:
                del adapter.session_exists
            else:
                adapter.session_exists = method
        journal.close()
    print("qt chat fixture passed")


if __name__ == "__main__":
    run()
