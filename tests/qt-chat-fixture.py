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
from max_ultra.qt import QtWidgets, QtCore, QtGui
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
    settings = types.SimpleNamespace(get=lambda section, key, default="": default, boolean=lambda section, key, default=False: default)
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
        # The message box lives inside the chat field and grows with its lines, up to six.
        assert view.field.isAncestorOf(view.input)
        view.input.setPlainText("one")
        application.processEvents()
        single = view.input.height()
        view.input.setPlainText("one\ntwo\nthree")
        application.processEvents()
        assert view.input.height() > single
        view.input.setPlainText("\n".join(str(index) for index in range(20)))
        application.processEvents()
        assert view.input.height() <= single * 7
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
        view.client_id = "opencode"
        view.open_setup()
        assert opened == ["cloud", "local"] and onboarding.mode == "local"
        view.client_id = "claudeCode"
        assert chat.SETUP_LINK in view.empty_label.text()
        assert view.run is None and not ScriptedRun.started
        chat.find_executable = lambda adapter: "claude.exe"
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
        assert saved_count and (folder / "chat" / "history.json").is_file()
        restored = chat.ChatView(client, None)
        assert len(restored.messages) == saved_count and restored.session == saved_session and not restored.empty.isVisible()
        assert any(isinstance(widget, chat.AssistantMessage) and "Table" in widget.plain_text() for widget in restored.messages)
        assert any(isinstance(part, chat.ToolSteps) and part.rows for widget in restored.messages if isinstance(widget, chat.AssistantMessage) for part in widget.parts)
        assert any("tokens" in widget.stats_text() for widget in restored.messages if isinstance(widget, chat.AssistantMessage))
        assert any(clock.text().endswith(" s") for widget in restored.messages if isinstance(widget, chat.AssistantMessage)
                   for part in widget.parts if isinstance(part, chat.ToolSteps) for clock in part.clocks.values())
        restored.dispose()
        restored.deleteLater()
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
        view.queue.rows[1].findChild(QtWidgets.QToolButton).click()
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
        assert len(view.attachments.files) == 2 and view.attachments.isVisible() and view.input.toPlainText() == ""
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
        pump(application, view)
        view.new_chat()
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
        view.model_picker.setCurrentIndex(view.model_picker.findData("opus"))
        view.effort_picker.setCurrentIndex(view.effort_picker.findData("high"))
        assert view.model_picker.width() != narrow and view.model_picker.width() < 120
        assert saved["chat"]["model_claudeCode"] == "opus" and saved["chat"]["effort_claudeCode"] == "high"
        view.input.setPlainText("Use the chosen model")
        view.send_or_stop()
        assert ScriptedRun.adapters[-1].model == "opus" and ScriptedRun.adapters[-1].effort == "high"
        pump(application, view)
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
        journal.close()
    print("qt chat fixture passed")


if __name__ == "__main__":
    run()
