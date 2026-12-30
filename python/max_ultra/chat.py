# In-panel chat with the user's own AI agent: themed Markdown, highlighted code, compact tool steps.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

import ctypes
import html
import json
import os
from pathlib import Path
import re
import sys
import time

from . import themes
from .qt import QtCore, QtGui, QtWidgets, QtSvg, Qt
from .widgets import action, copy_action, ThemedComboBox, DESTRUCTIVE_STYLE, DONATE_STYLE
from .skills_window import FilterChip, StatusBanner, CHIP_STYLE, INSTALL_STYLE
from .chat_history import ChatStore, chat_title, transcript
from .agents import OPENCODE_MODELS
from .agents import ADAPTERS, ATTACHMENT_HEADER, CODEX_PRICES, EFFORT_LABELS, REFERENCE_MODEL, codex_model, IMAGE_SUFFIXES as AGENT_IMAGE_SUFFIXES, AgentRun, SYSTEM_PROMPT, adapter_for, find_executable, first_line, start_sign_in

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^\s`]*)[^\n]*\n", re.M)
# (label, prompt, what changes in the scene or "" for read-only). A suggestion that changes the scene asks first.
SUGGESTIONS = (
    ("Check the scene", "Check the current 3ds Max scene and report problems in a short table: objects without materials, missing texture files, "
     "system units that do not match the display units, duplicate object names and unusually heavy objects. Do not change anything.", ""),
    ("Find missing textures", "List the texture files this scene cannot find, with the materials and objects that use them. Do not change anything.", ""),
    ("Sort objects into layers", "Sort the scene objects into layers by kind: Architecture, Furniture, Lighting, Cameras and Helpers. "
     "Create only the layers that are needed, move each object to its layer and report how many objects moved. Do not rename, delete or change objects.",
     "Objects move to new layers named Architecture, Furniture, Lighting, Cameras and Helpers. Their names, geometry and materials stay as they are."),
    ("Remove empty layers", "Find layers that hold no objects and no child layers, list them, then delete them. Never delete layer 0 or the current layer.",
     "Layers with no objects are deleted. Objects and the other layers stay as they are."),
)
CONFIRM_STYLE = "QFrame#chatConfirm { background:@log_warning_background; border:1px solid @log_warning; border-radius:6px; } QFrame#chatConfirm QLabel { background:transparent; color:@text; }"
BUBBLE_STYLE = "QFrame#chatBubble { background:@button_background; border:1px solid @border; border-radius:10px; } QFrame#chatBubble QLabel { background:transparent; color:@text; }"
STEPS_STYLE = "QFrame#chatSteps { background:@recessed_background; border:none; border-radius:6px; } QFrame#chatSteps QLabel { background:transparent; }"
CODE_STYLE = "QFrame#chatCode { background:@recessed_background; border:1px solid @field_border; border-radius:6px; } QFrame#chatCode QLabel { background:transparent; color:@muted_text; }"
EDITOR_STYLE = "QPlainTextEdit { background:transparent; border:none; padding:0; color:@field_text; selection-background-color:@selection_background; }"
COPY_STYLE = "QToolButton { background:transparent; border:none; padding:0 2px; min-height:0; color:@support_link; } QToolButton:hover { background:transparent; color:@selected_text; }"
INPUT_STYLE = "QPlainTextEdit { background:transparent; color:@field_text; border:none; padding:0; selection-background-color:@selection_background; }"
COMPOSER_STYLE = "QFrame#chatComposer { background:@field_background; border:1px solid @field_border; border-radius:8px; } QFrame#chatComposer[focused=\"true\"] { border-color:@focus_border; }"
FIELD_STYLE = "QWidget#chatField { background:@journal_background; border:1px solid @journal_border; border-radius:8px; }"
# Highlighting uses existing palette roles, so every theme (and the 3ds Max colors theme) colors code with no new entries.
TOKEN_ROLES = {"keyword": "@accent", "string": "@log_success", "number": "@log_warning", "comment": "@muted_text", "function": "@log_info", "constant": "@log_system"}
LANGUAGES = {
    "python": ("#", "and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield", "True False None self"),
    "maxscript": ("--", "and as at by case catch collect continue coordsys do else exit fn for from function global if in local mapped max min not of off on or parameters persistent plugin rollout return struct then throw to try undo when where while with", "true false undefined unsupplied ok on off selection objects geometry lights cameras helpers shapes rootNode"),
    "javascript": ("//", "async await break case catch class const continue default delete do else export extends finally for from function if import in instanceof let new of return switch throw try typeof var void while yield", "true false null undefined this"),
    "powershell": ("#", "begin break catch class continue data do dynamicparam else elseif end exit filter finally for foreach from function if in param process return switch throw trap try until using var while", "$true $false $null"),
    "bash": ("#", "case do done elif else esac fi for function if in local return select then until while export", "true false"),
    "json": ("", "", "true false null"),
}
ALIASES = {"py": "python", "ms": "maxscript", "mxs": "maxscript", "js": "javascript", "ts": "javascript", "typescript": "javascript", "jsx": "javascript", "tsx": "javascript",
           "ps1": "powershell", "pwsh": "powershell", "ps": "powershell", "sh": "bash", "shell": "bash", "zsh": "bash", "console": "bash", "jsonc": "json"}


def split_markdown(text):
    """Split a reply into Markdown and fenced-code segments; an unclosed fence while streaming is code to the end."""
    segments, position = [], 0
    while True:
        opening = FENCE.search(text, position)
        if opening is None:
            break
        if opening.start() > position:
            segments.append(("markdown", text[position:opening.start()], ""))
        marker = opening.group(1)
        closing = re.compile(r"^ {0,3}" + re.escape(marker[0]) + "{" + str(len(marker)) + r",}[ \t]*$", re.M).search(text, opening.end())
        if closing is None:
            segments.append(("code", text[opening.end():].rstrip("\n"), opening.group(2).lower()))
            return [segment for segment in segments if segment[0] == "code" or segment[1].strip()]
        segments.append(("code", text[opening.end():closing.start()].rstrip("\n"), opening.group(2).lower()))
        position = closing.end()
    segments.append(("markdown", text[position:], ""))
    return [segment for segment in segments if segment[0] == "code" or segment[1].strip()]


def language_rules(language):
    name = ALIASES.get(language, language)
    return name, LANGUAGES.get(name)


def tokenize(line, language):
    """Return (start, length, role) spans for one line; the role names a TOKEN_ROLES entry."""
    name, rules = language_rules(language)
    if rules is None:
        return []
    comment, keywords, constants = rules
    keywords, constants = set(keywords.split()), set(constants.split())
    parts = []
    if comment:
        parts.append("(?P<comment>" + re.escape(comment) + ".*$)")
    parts += [r'(?P<string>"(?:[^"\\]|\\.)*"?|' + ("" if name == "maxscript" else r"'(?:[^'\\]|\\.)*'?|") + r"`[^`]*`?)",
              r"(?P<number>\b\d+(?:\.\d+)?(?:[eE][-+]?\d+)?\b)",
              r"(?P<word>\$?[A-Za-z_][\w-]*)" if name == "powershell" else r"(?P<word>[A-Za-z_]\w*)"]
    spans = []
    for match in re.finditer("|".join(parts), line):
        kind = match.lastgroup
        if kind == "word":
            word = match.group()
            lookup = word.lower() if name in ("maxscript", "powershell") else word
            if lookup in {item.lower() for item in keywords} if name in ("maxscript", "powershell") else lookup in keywords:
                kind = "keyword"
            elif lookup in ({item.lower() for item in constants} if name in ("maxscript", "powershell") else constants):
                kind = "constant"
            elif line[match.end():].lstrip().startswith("("):
                kind = "function"
            else:
                continue
        if name == "json" and kind == "string" and line[match.end():].lstrip().startswith(":"):
            kind = "function"
        spans.append((match.start(), match.end() - match.start(), kind))
    return spans


class CodeHighlighter(QtGui.QSyntaxHighlighter):
    def __init__(self, document, language):
        super().__init__(document)
        self.language = language
        self.formats = {}
        self.refresh_formats()

    def refresh_formats(self):
        self.formats = {}
        for role, color in TOKEN_ROLES.items():
            formatting = QtGui.QTextCharFormat()
            formatting.setForeground(QtGui.QColor(themes.style(color)))
            if role == "comment":
                formatting.setFontItalic(True)
            self.formats[role] = formatting
        self.rehighlight()

    def highlightBlock(self, text):
        name = ALIASES.get(self.language, self.language)
        start = 0
        if name in ("javascript", "maxscript"):
            # Block comments may span lines; the state remembers an open /* ... */.
            if self.previousBlockState() == 1:
                end = text.find("*/")
                if end < 0:
                    self.setFormat(0, len(text), self.formats["comment"])
                    self.setCurrentBlockState(1)
                    return
                self.setFormat(0, end + 2, self.formats["comment"])
                start = end + 2
            self.setCurrentBlockState(0)
        rest = text[start:]
        opened = rest.find("/*") if name in ("javascript", "maxscript") else -1
        visible = rest if opened < 0 else rest[:opened]
        for offset, length, role in tokenize(visible, self.language):
            self.setFormat(start + offset, length, self.formats[role])
        if opened >= 0:
            closed = rest.find("*/", opened + 2)
            if closed < 0:
                self.setFormat(start + opened, len(rest) - opened, self.formats["comment"])
                self.setCurrentBlockState(1)
            else:
                self.setFormat(start + opened, closed + 2 - opened, self.formats["comment"])
                for offset, length, role in tokenize(rest[closed + 2:], self.language):
                    self.setFormat(start + closed + 2 + offset, length, self.formats[role])


SETUP_LINK = "maxultra:ai-client-setup"
SIGN_IN_LINK = "maxultra:sign-in:"
URL = re.compile(r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?)]")


def link_text(text):
    """Plain chat notices as rich text: AI Client Setup opens that window, Sign in here the agent's sign-in, web addresses the browser."""
    escaped = html.escape(text)
    escaped = URL.sub(lambda match: '<a href="{0}" style="color:@support_link">{1}</a>'.format(match.group(), match.group().split("://", 1)[1].rstrip("/")), escaped)
    for adapter in ADAPTERS:
        if text.startswith(adapter.label + " is not signed in."):
            escaped = escaped.replace("Sign in here", '<a href="' + SIGN_IN_LINK + adapter.identifier + '" style="color:@support_link">Sign in here</a>', 1)
    return escaped.replace("AI Client Setup", '<a href="' + SETUP_LINK + '" style="color:@support_link">AI Client Setup</a>')


class ChatBanner(StatusBanner):
    """StatusBanner whose message may hold links; on_link receives the clicked address."""
    def __init__(self, root, on_link):
        super().__init__(root)
        self.message = ""
        self.label.setTextFormat(Qt.RichText)
        self.label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.label.setOpenExternalLinks(False)
        self.label.linkActivated.connect(on_link)

    def text(self):
        return self.message

    def show_message(self, message, kind="info"):
        self.message = message
        super().show_message(message, kind)
        themes.set_label(self.label, link_text(message))


def press_voice_typing():
    """Win+H opens Windows voice typing for the focused field. No audio passes through this script."""
    try:
        user = ctypes.windll.user32
        windows, letter, release = 0x5B, 0x48, 0x0002
        user.keybd_event(windows, 0, 0, 0)
        user.keybd_event(letter, 0, 0, 0)
        user.keybd_event(letter, 0, release, 0)
        user.keybd_event(windows, 0, release, 0)
    except (AttributeError, OSError):
        pass


def set_font(widget, rules, points, family="Segoe UI"):
    """Fonts come from style sheets here: the shared window style sheet would override setFont()."""
    themes.set_style(widget, rules + " * { font-family:'%s'; font-size:%.1fpt; }" % (family, max(6, points)))
    widget.ensurePolished()


def tinted_pixmap(path, color, edge, ratio):
    size = max(1, round(edge * ratio))
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QtGui.QPainter(pixmap)
    QtSvg.QSvgRenderer(str(path)).render(painter, QtCore.QRectF(0, 0, size, size))
    painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)
    painter.fillRect(pixmap.rect(), QtGui.QColor(themes.style(color)))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


class Spinner(QtWidgets.QWidget):
    """The accent arc of LoadingOverlay at chat size; ChatView advances every visible spinner from one timer."""
    def __init__(self, edge=14, parent=None):
        super().__init__(parent)
        self.angle = 0
        self.setFixedSize(edge, edge)

    def advance(self):
        self.angle = (self.angle + 18) % 360
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        width = max(1.5, self.width() / 7)
        ring = QtCore.QRectF(width, width, self.width() - 2 * width, self.height() - 2 * width)
        track = QtGui.QColor(themes.style("@text"))
        track.setAlpha(55)
        painter.setPen(QtGui.QPen(track, width))
        painter.drawEllipse(ring)
        pen = QtGui.QPen(QtGui.QColor(themes.style("@accent")), width)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.drawArc(ring, -self.angle * 16, 100 * 16)
        painter.end()


class StepIcon(QtWidgets.QStackedWidget):
    def __init__(self, root, edge):
        super().__init__()
        self.root, self.edge = Path(root), edge
        self.state = "running"
        self.spinner = Spinner(edge)
        self.mark = QtWidgets.QLabel()
        self.addWidget(self.spinner)
        self.addWidget(self.mark)
        self.setFixedSize(edge, edge)

    def set_state(self, state):
        self.state = state
        self.refresh()

    def refresh(self):
        if self.state == "running":
            self.setCurrentWidget(self.spinner)
            return
        name, color = ("check", "@log_success") if self.state == "ok" else ("close", "@log_error")
        self.mark.setPixmap(tinted_pixmap(self.root / "assets/icons" / (name + ".svg"), color, self.edge, self.devicePixelRatioF()))
        self.setCurrentWidget(self.mark)


MESSAGE_COPY_STYLE = ("QToolButton { background:transparent; border:none; border-radius:4px; padding:0px; min-height:0; }"
                      " QToolButton:hover { background:@recessed_background; }")


def chat_view_of(widget):
    """The ChatView a conversation widget belongs to, or None outside the chat."""
    node = widget
    while node is not None:
        if isinstance(node, ChatView):
            return node
        node = node.parentWidget()
    return None


def chat_menu(parent):
    """The panel's themed menu (the Skills window's rounded menu) for the chat."""
    from .dialogs import SkillsMenu
    return SkillsMenu(parent)


def add_menu_item(menu, root, icon_name, label, handler, shortcut=None):
    item = menu.addAction(QtGui.QIcon(str(Path(root) / "assets/icons" / (icon_name + ".svg"))) if icon_name else QtGui.QIcon(), label)
    if shortcut is not None:
        item.setShortcut(QtGui.QKeySequence(shortcut))
        item.setShortcutVisibleInContextMenu(True)
    item.setIconVisibleInMenu(True)
    item.triggered.connect(handler)
    return item


def message_copy_button(root, label, text):
    """A small muted icon that copies a whole message, with the same Copied feedback as code blocks."""
    button = copy_action(root, label, text)
    button.setToolButtonStyle(Qt.ToolButtonIconOnly)
    button.setToolTip(label)
    button.setMinimumSize(0, 0)
    themes.set_style(button, MESSAGE_COPY_STYLE)
    policy = button.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    button.setSizePolicy(policy)
    return button


def message_action_button(root, icon_name, label, tip, callback):
    """A small muted icon under or beside a message, sized like its Copy button."""
    button = action(root, icon_name, label, callback)
    button.setToolButtonStyle(Qt.ToolButtonIconOnly)
    button.setToolTip(tip)
    button.setMinimumSize(0, 0)
    themes.set_style(button, MESSAGE_COPY_STYLE)
    return button


def size_copy_button(button, points):
    edge = max(14, int(points * 1.75))
    button.setFixedSize(edge, edge)
    button.setIconSize(QtCore.QSize(edge - 4, edge - 4))


class AutoHeightBrowser(QtWidgets.QTextBrowser):
    """A Markdown segment as tall as its text; the chat scroll area does all scrolling."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.setTextInteractionFlags(Qt.TextBrowserInteraction)
        themes.set_style(self, "QTextBrowser { background:transparent; border:none; padding:0; color:@field_text; }")
        self.document().setDocumentMargin(0)
        self.document().documentLayout().documentSizeChanged.connect(self.fit_height)
        self.anchorClicked.connect(self.open_link)

    def fit_height(self, *args):
        height = int(self.document().size().height()) + 2
        if self.height() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_height()

    def wheelEvent(self, event):
        event.ignore()

    def open_link(self, url):
        # Agent text is untrusted: open only web and mail links, never local files or scripts.
        if url.scheme().lower() in ("http", "https", "mailto"):
            QtGui.QDesktopServices.openUrl(url)

    def contextMenuEvent(self, event):
        view = chat_view_of(self)
        if view is not None:
            view.show_context_menu(self.viewport(), self.viewport().mapToGlobal(event.pos()))
            return
        from .dialogs import ResponsiveSkillBrowser
        menu = ResponsiveSkillBrowser.document_menu(self, event.pos())
        try:
            menu.exec_(self.viewport().mapToGlobal(event.pos()))
        finally:
            menu.deleteLater()

    def loadResource(self, resource_type, url):
        # Images and other resources in agent Markdown are never fetched.
        return QtCore.QByteArray()


def style_markdown(document, points):
    """Apply theme colors and Claude-like rhythm to a document Qt imported from Markdown."""
    text_color = QtGui.QColor(themes.style("@field_text"))
    link_color = QtGui.QColor(themes.style("@support_link"))
    muted = QtGui.QColor(themes.style("@muted_text"))
    code_background = QtGui.QColor(themes.style("@recessed_background"))
    border = QtGui.QColor(themes.style("@pane_border"))
    header = QtGui.QColor(themes.style("@recessed_background"))
    changes = []
    block = document.begin()
    while block.isValid():
        formatting = block.blockFormat()
        level = formatting.headingLevel()
        quote = formatting.intProperty(QtGui.QTextFormat.BlockQuoteLevel) if hasattr(QtGui.QTextFormat, "BlockQuoteLevel") else 0
        cursor = QtGui.QTextCursor(block)
        if cursor.currentTable() is None:
            listed = block.textList() is not None
            formatting.setTopMargin(points * (1.1 if level else 0.15 if listed else 0.25) if block.previous().isValid() else 0)
            formatting.setBottomMargin(points * (0.35 if level else 0.25 if listed else 0.55))
            formatting.setLineHeight(135 if not level else 120, 1)  # QTextBlockFormat.ProportionalHeight
        else:
            formatting.setTopMargin(0)
            formatting.setBottomMargin(0)
        cursor.setBlockFormat(formatting)
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            char = fragment.charFormat()
            char.setForeground(muted if quote else text_color)
            if level:
                char.clearProperty(QtGui.QTextFormat.FontSizeAdjustment)
                char.setFontPointSize(points * {1: 1.45, 2: 1.25, 3: 1.1}.get(level, 1.0))
                char.setFontWeight(QtGui.QFont.DemiBold)
            if char.isAnchor():
                char.setForeground(link_color)
                char.setFontUnderline(True)
            if char.fontFixedPitch():
                char.setFont(QtGui.QFont("Consolas"), QtGui.QTextCharFormat.FontPropertiesSpecifiedOnly)
                char.setFontPointSize(max(6, points - 0.5))
                char.setBackground(code_background)
            changes.append((fragment.position(), fragment.length(), char))
            iterator += 1
        block = block.next()
    for position, length, char in changes:
        cursor = QtGui.QTextCursor(document)
        cursor.setPosition(position)
        cursor.setPosition(position + length, QtGui.QTextCursor.KeepAnchor)
        cursor.setCharFormat(char)
    frames = list(document.rootFrame().childFrames())
    while frames:
        frame = frames.pop()
        frames.extend(frame.childFrames())
        if isinstance(frame, QtGui.QTextTable):
            formatting = frame.format()
            formatting.setBorder(1)
            formatting.setBorderStyle(QtGui.QTextFrameFormat.BorderStyle_Solid)
            formatting.setBorderBrush(QtGui.QBrush(border))
            if hasattr(formatting, "setBorderCollapse"):
                formatting.setBorderCollapse(True)
            formatting.setCellSpacing(0)
            formatting.setCellPadding(max(3, points * 0.45))
            formatting.setTopMargin(points * 0.3)
            formatting.setBottomMargin(points * 0.7)
            frame.setFormat(formatting)
            for row in range(frame.rows()):
                for column in range(frame.columns()):
                    # With collapsed borders Qt draws the cell edges, not the table's.
                    cell = frame.cellAt(row, column)
                    cell_format = cell.format().toTableCellFormat()
                    if hasattr(cell_format, "setBorder"):
                        cell_format.setBorder(1)
                        cell_format.setBorderBrush(QtGui.QBrush(border))
                        cell_format.setBorderStyle(QtGui.QTextFrameFormat.BorderStyle_Solid)
                    if row == 0:
                        cell_format.setBackground(QtGui.QBrush(header))
                    cell.setFormat(cell_format)
            for column in range(frame.columns()):
                cell = frame.cellAt(0, column)
                cursor = cell.firstCursorPosition()
                cursor.setPosition(cell.lastCursorPosition().position(), QtGui.QTextCursor.KeepAnchor)
                bold = QtGui.QTextCharFormat()
                bold.setFontWeight(QtGui.QFont.DemiBold)
                cursor.mergeCharFormat(bold)


class MarkdownSegment(AutoHeightBrowser):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = None
        self.points = 0

    def render(self, text, points, force=False):
        if text == self.source and points == self.points and not force:
            return
        self.source, self.points = text, points
        # The widget's style sheet font wins over the document default, so set both.
        set_font(self, "QTextBrowser { background:transparent; border:none; padding:0; color:@field_text; }", points)
        font = QtGui.QFont("Segoe UI")
        font.setPointSizeF(points)
        self.document().setDefaultFont(font)
        self.document().setMarkdown(text, QtGui.QTextDocument.MarkdownDialectGitHub | QtGui.QTextDocument.MarkdownNoHTML)
        style_markdown(self.document(), points)
        self.fit_height()


class CodeEditor(QtWidgets.QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        themes.set_style(self, EDITOR_STYLE)
        self.horizontalScrollBar().setProperty("scrollDensity", "compact")
        self.horizontalScrollBar().rangeChanged.connect(lambda *args: self.fit_height())

    def fit_height(self):
        lines = max(1, self.document().blockCount())
        bar = self.horizontalScrollBar()
        extra = bar.sizeHint().height() if bar.maximum() > 0 else 0
        height = int(lines * self.fontMetrics().lineSpacing() + 2 * self.document().documentMargin() + extra + 2)
        if self.height() != height:
            self.setFixedHeight(height)

    def wheelEvent(self, event):
        delta = event.angleDelta()
        if abs(delta.x()) > abs(delta.y()) or event.modifiers() & Qt.ShiftModifier:
            super().wheelEvent(event)
        else:
            event.ignore()

    def contextMenuEvent(self, event):
        view = chat_view_of(self)
        if view is not None:
            view.show_context_menu(self.viewport(), self.viewport().mapToGlobal(event.pos()))
        else:
            super().contextMenuEvent(event)


class CodeSegment(QtWidgets.QFrame):
    """A fenced block: language and Copy on a header row, highlighted monospace text below."""
    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.setObjectName("chatCode")
        themes.set_style(self, CODE_STYLE)
        self.source = None
        self.points = 0
        self.language = ""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 4, 6, 6)
        layout.setSpacing(2)
        heading = QtWidgets.QHBoxLayout()
        self.label = QtWidgets.QLabel()
        self.label.setTextFormat(Qt.PlainText)
        heading.addWidget(self.label, 1)
        self.copy_button = copy_action(root, "Copy", lambda: self.source or "")
        self.copy_button.setMinimumSize(0, 0)
        self.copy_button.setIconSize(QtCore.QSize(13, 13))
        themes.set_style(self.copy_button, COPY_STYLE)
        heading.addWidget(self.copy_button)
        layout.addLayout(heading)
        self.editor = CodeEditor()
        self.highlighter = CodeHighlighter(self.editor.document(), "")
        layout.addWidget(self.editor)

    def render(self, text, language, points, force=False):
        if text == self.source and language == self.language and points == self.points and not force:
            return
        changed_points = points != self.points
        self.points = points
        if changed_points or force:
            set_font(self.editor, EDITOR_STYLE, points - 0.5, "Consolas")
            set_font(self.label, "QLabel { background:transparent; color:@muted_text; }", points - 2)
            set_font(self.copy_button, COPY_STYLE, points - 2)
        if language != self.language or force:
            self.language = language
            self.highlighter.language = language
            self.label.setText(language or "code")
            if force:
                self.highlighter.refresh_formats()
        if text != self.source:
            # Streaming appends to the end; keep the selection of a finished block.
            self.source = text
            self.editor.setPlainText(text)
        self.editor.fit_height()


class TextPart(QtWidgets.QWidget):
    """One stretch of reply text as Markdown and code segments, rebuilt only when its shape changes."""
    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = root
        self.text = ""
        self.widgets = []
        self.shape = []
        self.layout_ = QtWidgets.QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(6)

    def render(self, points, force=False):
        segments = split_markdown(self.text)
        shape = [segment[0] for segment in segments]
        if shape != self.shape:
            # Keep widgets whose kind is unchanged so streaming text does not flicker.
            keep = 0
            while keep < min(len(shape), len(self.shape)) and shape[keep] == self.shape[keep]:
                keep += 1
            for widget in self.widgets[keep:]:
                self.layout_.removeWidget(widget)
                widget.deleteLater()
            self.widgets = self.widgets[:keep]
            for kind in shape[keep:]:
                widget = MarkdownSegment(self) if kind == "markdown" else CodeSegment(self.root, self)
                self.layout_.addWidget(widget)
                self.widgets.append(widget)
            self.shape = shape
        for widget, (kind, text, language) in zip(self.widgets, segments):
            if kind == "markdown":
                widget.render(text.strip("\n"), points, force)
            else:
                widget.render(text, language, points, force)


class MiniCombo(ThemedComboBox):
    """A small borderless picker under the message box, as wide as its text."""
    def __init__(self, root, parent=None):
        super().__init__(root, parent)
        self.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
        self.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.pad = 5
        self.arrow = 10
        self.points = 9
        self.set_size(20, 9)
        self.currentIndexChanged.connect(lambda index: self.fit_width())

    def fit_width(self):
        """As wide as the chosen entry, not the longest one in the list."""
        # Measured with the style sheet's type size: the widget's own font may not be updated yet.
        font = QtGui.QFont(self.font())
        font.setPointSizeF(self.points)
        metrics = QtGui.QFontMetrics(font)
        text = self.currentText()
        width = metrics.horizontalAdvance(text) if hasattr(metrics, "horizontalAdvance") else metrics.width(text)
        self.setFixedWidth(width + self.pad + self.arrow + 6 + 4)

    def set_size(self, height, points):
        self.points = points
        self.arrow = max(8, int(height * 0.5))
        set_font(self, "QComboBox { background:transparent; border:none; border-radius:%dpx; color:@muted_text; padding:0px 0px 0px %dpx; min-height:0; }"
                       " QComboBox:hover, QComboBox:on { background:@recessed_background; color:@text; }"
                       " QComboBox::drop-down { width:%dpx; border:none; background:transparent; } QComboBox::down-arrow { image:none; }"
                       % (max(4, height // 4), self.pad, self.arrow + 6), points)
        self.setFixedHeight(height)
        self.view().setMinimumWidth(metrics_width(self, [self.itemText(index) for index in range(self.count())]) + 36)
        self.fit_width()

    def showPopup(self):
        """The list is as wide as its longest entry, as far as the window allows, so long model names stay readable."""
        font = QtGui.QFont(self.font())
        font.setPointSizeF(self.points)
        metrics = QtGui.QFontMetrics(font)
        measure = metrics.horizontalAdvance if hasattr(metrics, "horizontalAdvance") else metrics.width
        widest = max([measure(self.itemText(index)) for index in range(self.count())] or [0]) + 40
        room = max(self.width(), self.window().width() - self.mapTo(self.window(), QtCore.QPoint(0, 0)).x() - 8)
        self.view().setMinimumWidth(min(widest, room))
        super().showPopup()

    def paintEvent(self, event):
        QtWidgets.QComboBox.paintEvent(self, event)
        color = themes.style("@muted_text" if self.isEnabled() else "@disabled_text")
        renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(self.arrow_source.replace("currentColor", color).encode("utf-8")))
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        renderer.render(painter, QtCore.QRectF(self.width() - self.arrow - 4, (self.height() - self.arrow) / 2, self.arrow, self.arrow))
        painter.end()


def metrics_width(widget, texts):
    metrics = widget.fontMetrics()
    measure = metrics.horizontalAdvance if hasattr(metrics, "horizontalAdvance") else metrics.width
    return max([measure(text) for text in texts] or [0])


def format_seconds(seconds):
    seconds = max(0.0, float(seconds))
    if seconds < 10:
        return "{:.1f} s".format(seconds)
    if seconds < 60:
        return "{} s".format(int(round(seconds)))
    minutes, rest = divmod(int(round(seconds)), 60)
    return "{} min {} s".format(minutes, rest) if rest else "{} min".format(minutes)


def format_tokens(count):
    if count < 1000:
        return str(count)
    if count < 100000:
        return "{:.1f}k".format(count / 1000.0).replace(".0k", "k")
    if count < 1000000:
        return "{}k".format(int(round(count / 1000.0)))
    return "{:.1f}M".format(count / 1000000.0).replace(".0M", "M")


def format_cost(cost):
    if cost < 0.001:
        return "<$0.001" if cost > 0 else "$0"
    return "${:.3f}".format(cost) if cost < 10 else "${:.2f}".format(cost)


def price_line(model):
    price = CODEX_PRICES.get(model)
    if price is None:
        return ""
    return "${} input, ${} cached input and ${} output per million tokens.".format(*[("%.2f" % value).rstrip("0").rstrip(".") for value in price])


def reply_badges(seconds, usage, chat_cost=None, model=""):
    """Badges under a reply: (text, tip title, tip lines). The time, the tokens, the price or the saving, the chat total."""
    badges = []
    if seconds is not None:
        badges.append((format_seconds(seconds), "Reply time", ["{} from sending the message to the end of the reply.".format(format_seconds(seconds))]))
    if usage:
        total = usage["input"] + usage["cached"] + usage["output"]
        if total:
            badges.append((format_tokens(total) + " tokens", "Tokens", [
                "Input: {}".format(format_tokens(usage["input"])), "Cached input: {}".format(format_tokens(usage["cached"])),
                "Output: {}".format(format_tokens(usage["output"])),
                "Cached input is text the agent already read, such as the conversation so far; it is much cheaper."]))
        if usage.get("cost") is not None and usage.get("approximate"):
            lines = ["About {} if these tokens were billed through the OpenAI API.".format(format_cost(usage["cost"]))]
            if price_line(model):
                lines.append(price_line(model))
            lines.append("Codex reports no price; on a ChatGPT plan you are not charged per message.")
            badges.append(("\u2248" + format_cost(usage["cost"]), "Approximate price", lines))
        elif usage.get("cost") is not None:
            badges.append((format_cost(usage["cost"]), "Price at API rates", [
                "About {} if these tokens were billed through the Anthropic API, as Claude Code reports it.".format(format_cost(usage["cost"])),
                "On a Claude subscription you are not charged per message."]))
        elif usage.get("saved"):
            badges.append(("saved \u2248" + format_cost(usage["saved"]), "Saved with a local model", [
                "A local model bills nothing. The same tokens would cost about {} through the OpenAI API.".format(format_cost(usage["saved"])),
                "Estimated at {} rates: {}".format(REFERENCE_MODEL, price_line(REFERENCE_MODEL))]))
    if chat_cost:
        badges.append(("chat " + format_cost(chat_cost), "This chat", ["{} in total for the priced replies of this chat, at API rates.".format(format_cost(chat_cost))]))
    return badges


def reply_stats(seconds, usage, chat_cost=None, model=""):
    """The badges as plain text, for tests and the history."""
    return " ".join(text for text, _, _ in reply_badges(seconds, usage, chat_cost, model))


class HoverTip(QtWidgets.QFrame):
    """The chat's own tooltip: a rounded themed card with a bold title and short lines, shown while hovering."""
    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 10)
        layout.setSpacing(3)
        self.title = QtWidgets.QLabel()
        self.body = QtWidgets.QLabel()
        self.body.setWordWrap(True)
        for label in (self.title, self.body):
            label.setTextFormat(Qt.PlainText)
            layout.addWidget(label)

    def show_for(self, anchor, title, lines, points):
        set_font(self.title, "QLabel { color:@text; background:transparent; font-weight:600; }", points)
        set_font(self.body, "QLabel { color:@muted_text; background:transparent; }", points - 1)
        self.title.setText(title)
        self.body.setText("\n".join(lines))
        self.body.setFixedWidth(max(180, int(points * 26)))
        self.adjustSize()
        point = anchor.mapToGlobal(QtCore.QPoint(0, -self.height() - 6))
        screen = QtGui.QGuiApplication.screenAt(anchor.mapToGlobal(anchor.rect().center()))
        if screen is not None:
            area = screen.availableGeometry()
            if point.y() < area.top():
                point = anchor.mapToGlobal(QtCore.QPoint(0, anchor.height() + 6))
            point.setX(max(area.left(), min(point.x(), area.right() - self.width())))
        self.move(point)
        self.show()
        self.raise_()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor(themes.style("@field_border")), 1))
        painter.setBrush(QtGui.QColor(themes.style("@dropdown_background")))
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
        painter.end()


HOVER_TIP = []


def hover_tip():
    if not HOVER_TIP:
        HOVER_TIP.append(HoverTip())
    return HOVER_TIP[0]


class StatBadge(QtWidgets.QLabel):
    """A small black badge with white text; hovering shows what the number means."""
    def __init__(self, text, title, lines, parent=None):
        super().__init__(text, parent)
        self.setTextFormat(Qt.PlainText)
        self.tip_title, self.tip_lines = title, lines
        self.points = 11
        self.setAttribute(Qt.WA_Hover, True)

    def set_points(self, points):
        self.points = points
        height = max(14, round(points * 1.75))
        set_font(self, "QLabel { color:#f4f4f4; background:rgba(0, 0, 0, 0.62); border-radius:%dpx; padding:0px %dpx; }" % (height // 2, max(5, height // 3)), points - 2)
        self.setFixedHeight(height)

    def enterEvent(self, event):
        super().enterEvent(event)
        hover_tip().show_for(self, self.tip_title, self.tip_lines, self.points)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        hover_tip().hide()

    def hideEvent(self, event):
        super().hideEvent(event)
        if HOVER_TIP and HOVER_TIP[0].isVisible():
            HOVER_TIP[0].hide()


class Thumbnail(QtWidgets.QToolButton):
    """A small rounded picture; a click opens the original in the viewer Windows uses for pictures."""
    SOURCE_EDGE = 640

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = Path(path)
        reader = QtGui.QImageReader(str(self.path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and max(size.width(), size.height()) > self.SOURCE_EDGE:
            # Large renders are decoded small: the strip never needs their full size.
            reader.setScaledSize(size.scaled(self.SOURCE_EDGE, self.SOURCE_EDGE, Qt.KeepAspectRatio))
        self.source = QtGui.QImage(reader.read())
        self.shown = QtGui.QPixmap()
        self.wanted = QtCore.QSize(48, 48)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip(self.path.name + "\nClick to open")
        self.setAccessibleName("Open picture " + self.path.name)
        self.setStyleSheet("QToolButton { background:transparent; border:none; padding:0px; min-width:0; min-height:0; }")
        self.clicked.connect(self.open)

    def valid(self):
        return not self.source.isNull()

    def pixmap(self):
        return self.shown

    def sizeHint(self):
        # A style sheet resets a fixed size when it is applied, so the layout asks for the size here.
        return self.wanted

    minimumSizeHint = sizeHint

    def open(self):
        if self.path.is_file():
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(self.path)))

    def set_edge(self, edge):
        """Height in pixels; the width follows the picture, and very wide or tall ones are cropped to their middle."""
        if not self.valid():
            self.hide()
            return
        width = max(round(edge * 0.75), min(round(edge * 1.9), round(edge * self.source.width() / max(1, self.source.height()))))
        ratio = self.devicePixelRatioF()
        target = QtCore.QSize(round(width * ratio), round(edge * ratio))
        image = self.source.scaled(target, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        image = image.copy((image.width() - target.width()) // 2, (image.height() - target.height()) // 2, target.width(), target.height())
        self.shown = QtGui.QPixmap.fromImage(image)
        self.shown.setDevicePixelRatio(ratio)
        self.wanted = QtCore.QSize(width, edge)
        self.setFixedSize(self.wanted)
        self.updateGeometry()
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        frame = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        shape = QtGui.QPainterPath()
        shape.addRoundedRect(frame, 6, 6)
        painter.setClipPath(shape)
        painter.drawPixmap(0, 0, self.shown)
        painter.setClipping(False)
        marked = self.underMouse() or self.hasFocus()
        painter.setPen(QtGui.QPen(QtGui.QColor(themes.style("@accent" if marked else "@field_border")), 1))
        painter.drawPath(shape)
        painter.end()


class ToolSteps(QtWidgets.QFrame):
    """Consecutive tool calls as one compact recessed list."""
    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = root
        self.setObjectName("chatSteps")
        themes.set_style(self, STEPS_STYLE)
        self.rows = {}
        self.pictures = {}
        self.clocks = {}
        self.started = {}
        self.seconds = {}
        self.points = 11
        self.layout_ = QtWidgets.QVBoxLayout(self)
        self.layout_.setContentsMargins(10, 5, 10, 5)
        self.layout_.setSpacing(2)

    def add(self, identifier, name, detail, seconds=None):
        if identifier in self.rows:
            return
        row = QtWidgets.QWidget(self)
        row.setStyleSheet("background:transparent")
        line = QtWidgets.QHBoxLayout(row)
        line.setContentsMargins(0, 1, 0, 1)
        line.setSpacing(7)
        status = StepIcon(self.root, 13)
        line.addWidget(status)
        title = QtWidgets.QLabel(name)
        title.setTextFormat(Qt.PlainText)
        themes.set_style(title, "color:@log_info; font-family:Consolas;")
        line.addWidget(title)
        note = QtWidgets.QLabel(detail)
        note.setTextFormat(Qt.PlainText)
        note.setMinimumWidth(0)
        note.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        themes.set_style(note, "color:@muted_text;")
        line.addWidget(note, 1)
        clock = QtWidgets.QLabel()
        clock.setTextFormat(Qt.PlainText)
        clock.setToolTip("How long this step took")
        line.addWidget(clock)
        self.clocks[identifier] = clock
        self.started[identifier] = time.monotonic()
        if seconds is not None:
            self.set_seconds(identifier, seconds)
        self.layout_.addWidget(row)
        error = QtWidgets.QLabel()
        error.setTextFormat(Qt.PlainText)
        error.setWordWrap(True)
        themes.set_style(error, "color:@log_error; padding-left:20px;")
        error.hide()
        self.layout_.addWidget(error)
        self.rows[identifier] = (status, title, note, error)
        self.set_points(self.points)

    def set_seconds(self, identifier, seconds):
        self.seconds[identifier] = seconds
        self.clocks[identifier].setText(format_seconds(seconds))

    def finish(self, identifier, ok, detail):
        if identifier in self.rows:
            if identifier not in self.seconds:
                self.set_seconds(identifier, time.monotonic() - self.started[identifier])
            status, _, _, error = self.rows[identifier]
            status.set_state("ok" if ok else "failed")
            if detail and not ok:
                error.setText(detail)
                error.show()
            return True
        return False

    def add_pictures(self, identifier, paths):
        """Small previews of the pictures a step returned, right under that step."""
        thumbnails = [thumbnail for thumbnail in (Thumbnail(path) for path in paths) if thumbnail.valid()]
        if identifier not in self.rows or identifier in self.pictures or not thumbnails:
            return
        strip = QtWidgets.QWidget(self)
        strip.setStyleSheet("background:transparent")
        flow = FlowLayout(strip, 6)
        flow.setContentsMargins(20, 2, 0, 4)
        for thumbnail in thumbnails:
            flow.addWidget(thumbnail)
        self.pictures[identifier] = thumbnails
        self.layout_.insertWidget(self.layout_.indexOf(self.rows[identifier][3]) + 1, strip)
        self.set_points(self.points)

    def finish_all(self, ok):
        for identifier, (status, _, _, _) in self.rows.items():
            if status.state == "running":
                status.set_state("ok" if ok else "failed")
                if identifier not in self.seconds:
                    self.set_seconds(identifier, time.monotonic() - self.started[identifier])

    def set_points(self, points):
        self.points = points
        for status, title, note, error in self.rows.values():
            set_font(title, "QLabel { color:@log_info; background:transparent; }", points - 1, "Consolas")
            set_font(note, "QLabel { color:@muted_text; background:transparent; }", points - 1)
            set_font(error, "QLabel { color:@log_error; background:transparent; padding-left:20px; }", points - 1)
        for clock in self.clocks.values():
            set_font(clock, "QLabel { color:@muted_text; background:transparent; }", points - 2)
        for thumbnails in self.pictures.values():
            for thumbnail in thumbnails:
                thumbnail.set_edge(max(48, round(points * 7.5)))

    def refresh_icons(self):
        for status, _, _, _ in self.rows.values():
            status.refresh()


class AssistantMessage(QtWidgets.QWidget):
    def __init__(self, root, label, parent=None, on_link=None):
        super().__init__(parent)
        self.root = root
        self.on_link = on_link or (lambda address: None)
        self.parts = []
        self.dirty = set()
        self.points = 11
        self.layout_ = QtWidgets.QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(8)
        self.caption = QtWidgets.QLabel(label)
        self.caption.setTextFormat(Qt.PlainText)
        themes.set_style(self.caption, "color:@muted_text; background:transparent;")
        self.layout_.addWidget(self.caption)
        self.status = QtWidgets.QWidget(self)
        self.status.setStyleSheet("background:transparent")
        status = QtWidgets.QHBoxLayout(self.status)
        status.setContentsMargins(0, 0, 0, 0)
        status.setSpacing(7)
        self.spinner = Spinner(13)
        status.addWidget(self.spinner)
        self.status_label = QtWidgets.QLabel("Thinking...")
        themes.set_style(self.status_label, "color:@muted_text; background:transparent;")
        status.addWidget(self.status_label)
        self.clock_label = QtWidgets.QLabel()
        self.clock_label.setTextFormat(Qt.PlainText)
        self.clock_label.setToolTip("How long the agent has been working on this message")
        status.addWidget(self.clock_label, 1)
        self.layout_.addWidget(self.status)
        self.status.hide()
        self.stats = QtWidgets.QWidget(self)
        self.stats.setStyleSheet("background:transparent")
        self.stats_layout = FlowLayout(self.stats, 4)
        # Copy sits first in the row under a finished reply: the whole answer as its Markdown, nothing else.
        self.copy_button = message_copy_button(root, "Copy Answer", self.plain_text)
        # In this row a hidden Copy takes no room, so Retry under a reply without text starts at the left edge.
        policy = self.copy_button.sizePolicy()
        policy.setRetainSizeWhenHidden(False)
        self.copy_button.setSizePolicy(policy)
        self.stats_layout.addWidget(self.copy_button)
        self.copy_button.hide()
        # Retry sends the message that led to a failed or stopped reply again; the chat decides when it may.
        self.failed = False
        self.actions_allowed = True
        self.retry_button = message_action_button(root, "rotate-ccw", "Retry", "Send the same message with the same attachments again", lambda: None)
        self.stats_layout.addWidget(self.retry_button)
        self.retry_button.hide()
        self.badges = []
        self.stats_data = None
        self.layout_.addWidget(self.stats)
        self.stats.hide()
        self.started = time.monotonic()
        self.usage = None
        self.cost = None

    def set_stats(self, data):
        """data: seconds, usage, chat_cost and model of the reply, also kept in the history."""
        self.stats_data = data
        for badge in self.badges:
            self.stats_layout.removeWidget(badge)
            badge.hide()
            badge.deleteLater()
        self.badges = []
        if data:
            for text, title, lines in reply_badges(data.get("seconds"), data.get("usage"), data.get("chat_cost"), data.get("model", "")):
                badge = StatBadge(text, title, lines, self.stats)
                badge.set_points(self.points)
                self.stats_layout.addWidget(badge)
                self.badges.append(badge)
        self.update_stats_row()

    def update_stats_row(self):
        finished = not self.status.isVisible() and self.status.property("running") is not True
        copyable = finished and bool(self.plain_text().strip())
        retry = finished and self.failed and self.actions_allowed
        self.copy_button.setVisible(copyable)
        self.retry_button.setVisible(retry)
        self.stats.setVisible(bool(self.badges) or copyable or retry)

    def stats_text(self):
        return " ".join(badge.text() for badge in self.badges)

    def insert(self, widget):
        self.layout_.insertWidget(self.layout_.indexOf(self.status), widget)

    def add_text(self, text):
        if not self.parts or not isinstance(self.parts[-1], TextPart):
            self.parts.append(TextPart(self.root, self))
            self.insert(self.parts[-1])
        self.parts[-1].text += text
        self.dirty.add(self.parts[-1])

    def add_tool(self, identifier, name, detail, seconds=None):
        if not self.parts or not isinstance(self.parts[-1], ToolSteps):
            self.parts.append(ToolSteps(self.root, self))
            self.parts[-1].set_points(self.points)
            self.insert(self.parts[-1])
        self.parts[-1].add(identifier, name, detail, seconds)

    def tool_name(self, identifier):
        for part in reversed(self.parts):
            if isinstance(part, ToolSteps) and identifier in part.rows:
                return part.rows[identifier][1].text()
        return ""

    def add_pictures(self, identifier, paths):
        for part in reversed(self.parts):
            if isinstance(part, ToolSteps) and identifier in part.rows:
                part.add_pictures(identifier, paths)
                return

    def finish_tool(self, identifier, ok, detail):
        for part in reversed(self.parts):
            if isinstance(part, ToolSteps) and part.finish(identifier, ok, detail):
                return

    def add_banner(self, text, kind):
        banner = ChatBanner(self.root, self.on_link)
        banner.show_message(text, kind)
        self.parts.append(banner)
        self.insert(banner)
        return banner

    def add_support(self, seconds, on_donate):
        note = SupportNote(self.root, seconds, on_donate)
        note.set_points(self.points)
        self.parts.append(note)
        self.layout_.addWidget(note)
        return note

    def add_note(self, text):
        note = QtWidgets.QLabel(text)
        note.setTextFormat(Qt.PlainText)
        themes.set_style(note, "color:@muted_text; background:transparent; font-style:italic;")
        self.parts.append(note)
        self.insert(note)

    def set_running(self, running, text="Thinking..."):
        self.status_label.setText(text)
        self.status.setVisible(running)
        self.status.setProperty("running", bool(running))
        if running:
            self.copy_button.hide()
            self.retry_button.hide()
            self.update_clock()

    def update_clock(self):
        """The time since the message was sent, in whole seconds from the first one on."""
        seconds = int(time.monotonic() - self.started)
        text = "" if seconds < 1 else "{} s".format(seconds) if seconds < 60 else "{} min {} s".format(*divmod(seconds, 60))
        if self.clock_label.text() != text:
            self.clock_label.setText(text)

    def finish(self, ok):
        self.failed = not ok
        self.set_running(False)
        for part in self.parts:
            if isinstance(part, ToolSteps):
                part.finish_all(ok)
        self.update_stats_row()

    def render(self, points, force=False):
        if points != self.points:
            force = True
        self.points = points
        set_font(self.caption, "QLabel { color:@muted_text; background:transparent; }", points - 2)
        for label in (self.status_label, self.clock_label):
            set_font(label, "QLabel { color:@muted_text; background:transparent; }", points - 1)
        size_copy_button(self.copy_button, points)
        size_copy_button(self.retry_button, points)
        for badge in self.badges:
            badge.set_points(points)
        for part in self.parts:
            if isinstance(part, TextPart) and (force or part in self.dirty):
                part.render(points, force)
            elif isinstance(part, ToolSteps) and force:
                part.set_points(points)
                part.refresh_icons()
            elif isinstance(part, SupportNote) and force:
                part.set_points(points)
        self.dirty.clear()

    def plain_text(self):
        return "\n\n".join(part.text for part in self.parts if isinstance(part, TextPart))


IMAGE_SUFFIXES = AGENT_IMAGE_SUFFIXES


class UserMessage(QtWidgets.QWidget):
    def __init__(self, text, parent=None, files=(), message=None, copies=()):
        super().__init__(parent)
        self.files = [Path(path) for path in files or []]
        # The chat's own copy of each file, or None; it stands in once the original is moved or deleted.
        copies = [Path(path) if path else None for path in copies or []]
        self.copies = (copies + [None] * len(self.files))[:len(self.files)]
        # What the user typed, without the attachment line of the bubble.
        self.message = message if message is not None else strip_caption(text, self.files)
        self.actions_allowed = True
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        root = Path(__file__).resolve().parents[2]
        self.copy_button = message_copy_button(root, "Copy Message", lambda: self.label.text())
        self.edit_button = message_action_button(root, "pencil", "Edit", "Put this message and its attachments back in the message box to change it."
                                                 " Sending it adds a new message; the earlier conversation stays as it is.", lambda: None)
        self.bubble = QtWidgets.QFrame()
        self.bubble.setObjectName("chatBubble")
        themes.set_style(self.bubble, BUBBLE_STYLE)
        inner = QtWidgets.QVBoxLayout(self.bubble)
        inner.setContentsMargins(11, 7, 11, 7)
        # Attached pictures show as small previews above the text, like in the agent's own app.
        self.previews = []
        shown = [copy if copy is not None and copy.is_file() else path for path, copy in zip(self.files, self.copies)]
        images = [path for path in shown if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file()]
        if images:
            strip = QtWidgets.QHBoxLayout()
            strip.setSpacing(6)
            for path in images:
                preview = Thumbnail(path)
                strip.addWidget(preview)
                self.previews.append(preview)
            strip.addStretch(1)
            inner.addLayout(strip)
        self.label = QtWidgets.QLabel(text)
        self.label.setTextFormat(Qt.PlainText)
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        # The conversation's own menu replaces the label's standard one.
        self.label.setContextMenuPolicy(Qt.NoContextMenu)
        inner.addWidget(self.label)
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        row.addWidget(self.bubble)
        column.addLayout(row)
        # Edit and Copy stay visible under the bubble, at its right edge, like the row under a reply.
        actions = QtWidgets.QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(4)
        actions.addStretch(1)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.copy_button)
        column.addLayout(actions)

    def available_files(self):
        """The attached files that can be sent again: the original where it still is, else the chat's copy."""
        found = [path if path.is_file() else copy for path, copy in zip(self.files, self.copies)]
        return [path for path in found if path is not None and path.is_file()]

    def set_actions_allowed(self, allowed):
        self.actions_allowed = allowed
        self.edit_button.setVisible(allowed)

    def set_limits(self, width, points):
        set_font(self.label, "QLabel { background:transparent; color:@text; }", points)
        size_copy_button(self.copy_button, points)
        size_copy_button(self.edit_button, points)
        limit = max(120, int(width * 0.8))
        natural = self.label.fontMetrics().boundingRect(0, 0, 100000, 1000, 0, self.label.text()).width() + 24
        shown = 0
        edge = max(48, round(points * 7.5))
        for preview in self.previews:
            preview.set_edge(edge)
            if preview.valid():
                shown += preview.wanted.width() + 6
        natural = max(natural, shown + 18)
        self.bubble.setFixedWidth(min(limit, natural))


class ChatInput(QtWidgets.QPlainTextEdit):
    submitted = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setPlaceholderText("Ask the agent to work in this scene")
        self.setToolTip("Enter sends the message, Shift+Enter starts a new line")
        self.setAccessibleName("Chat message")
        themes.set_style(self, INPUT_STYLE)
        self.document().contentsChanged.connect(self.fit_height)
        self.focus_changed = None
        self.attach_files = None
        self.attach_image = None
        # Set by the chat: the texts of the messages sent in it, newest first, and the height of the chat field.
        self.sent_texts = None
        self.field_height = None
        self.recalled = None

    def canInsertFromMimeData(self, source):
        if (source.hasUrls() and any(url.isLocalFile() for url in source.urls())) or source.hasImage():
            return True
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        """Dropped or pasted files and pictures are attached to the message instead of typed as paths."""
        files = [url.toLocalFile() for url in source.urls() if url.isLocalFile()] if source.hasUrls() else []
        if files and self.attach_files:
            self.attach_files(files)
            return
        if source.hasImage() and self.attach_image and not self.is_copied_text(source):
            self.attach_image(source.imageData())
            return
        super().insertFromMimeData(source)

    @staticmethod
    def is_copied_text(source):
        """Excel and Word put a picture of copied text beside the text; a browser puts at most the address beside a copied picture."""
        text = source.text().strip() if source.hasText() else ""
        return bool(text) and not re.match(r"^(https?|file|data|blob):\S+$", text)

    def contextMenuEvent(self, event):
        """Cut, Copy, Paste and Select All in the panel's menu style; Paste still attaches files and pictures."""
        root = Path(__file__).resolve().parents[2]
        menu = self.edit_menu(root)
        try:
            menu.exec_(event.globalPos())
        finally:
            menu.deleteLater()

    def edit_menu(self, root):
        menu = chat_menu(self)
        selected = self.textCursor().hasSelection()
        editable = not self.isReadOnly() and self.isEnabled()
        add_menu_item(menu, root, "scissors", "Cut", self.cut, QtGui.QKeySequence.Cut).setEnabled(selected and editable)
        add_menu_item(menu, root, "copy", "Copy", self.copy, QtGui.QKeySequence.Copy).setEnabled(selected)
        if editable:
            add_menu_item(menu, root, "clipboard-paste", "Paste", self.paste, QtGui.QKeySequence.Paste).setEnabled(self.canPaste())
        menu.addSeparator()
        add_menu_item(menu, root, "square-dashed", "Select All", self.selectAll, QtGui.QKeySequence.SelectAll).setEnabled(bool(self.toPlainText()))
        return menu

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if self.focus_changed:
            self.focus_changed(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if self.focus_changed:
            self.focus_changed(False)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Wrapped lines change with the width, so the box grows or shrinks with it too.
        QtCore.QTimer.singleShot(0, self.fit_height)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier):
            self.submitted.emit()
            return
        if event.key() in (Qt.Key_Up, Qt.Key_Down) and not event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier | Qt.AltModifier) and self.recall(event.key() == Qt.Key_Up):
            return
        super().keyPressEvent(event)

    def event(self, event):
        # Esc and the arrows belong to the message box while it has the focus, not to a 3ds Max shortcut.
        if event.type() == QtCore.QEvent.ShortcutOverride and event.key() in (Qt.Key_Escape, Qt.Key_Up, Qt.Key_Down):
            event.accept()
            return True
        return super().event(event)

    def recall(self, older):
        """Up in an empty box brings back the last sent message, Up again an earlier one, Down goes back. Typed text is never replaced."""
        text = self.toPlainText()
        browsing = self.recalled is not None and text == self.recalled[1] and self.textCursor().atEnd()
        if self.isReadOnly() or not (browsing or (older and not text)):
            return False
        texts = self.sent_texts() if self.sent_texts else []
        index = (self.recalled[0] if browsing else -1) + (1 if older else -1)
        if index >= len(texts):
            return browsing
        self.recalled = (index, texts[index]) if index >= 0 else None
        self.setPlainText(texts[index] if index >= 0 else "")
        self.moveCursor(QtGui.QTextCursor.End)
        return True

    MAX_LINES = 12
    # Always allowed, even in a short panel, where more lines would push the conversation out of view.
    FREE_LINES = 6

    def line_count(self):
        # The plain-text layout measures its document in lines, wrapped lines included.
        return max(1, int(round(self.document().size().height())))

    def fit_height(self):
        limit = self.MAX_LINES
        if self.field_height:
            limit = min(limit, max(self.FREE_LINES, int(self.field_height() * 0.4 / max(1, self.fontMetrics().lineSpacing()))))
        lines = min(limit, self.line_count())
        height = int(lines * self.fontMetrics().lineSpacing() + 2 * self.document().documentMargin() + 2)
        if self.height() != height:
            self.setFixedHeight(height)


MODE_STYLE = ("QFrame#modeSwitch { background:@recessed_background; border:1px solid @field_border; border-radius:%(radius)dpx; }"
              " QFrame#modeSwitch QToolButton { background:transparent; border:none; border-radius:%(inner)dpx; padding:0px %(padding)dpx; color:@muted_text; font-size:%(size)dpt; }"
              " QFrame#modeSwitch QToolButton:hover { color:@text; background:@button_hover; }"
              " QFrame#modeSwitch QToolButton:checked { background:@selection_background; color:@selected_text; }"
              " QFrame#modeSwitch QToolButton:focus { border:1px solid @focus_border; }")


def capture_viewport(path):
    """Save the active viewport as it is shown now, on the main thread: no maximize, redraw, view or selection change."""
    from pymxs import runtime as rt
    bitmap = rt.gw.getViewportDib()
    if bitmap is None:
        raise RuntimeError("3ds Max returned no viewport picture.")
    try:
        bitmap.filename = str(path)
        try:
            rt.save(bitmap, quiet=True)
        except Exception:
            rt.save(bitmap)
    finally:
        rt.close(bitmap)
    if not Path(path).is_file():
        raise RuntimeError("The viewport picture was not saved.")


def max_is_active():
    """True while 3ds Max (this Qt application) has the focus of the desktop."""
    return QtWidgets.QApplication.applicationState() == Qt.ApplicationActive


def flash_taskbar(widget):
    """Flash the 3ds Max taskbar button until Max is activated, without taking the focus."""
    target = widget.window()
    # Only inside 3ds Max, where qtmax is already loaded: importing it anywhere else is not safe.
    if "qtmax" in sys.modules:
        try:
            from .qt import max_parent
            target = max_parent() or target
        except Exception:
            pass
    QtWidgets.QApplication.alert(target, 0)


class ModeSwitch(QtWidgets.QFrame):
    """One segmented control, Log and Chat as equal halves; the panel shows one of the two views below it."""
    changed = QtCore.Signal(str)
    LABELS = {"activity": "Log", "chat": "Chat"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("modeSwitch")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(2, 2, 2, 2)
        row.setSpacing(2)
        self.group = QtWidgets.QButtonGroup(self)
        self.group.setExclusive(True)
        self.chips = {}
        for key, label in self.LABELS.items():
            chip = QtWidgets.QToolButton()
            chip.setText(label)
            chip.setCheckable(True)
            chip.setCursor(Qt.PointingHandCursor)
            chip.setAccessibleName("Show the activity log" if key == "activity" else "Show the chat")
            chip.setToolTip("Show the activity log" if key == "activity" else "Chat with your AI agent")
            chip.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Expanding)
            chip.clicked.connect(lambda checked=False, selected=key: self.select(selected, True))
            self.group.addButton(chip)
            self.chips[key] = chip
            row.addWidget(chip)
        self.mode = "activity"
        self.chips["activity"].setChecked(True)
        # A small accent dot on Chat: a reply finished while the panel showed the log.
        self.dot = QtWidgets.QWidget(self.chips["chat"])
        self.dot.setObjectName("chatAttention")
        self.dot.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.dot.setAttribute(Qt.WA_StyledBackground, True)
        self.dot.hide()
        self.set_size(32, 11, False)

    def set_attention(self, on):
        self.dot.setVisible(bool(on))
        self.chips["chat"].setToolTip("Chat with your AI agent" + (" - a reply finished" if on else ""))
        self.place_dot()

    def place_dot(self):
        chip = self.chips["chat"]
        edge = max(5, chip.height() // 4)
        themes.set_style(self.dot, "QWidget#chatAttention { background:@accent; border-radius:%dpx; }" % (edge // 2))
        self.dot.setFixedSize(edge, edge)
        inset = max(2, chip.height() // 6)
        self.dot.move(chip.width() - edge - inset, inset)

    def select(self, mode, notify=False):
        mode = mode if mode in self.chips else "activity"
        self.chips[mode].setChecked(True)
        changed = mode != self.mode
        self.mode = mode
        if notify and changed:
            self.changed.emit(mode)

    def set_size(self, height, points, tiny, large=False, extra_large=False):
        """Same height as the panel's action buttons; type, radii and padding follow the panel's size tier."""
        radius, margin, padding = (4, 2, 5) if tiny else (12, 3, 22) if extra_large else (10, 3, 18) if large else (7, 2, 14)
        border = 1
        # The halves' corners run parallel to the frame's: inner radius = outer radius - margin - border.
        inner = max(2, radius - margin - border)
        self.layout().setContentsMargins(margin, margin, margin, margin)
        self.layout().setSpacing(margin)
        themes.set_style(self, MODE_STYLE % {"radius": radius, "inner": inner, "padding": padding, "size": points})
        self.setFixedHeight(height)
        for chip in self.chips.values():
            chip.setMinimumWidth(0)
            chip.setMaximumWidth(16777215)
            chip.ensurePolished()
        # Both halves get the width of the wider label and fit inside the border on every side.
        width = max(chip.sizeHint().width() for chip in self.chips.values())
        for chip in self.chips.values():
            chip.setFixedSize(width, height - 2 * (margin + border))
        self.setFixedWidth(2 * width + margin * 3 + 2 * border)
        self.place_dot()


SUPPORT_STYLE = "QFrame#chatSupport { background:@recessed_background; border:1px solid @field_border; border-radius:6px; } QFrame#chatSupport QLabel { background:transparent; }"
# A support request follows a reply that ran this long, and appears at most once in this interval.
SUPPORT_AFTER_SECONDS = 180
SUPPORT_INTERVAL_SECONDS = 900


class SupportNote(QtWidgets.QFrame):
    """After a long reply: a short request to support the project, with the orange Donate button."""
    def __init__(self, root, seconds, on_donate, parent=None):
        super().__init__(parent)
        self.setObjectName("chatSupport")
        themes.set_style(self, SUPPORT_STYLE)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(10, 6, 6, 6)
        row.setSpacing(8)
        self.label = QtWidgets.QLabel("That took {}. Max Ultra MCP is maintained independently in personal time. If it saved you work, please support it.".format(format_seconds(seconds)))
        self.label.setTextFormat(Qt.PlainText)
        self.label.setWordWrap(True)
        row.addWidget(self.label, 1)
        self.button = action(root, "heart", "Donate", on_donate)
        self.button.setAccessibleName("Donate to support Max Ultra MCP")
        row.addWidget(self.button, 0, Qt.AlignVCenter)
        self.points = 11
        self.set_points(11)

    def set_points(self, points):
        self.points = points
        set_font(self.label, "QLabel { color:@muted_text; background:transparent; }", points - 1)
        height = 20 if points <= 8 else 30 if points >= 18 else 26 if points >= 14 else 24
        themes.set_style(self.button, DONATE_STYLE + " QToolButton { min-height:0; padding:0px %dpx; border-radius:%dpx; font-size:%dpt; }" % (5 if points <= 8 else 9, 4 if points <= 8 else 6, max(7, points - 1)))
        self.button.setFixedHeight(height)
        self.button.setIconSize(QtCore.QSize(height - 10, height - 10))
        self.button.setToolButtonStyle(Qt.ToolButtonIconOnly if points <= 8 else Qt.ToolButtonTextBesideIcon)


QUEUE_STYLE = "QFrame#chatQueue { background:@recessed_background; border:1px solid @field_border; border-radius:6px; } QFrame#chatQueue QLabel { background:transparent; }"


class FlowLayout(QtWidgets.QLayout):
    """Left-to-right rows that wrap, so pills never run past a narrow panel's edge."""
    def __init__(self, parent=None, spacing=4):
        super().__init__(parent)
        self.items = []
        self.gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, index):
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index):
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        margins = self.contentsMargins()
        return self.arrange(QtCore.QRect(0, 0, width - margins.left() - margins.right(), 0), False) + margins.top() + margins.bottom()

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.arrange(rect.marginsRemoved(self.contentsMargins()), True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QtCore.QSize()
        for item in self.items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QtCore.QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def arrange(self, rect, apply):
        x, y, line = rect.x(), rect.y(), 0
        for item in self.items:
            if item.isEmpty():
                # A hidden widget that keeps no size takes no place in the row.
                continue
            hint = item.sizeHint()
            width = min(hint.width(), rect.width()) if rect.width() > 0 else hint.width()
            if x > rect.x() and x + width > rect.right() + 1:
                x, y, line = rect.x(), y + line + self.gap, 0
            if apply:
                item.setGeometry(QtCore.QRect(QtCore.QPoint(x, y), QtCore.QSize(width, hint.height())))
            x += width + self.gap
            line = max(line, hint.height())
        return y + line - rect.y()


class PictureChip(QtWidgets.QWidget):
    """An attached picture as a small preview with its own remove button in the corner."""
    def __init__(self, root, path, remove, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent")
        self.thumbnail = Thumbnail(path, self)
        self.close_button = action(root, "close", "Remove", remove, self)
        self.close_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.close_button.setMinimumSize(0, 0)
        self.close_button.setToolTip("Remove " + self.thumbnail.path.name)
        self.close_button.setAccessibleName("Remove attachment " + self.thumbnail.path.name)

    def set_points(self, points):
        self.thumbnail.set_edge(max(32, round(points * 4.4)))
        self.setFixedSize(self.thumbnail.wanted)
        edge = max(14, round(points * 1.5))
        themes.set_style(self.close_button, "QToolButton { background:@recessed_background; border:1px solid @field_border; border-radius:%dpx; padding:0px; min-width:0; min-height:0; }"
                         " QToolButton:hover { border-color:@accent; }" % (edge // 2))
        self.close_button.setFixedSize(edge, edge)
        self.close_button.setIconSize(QtCore.QSize(edge - 6, edge - 6))
        self.close_button.move(self.width() - edge - 2, 2)
        self.close_button.raise_()


class AttachmentBar(QtWidgets.QWidget):
    """Files that go with the next message above the message box: pictures as small previews, other files as pills."""
    changed = QtCore.Signal()

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = root
        self.files = []
        self.points = 11
        self.layout_ = FlowLayout(self, 4)
        self.chips = []
        self.hide()

    def add(self, path):
        path = Path(path)
        if path.is_file() and path not in self.files:
            self.files.append(path)
            self.rebuild()

    def remove(self, path):
        if path in self.files:
            self.files.remove(path)
            self.rebuild()

    def take(self):
        files, self.files = self.files, []
        self.rebuild()
        return files

    def rebuild(self):
        for chip in self.chips:
            self.layout_.removeWidget(chip)
            chip.hide()
            chip.deleteLater()
        self.chips = []
        for path in self.files:
            if path.suffix.lower() in IMAGE_SUFFIXES:
                chip = PictureChip(self.root, path, lambda checked=False, item=path: self.remove(item), self)
                if chip.thumbnail.valid():
                    self.layout_.addWidget(chip)
                    self.chips.append(chip)
                    continue
                # A picture Qt cannot read stays a pill with its name.
                chip.hide()
                chip.deleteLater()
            chip = QtWidgets.QToolButton()
            chip.setText(path.name)
            chip.setIcon(QtGui.QIcon(str(self.root / "assets/icons/close.svg")))
            chip.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            chip.setLayoutDirection(Qt.RightToLeft)
            chip.setToolTip("Remove " + path.name)
            chip.setAccessibleName("Remove attachment " + path.name)
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda checked=False, item=path: self.remove(item))
            self.layout_.addWidget(chip)
            self.chips.append(chip)
        self.setVisible(bool(self.files))
        self.set_points(self.points)
        self.changed.emit()

    def set_points(self, points):
        self.points = points
        for chip in self.chips:
            if isinstance(chip, PictureChip):
                chip.set_points(points)
                continue
            height = max(16, round(points * 2.1))
            set_font(chip, "QToolButton { background:@recessed_background; border:1px solid @field_border; border-radius:%dpx; padding:0px %dpx; color:@text; min-height:0; }" % (height // 2, max(4, height // 3)), points - 1)
            chip.setFixedHeight(height)
            chip.setIconSize(QtCore.QSize(height - 8, height - 8))


def attachment_prompt(text, files):
    """The agent reads attachments from their paths; the user sees only their names."""
    if not files:
        return text
    return text + "\n\n" + ATTACHMENT_HEADER + "\n" + "\n".join("- " + str(path) for path in files)


def strip_caption(caption, files):
    """The typed text of a saved bubble: its caption without the Attached line added for its files."""
    if files:
        marker = "Attached: " + ", ".join(Path(path).name for path in files)
        if caption == marker:
            return ""
        if caption.endswith("\n\n" + marker):
            return caption[:-len(marker) - 2]
    return caption


def attachment_caption(text, files):
    if not files:
        return text
    return (text + "\n\n" if text else "") + "Attached: " + ", ".join(path.name for path in files)


class MessageQueue(QtWidgets.QFrame):
    """Messages written while the agent works; each is sent in turn and can be sent now, changed or removed before it starts."""
    changed = QtCore.Signal()
    send_requested = QtCore.Signal(int)
    edit_requested = QtCore.Signal(int)

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = root
        self.setObjectName("chatQueue")
        themes.set_style(self, QUEUE_STYLE)
        self.items = []
        self.files = []
        self.rows = []
        self.points = 11
        self.layout_ = QtWidgets.QVBoxLayout(self)
        self.layout_.setContentsMargins(8, 4, 4, 4)
        self.layout_.setSpacing(2)
        self.title = QtWidgets.QLabel()
        self.layout_.addWidget(self.title)
        self.hide()

    def add(self, text, files=None):
        self.items.append(text)
        self.files.append(list(files or []))
        self.rebuild()

    def remove(self, index):
        if 0 <= index < len(self.items):
            del self.items[index]
            del self.files[index]
            self.rebuild()

    def take(self, index=0):
        if not 0 <= index < len(self.items):
            return None, []
        text, files = self.items.pop(index), self.files.pop(index)
        self.rebuild()
        return text, files

    def move_first(self, index):
        if 0 < index < len(self.items):
            self.items.insert(0, self.items.pop(index))
            self.files.insert(0, self.files.pop(index))
            self.rebuild()

    def clear(self):
        self.items = []
        self.files = []
        self.rebuild()

    def rebuild(self):
        for row in self.rows:
            self.layout_.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = []
        for index, text in enumerate(self.items):
            row = QtWidgets.QWidget(self)
            row.setStyleSheet("background:transparent")
            line = QtWidgets.QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            label = QtWidgets.QLabel(first_line(attachment_caption(text, self.files[index]).replace("\n\n", " - ")))
            label.setTextFormat(Qt.PlainText)
            label.setToolTip(attachment_caption(text, self.files[index]))
            label.setMinimumWidth(0)
            label.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
            line.addWidget(label, 1)
            buttons = QtWidgets.QHBoxLayout()
            buttons.setSpacing(2)
            for name, icon_name, tip, handler in (
                    ("send", "send", "Send now; a reply that is still running is stopped first", lambda checked=False, number=index: self.send_requested.emit(number)),
                    ("edit", "pencil", "Edit: take this message out of the queue and back into the message box", lambda checked=False, number=index: self.edit_requested.emit(number)),
                    ("remove", "close", "Remove from the queue", lambda checked=False, number=index: self.remove(number))):
                button = action(self.root, icon_name, tip, handler)
                button.setToolButtonStyle(Qt.ToolButtonIconOnly)
                button.setToolTip(tip)
                button.setAccessibleName("{} queued message {}".format(name.capitalize(), index + 1))
                buttons.addWidget(button)
                setattr(row, name + "_button", button)
            line.addLayout(buttons)
            self.layout_.addWidget(row)
            self.rows.append(row)
        self.setVisible(bool(self.items))
        self.set_points(self.points)
        self.changed.emit()

    def set_points(self, points):
        self.points = points
        count = len(self.items)
        self.title.setText("Queued, sent when the agent finishes" if count == 1 else "{} queued, sent one by one when the agent finishes".format(count))
        set_font(self.title, "QLabel { color:@muted_text; background:transparent; }", points - 2)
        size = max(14, round(points * 1.7))
        for row in self.rows:
            label = row.findChild(QtWidgets.QLabel)
            set_font(label, "QLabel { color:@text; background:transparent; }", points - 1)
            for button in (row.send_button, row.edit_button, row.remove_button):
                themes.set_style(button, "QToolButton { min-height:0; padding:0; border-radius:3px; }")
                button.setFixedSize(size, size)
                button.setIconSize(QtCore.QSize(size - 6, size - 6))


HISTORY_ROW_STYLE = ("QFrame#historyRow { background:transparent; border:none; border-radius:6px; }"
                     " QFrame#historyRow:hover { background:@recessed_background; }"
                     " QFrame#historyRow[current=\"true\"] { background:@selection_background; }"
                     " QFrame#historyRow QLabel { background:transparent; }")
HISTORY_DELETE_STYLE = ("QToolButton { background:transparent; border:none; border-radius:4px; padding:0px; min-height:0; }"
                        " QToolButton:hover { background:@button_hover_background; }")
HISTORY_SEARCH_STYLE = ("QLineEdit { background:@field_background; color:@field_text; border:1px solid @field_border;"
                        " border-radius:6px; padding:2px 6px; selection-background-color:@selection_background; }"
                        " QLineEdit:focus { border-color:@focus_border; }"
                        # The clear button is a tool button: with the panel's button height it sat below the middle.
                        " QLineEdit QToolButton { min-height:0; min-width:0; padding:0px; border:none; background:transparent; }")
HISTORY_RENAME_STYLE = ("QLineEdit { background:@field_background; color:@field_text; border:1px solid @focus_border; border-radius:4px;"
                        " padding:0px 3px; min-height:0; selection-background-color:@selection_background; }")
HISTORY_CONFIRM_STYLE = "QFrame#historyConfirm { background:@log_warning_background; border:1px solid @log_warning; border-radius:6px; } QFrame#historyConfirm QLabel { background:transparent; color:@text; }"


def format_when(stamp, now=None):
    """Today's chats show the time, this year's the day and time, older ones the date."""
    try:
        moment = time.localtime(float(stamp))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""
    today = time.localtime(now if now is not None else time.time())
    clock = "{}:{:02d}".format(moment.tm_hour, moment.tm_min)
    if moment.tm_year == today.tm_year and moment.tm_yday == today.tm_yday:
        return "Today " + clock
    if moment.tm_year == today.tm_year and moment.tm_yday == today.tm_yday - 1:
        return "Yesterday " + clock
    month = time.strftime("%b", moment)
    if moment.tm_year == today.tm_year:
        return "{} {}, {}".format(month, moment.tm_mday, clock)
    return "{} {}, {}".format(month, moment.tm_mday, moment.tm_year)


def elided(text, points, width, bold=False):
    font = QtGui.QFont("Segoe UI")
    font.setPointSizeF(points)
    font.setBold(bold)
    return QtGui.QFontMetrics(font).elidedText(text, Qt.ElideRight, max(20, width))


class TitleEdit(QtWidgets.QLineEdit):
    """The title of a chat while it is renamed: Enter or a click elsewhere keeps the text, Esc leaves the old one."""
    closed = QtCore.Signal(bool)

    def __init__(self, text):
        super().__init__(text)
        self.done = False
        self.setMaxLength(120)
        self.setAccessibleName("New name of the chat")

    def close_with(self, keep):
        if not self.done:
            self.done = True
            # The row goes away with its editor, so never inside the editor's own event.
            QtCore.QTimer.singleShot(0, lambda: self.closed.emit(keep))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
            self.close_with(event.key() != Qt.Key_Escape)
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        # The menu of the editor takes the focus for a moment only.
        if event.reason() != Qt.PopupFocusReason:
            self.close_with(True)


class HistoryRow(QtWidgets.QFrame):
    """One saved chat: its title, agent and time; a click opens it, the pencil renames it, the bin asks to delete it."""
    def __init__(self, popup, entry, current):
        super().__init__()
        self.popup = popup
        self.entry = entry
        self.setObjectName("historyRow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setProperty("current", bool(current))
        self.setCursor(Qt.PointingHandCursor)
        themes.set_style(self, HISTORY_ROW_STYLE)
        layout = QtWidgets.QHBoxLayout(self)
        self.row_layout = layout
        layout.setSpacing(6)
        text = QtWidgets.QVBoxLayout()
        text.setSpacing(1)
        text.setContentsMargins(0, 0, 0, 0)
        self.title = QtWidgets.QLabel()
        self.meta = QtWidgets.QLabel()
        for label in (self.title, self.meta):
            label.setTextFormat(Qt.PlainText)
            text.addWidget(label)
        layout.addLayout(text, 1)
        self.text_layout = text
        self.editor = None
        self.rename = self.row_button("pencil", "Rename this chat", "Rename chat ", self.start_rename)
        self.delete = self.row_button("trash-2", "Delete this chat from the history", "Delete chat ", lambda: popup.ask_delete(entry))
        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(0)
        buttons.addWidget(self.rename)
        buttons.addWidget(self.delete)
        layout.addLayout(buttons)
        self.setAccessibleName(str(entry.get("title", "")))

    def row_button(self, icon_name, tip, name, handler):
        button = QtWidgets.QToolButton()
        button.setIcon(QtGui.QIcon(str(self.popup.view.root / "assets/icons" / (icon_name + ".svg"))))
        button.setToolTip(tip)
        button.setAccessibleName(name + str(self.entry.get("title", "")))
        button.setCursor(Qt.ArrowCursor)
        themes.set_style(button, HISTORY_DELETE_STYLE)
        policy = button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        button.setSizePolicy(policy)
        button.clicked.connect(lambda checked=False: handler())
        button.hide()
        return button

    def start_rename(self):
        """The title becomes a text field in its own place; the row keeps its height."""
        if self.editor is not None or self.popup.pending is not None:
            return
        self.setFixedHeight(self.height())
        self.editor = TitleEdit(str(self.entry.get("title") or ""))
        set_font(self.editor, HISTORY_RENAME_STYLE, self.points)
        # The frame takes its room from the row's own margin above, so the text keeps its full height.
        extra = 4
        margins = self.row_layout.contentsMargins()
        self.row_layout.setContentsMargins(margins.left(), max(0, margins.top() - extra // 2), margins.right(), max(0, margins.bottom() - extra // 2))
        self.editor.setFixedHeight(self.title.height() + extra)
        self.editor.closed.connect(lambda keep: self.popup.finish_rename(self.entry, self.editor.text() if keep else None))
        self.text_layout.insertWidget(0, self.editor)
        self.title.hide()
        self.setCursor(Qt.ArrowCursor)
        self.editor.selectAll()
        self.editor.setFocus(Qt.OtherFocusReason)

    def set_points(self, points, width):
        self.points = points
        tiny = points <= 8
        self.row_layout.setContentsMargins(6 if tiny else 9, 3 if tiny else 5, 4 if tiny else 6, 3 if tiny else 5)
        edge = max(16, int(points * 2))
        for button in (self.rename, self.delete):
            button.setFixedSize(edge, edge)
            button.setIconSize(QtCore.QSize(edge - 6, edge - 6))
        set_font(self.title, "QLabel { color:@text; background:transparent; }", points)
        set_font(self.meta, "QLabel { color:@muted_text; background:transparent; }", points - 2)
        room = width - self.row_layout.contentsMargins().left() - self.row_layout.contentsMargins().right() - 2 * edge - 6
        self.title.setText(elided(str(self.entry.get("title") or "New chat"), points, room))
        agent = adapter_for(self.entry.get("client") or "").label if self.entry.get("client") in [adapter.identifier for adapter in ADAPTERS] else "Agent"
        when = format_when(self.entry.get("updated"))
        # A chat found by its messages shows the found place instead of the agent.
        found = self.entry.get("snippet")
        self.meta.setText(elided("{} · {}".format(when, found) if found else "{} · {}".format(agent, when), points - 2, room))

    def enterEvent(self, event):
        self.rename.show()
        self.delete.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.rename.hide()
        self.delete.hide()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.editor is None and self.rect().contains(event.pos()):
            self.popup.choose(self.entry.get("id"))
            return
        super().mouseReleaseEvent(event)


class ChatHistoryPopup(QtWidgets.QFrame):
    """Saved chats under the History button: search, open, rename, delete one or clear all, with a confirmation inside."""
    VISIBLE_ROWS = 8

    def __init__(self, view):
        super().__init__(view, Qt.Popup | Qt.FramelessWindowHint)
        self.view = view
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAccessibleName("Chat history")
        self.pending = None
        layout = QtWidgets.QVBoxLayout(self)
        self.outer = layout
        header = QtWidgets.QHBoxLayout()
        header.setSpacing(6)
        self.heading = QtWidgets.QLabel("Chat History")
        self.count = QtWidgets.QLabel()
        header.addWidget(self.heading)
        header.addStretch(1)
        header.addWidget(self.count)
        layout.addLayout(header)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search chats")
        self.search.setClearButtonEnabled(True)
        self.search.setToolTip("Finds words in the titles and in the messages")
        self.search.setAccessibleName("Search chats by title and messages")
        self.search.textChanged.connect(self.fill)
        self.search.returnPressed.connect(self.open_first)
        layout.addWidget(self.search)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        themes.set_style(self.scroll, "QScrollArea { background:transparent; border:none; } QScrollArea > QWidget > QWidget#historyList { background:transparent; }")
        self.list_widget = QtWidgets.QWidget()
        self.list_widget.setObjectName("historyList")
        self.rows_layout = QtWidgets.QVBoxLayout(self.list_widget)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(1)
        self.rows_layout.addStretch(1)
        self.scroll.setWidget(self.list_widget)
        self.scroll.viewport().setAutoFillBackground(False)
        layout.addWidget(self.scroll, 1)
        self.empty = QtWidgets.QLabel()
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty)
        footer = QtWidgets.QHBoxLayout()
        footer.setSpacing(6)
        self.note = QtWidgets.QLabel()
        self.note.setWordWrap(True)
        self.clear_button = QtWidgets.QToolButton()
        self.clear_button.setText("Clear History")
        self.clear_button.setToolTip("Delete all saved chats from this panel")
        self.clear_button.clicked.connect(lambda: self.ask_delete(None))
        footer.addWidget(self.note, 1)
        footer.addWidget(self.clear_button, 0, Qt.AlignVCenter)
        layout.addLayout(footer)
        self.confirm = QtWidgets.QFrame()
        self.confirm.setObjectName("historyConfirm")
        self.confirm.setAttribute(Qt.WA_StyledBackground, True)
        themes.set_style(self.confirm, HISTORY_CONFIRM_STYLE)
        confirm = QtWidgets.QVBoxLayout(self.confirm)
        self.confirm_layout = confirm
        self.confirm_text = QtWidgets.QLabel()
        self.confirm_text.setWordWrap(True)
        self.confirm_text.setTextFormat(Qt.PlainText)
        confirm.addWidget(self.confirm_text)
        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(6)
        buttons.addStretch(1)
        self.keep_button = QtWidgets.QToolButton()
        self.keep_button.setText("Keep")
        self.keep_button.clicked.connect(self.cancel_delete)
        self.delete_button = QtWidgets.QToolButton()
        self.delete_button.setText("Delete")
        self.delete_button.clicked.connect(self.confirm_delete)
        buttons.addWidget(self.keep_button)
        buttons.addWidget(self.delete_button)
        confirm.addLayout(buttons)
        self.confirm.hide()
        layout.addWidget(self.confirm)
        self.rows = []

    def points(self):
        return self.view.points

    def style_controls(self):
        points = self.points()
        tiny = points <= 8
        pad = 6 if tiny else 9
        self.outer.setContentsMargins(pad, pad, pad, pad)
        self.outer.setSpacing(4 if tiny else 6)
        set_font(self.heading, "QLabel { color:@text; background:transparent; font-weight:600; }", points)
        set_font(self.count, "QLabel { color:@muted_text; background:transparent; }", points - 2)
        set_font(self.search, HISTORY_SEARCH_STYLE, points - 1)
        set_font(self.empty, "QLabel { color:@muted_text; background:transparent; }", points - 1)
        set_font(self.note, "QLabel { color:@muted_text; background:transparent; }", points - 2)
        set_font(self.confirm_text, "QLabel { color:@text; background:transparent; }", points - 1)
        self.confirm_layout.setContentsMargins(pad, pad - 2, pad, pad - 2)
        small = 18 if tiny else max(20, int(points * 2.1))
        type_size = max(7, points - 2)
        for button, base in ((self.clear_button, DESTRUCTIVE_STYLE), (self.keep_button, INSTALL_STYLE), (self.delete_button, DESTRUCTIVE_STYLE)):
            themes.set_style(button, base + " QToolButton { font-size:%dpt; min-height:0; padding:0px %dpx; border-radius:%dpx; }" % (type_size, 5 if tiny else 9, 4 if tiny else 6))
            button.setFixedHeight(small)

    def show_for(self, anchor):
        self.pending = None
        self.confirm.hide()
        self.search.clear()
        self.style_controls()
        points = self.points()
        field = self.view.field
        side = self.view.toolbar.contentsMargins().left()
        width = max(180, min(int(points * 34), field.width() - 2 * side))
        self.setFixedWidth(width)
        self.fill()
        right = anchor.mapToGlobal(QtCore.QPoint(anchor.width(), anchor.height() + 4))
        left = field.mapToGlobal(QtCore.QPoint(side, 0)).x()
        point = QtCore.QPoint(max(left, right.x() - width), right.y())
        screen = QtGui.QGuiApplication.screenAt(anchor.mapToGlobal(anchor.rect().center()))
        if screen is not None:
            area = screen.availableGeometry()
            point.setX(max(area.left(), min(point.x(), area.right() - width)))
            if point.y() + self.height() > area.bottom():
                point.setY(max(area.top(), anchor.mapToGlobal(QtCore.QPoint(0, 0)).y() - self.height() - 4))
        self.move(point)
        self.show()
        self.raise_()
        self.search.setFocus(Qt.PopupFocusReason)

    def fill(self, *args):
        for row in self.rows:
            self.rows_layout.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = []
        everything = self.view.store.entries()
        entries = self.view.store.search(self.search.text())
        points = self.points()
        inner = self.width() - self.outer.contentsMargins().left() - self.outer.contentsMargins().right() - 10
        for entry in entries:
            row = HistoryRow(self, entry, entry.get("id") == self.view.chat_id)
            row.set_points(points, inner)
            self.rows_layout.insertWidget(self.rows_layout.count() - 1, row)
            self.rows.append(row)
        total = len(everything)
        self.count.setText("{} chat{}".format(total, "" if total == 1 else "s") if total else "")
        # Search looks inside the messages too, so it helps as soon as there are a few chats.
        self.search.setVisible(total > 2)
        self.scroll.setVisible(bool(entries))
        self.empty.setVisible(not entries)
        self.empty.setText("No chats match this search." if everything else "No saved chats yet. Each conversation is kept here when you start a new one.")
        self.note.setText("Kept on this computer only.")
        self.clear_button.setVisible(bool(total))
        self.clear_button.setEnabled(not self.view.busy())
        row_height = self.rows[0].sizeHint().height() if self.rows else 0
        visible = min(len(self.rows), self.VISIBLE_ROWS)
        self.scroll.setFixedHeight(visible * row_height + max(0, visible - 1) * self.rows_layout.spacing() + 2 if visible else 0)
        self.adjustSize()

    def open_first(self):
        if self.rows:
            self.choose(self.rows[0].entry.get("id"))

    def choose(self, identifier):
        if self.pending is not None or not identifier:
            return
        self.hide()
        self.view.open_chat(identifier)

    def finish_rename(self, entry, name):
        if name is not None and name != entry.get("title"):
            self.view.rename_chat(entry.get("id"), name)
        self.fill()

    def ask_delete(self, entry):
        """entry None means every chat. The agent's own sessions stay untouched either way."""
        self.pending = entry if entry is not None else "all"
        keep = "Pictures pasted into {} go to the Recycle Bin. Claude Code, Codex and OpenCode keep their own sessions on this computer.".format("them" if entry is None else "it")
        if entry is None:
            total = len(self.view.store.entries())
            text = "Delete all {} chat{} from the panel history? {}".format(total, "" if total == 1 else "s", keep)
            self.delete_button.setText("Delete All")
        else:
            text = "Delete “{}” from the panel history? {}".format(entry.get("title") or "New chat", keep)
            self.delete_button.setText("Delete")
        self.confirm_text.setText(text)
        self.confirm.show()
        self.adjustSize()

    def cancel_delete(self):
        self.pending = None
        self.confirm.hide()
        self.adjustSize()

    def confirm_delete(self):
        pending, self.pending = self.pending, None
        self.confirm.hide()
        if pending == "all":
            self.view.clear_chats()
        elif isinstance(pending, dict):
            self.view.delete_chat(pending.get("id"))
        self.fill()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor(themes.style("@field_border")), 1))
        painter.setBrush(QtGui.QColor(themes.style("@dropdown_background")))
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        painter.end()


RESUME_STYLE = "QFrame#chatResume { background:@recessed_background; border:1px solid @field_border; border-radius:6px; } QFrame#chatResume QLabel { background:transparent; }"


class ChatView(QtWidgets.QWidget):
    """The chat page of the panel. The agent runs as an owned background process; Qt is touched only here."""
    reply_finished = QtCore.Signal()

    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.root = Path(client.root)
        self.session = ""
        self.run = None
        self.current = None
        self.points = 11
        self.messages = []
        # Saved chats: the open one has an id once it holds a message; an old chat whose session is gone is read-only.
        self.store = ChatStore(Path(getattr(client, "state_directory", self.root)) / "chat")
        self.chat_id = ""
        self.chat_created = None
        self.chat_name = ""
        self.context_note = ""
        self.read_only = False
        self.history_popup = None
        settings = getattr(client, "settings", None)
        self.client_id = settings.get("chat", "client", "claudeCode") if settings else "claudeCode"
        if self.client_id not in [adapter.identifier for adapter in ADAPTERS]:
            self.client_id = "claudeCode"
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        self.field = QtWidgets.QWidget()
        self.field.setObjectName("chatField")
        self.field.setAttribute(Qt.WA_StyledBackground, True)
        themes.set_style(self.field, FIELD_STYLE)
        field = QtWidgets.QVBoxLayout(self.field)
        field.setContentsMargins(1, 1, 1, 1)
        field.setSpacing(0)
        toolbar = QtWidgets.QHBoxLayout()
        self.toolbar = toolbar
        toolbar.setContentsMargins(8, 6, 8, 6)
        toolbar.setSpacing(8)
        self.picker = ThemedComboBox(self.root)
        self.picker.setAccessibleName("AI agent for chat")
        for adapter in ADAPTERS:
            self.picker.addItem(adapter.label, adapter.identifier)
        self.picker.setCurrentIndex(max(0, self.picker.findData(self.client_id)))
        self.picker.currentIndexChanged.connect(self.choose_client)
        toolbar.addWidget(self.picker)
        # Model and effort for the selected agent sit small under the message box, next to the microphone.
        self.model_picker = MiniCombo(self.root)
        self.model_picker.setAccessibleName("Model")
        self.model_picker.setToolTip("Model the agent uses")
        self.effort_picker = MiniCombo(self.root)
        self.effort_picker.setAccessibleName("Effort")
        self.effort_picker.setToolTip("How hard the agent thinks: higher is slower and uses more tokens")
        self.model_picker.currentIndexChanged.connect(self.choose_model)
        self.effort_picker.currentIndexChanged.connect(self.choose_effort)
        toolbar.addStretch(1)
        self.history_button = action(self.root, "history", "History", self.show_history)
        self.history_button.setToolTip("Earlier chats: open one to continue it, or delete them")
        self.history_button.setAccessibleName("Chat history")
        toolbar.addWidget(self.history_button)
        self.new_button = action(self.root, "plus", "New Chat", self.new_chat)
        self.new_button.setToolTip("Start a new chat; this one stays in History")
        toolbar.addWidget(self.new_button)
        field.addLayout(toolbar)
        rule = QtWidgets.QFrame()
        rule.setFixedHeight(1)
        themes.set_style(rule, "background:@journal_border; border:none;")
        field.addWidget(rule)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        themes.set_style(self.scroll, "QScrollArea { background:transparent; border:none; } QScrollArea > QWidget > QWidget#chatContent { background:transparent; }")
        self.content = QtWidgets.QWidget()
        self.content.setObjectName("chatContent")
        self.list = QtWidgets.QVBoxLayout(self.content)
        self.list.setContentsMargins(14, 12, 14, 12)
        self.list.setSpacing(14)
        self.list.addStretch(1)
        self.scroll.setWidget(self.content)
        self.scroll.viewport().setAutoFillBackground(False)
        self.content.setAutoFillBackground(False)
        # Right-clicks anywhere in the conversation (steps, captions, bubbles, empty space) reach one menu.
        self.content.installEventFilter(self)
        self.scroll.viewport().installEventFilter(self)
        field.addWidget(self.scroll, 1)
        # Floats over the conversation while the user reads further up; it never takes room in the layout.
        self.latest_button = action(self.root, "arrow-down", "Go to Latest", self.scroll_to_latest, self.scroll)
        self.latest_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.latest_button.setToolTip("Go to the latest message")
        self.latest_button.setAccessibleName("Go to the latest message")
        self.latest_button.setMinimumSize(0, 0)
        self.latest_button.hide()
        self.empty = self.build_empty_state()
        self.list.insertWidget(0, self.empty)
        outer.addWidget(self.field, 1)
        # The message box sits inside the chat field, below the conversation, and grows with its lines.
        self.composer = QtWidgets.QFrame()
        self.composer.setObjectName("chatComposer")
        themes.set_style(self.composer, COMPOSER_STYLE)
        composer = QtWidgets.QHBoxLayout(self.composer)
        self.composer_layout = composer
        composer.setContentsMargins(8, 4, 4, 4)
        composer.setSpacing(8)
        self.input = ChatInput()
        self.input.submitted.connect(self.send_or_stop)
        self.input.textChanged.connect(self.update_send_button)
        self.input.focus_changed = self.composer_focus
        composer.addWidget(self.input, 1, Qt.AlignVCenter)
        self.attach_button = action(self.root, "paperclip", "Attach Files", self.choose_files)
        self.attach_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.attach_button.setToolTip("Attach images, PDFs or other files; you can also drop files here or paste a picture")
        self.viewport_button = action(self.root, "viewport-capture", "Attach Viewport", self.attach_viewport)
        self.viewport_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.viewport_button.setToolTip("Attach a picture of the active 3ds Max viewport as it is now (only the viewport, not the screen); it is sent with your next message")
        self.viewport_button.setAccessibleName("Attach a picture of the active viewport")
        self.mic_button = action(self.root, "mic", "Dictate", self.dictate)
        self.mic_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.mic_button.setToolTip("Dictate with Windows voice typing (Win+H); speak, then press Enter to send")
        self.mic_button.setAccessibleName("Dictate with Windows voice typing")
        self.send_button = action(self.root, "send", "Send", self.send_or_stop)
        self.send_button.setFocusPolicy(Qt.StrongFocus)
        # The microphone sits right beside Send, as one group of message box actions.
        self.composer_actions = QtWidgets.QHBoxLayout()
        self.composer_actions.setContentsMargins(0, 0, 0, 0)
        self.composer_actions.setSpacing(2)
        self.composer_actions.addWidget(self.viewport_button)
        self.composer_actions.addWidget(self.attach_button)
        self.composer_actions.addWidget(self.send_button)
        composer.addLayout(self.composer_actions)
        composer.setAlignment(self.composer_actions, Qt.AlignBottom)
        holder = QtWidgets.QVBoxLayout()
        self.holder = holder
        holder.setContentsMargins(8, 6, 8, 8)
        self.queue = MessageQueue(self.root, self)
        self.queue.changed.connect(self.update_send_button)
        self.queue.send_requested.connect(self.send_queued_now)
        self.queue.edit_requested.connect(self.edit_queued)
        self.attachments = AttachmentBar(self.root, self)
        self.attachments.changed.connect(self.update_send_button)
        self.input.attach_files = lambda files: [self.attachments.add(path) for path in files]
        self.input.attach_image = self.attach_image
        self.input.sent_texts = self.sent_texts
        self.input.field_height = self.field.height
        holder.setSpacing(4)
        self.resume_bar = QtWidgets.QFrame()
        self.resume_bar.setObjectName("chatResume")
        self.resume_bar.setAttribute(Qt.WA_StyledBackground, True)
        themes.set_style(self.resume_bar, RESUME_STYLE)
        resume = QtWidgets.QHBoxLayout(self.resume_bar)
        self.resume_layout = resume
        resume.setSpacing(8)
        self.resume_label = QtWidgets.QLabel()
        self.resume_label.setWordWrap(True)
        self.resume_label.setTextFormat(Qt.PlainText)
        resume.addWidget(self.resume_label, 1)
        self.resume_button = QtWidgets.QToolButton()
        self.resume_button.setText("Continue in New Chat")
        self.resume_button.setToolTip("Start a new chat that gets this conversation as context")
        self.resume_button.clicked.connect(self.continue_in_new_chat)
        resume.addWidget(self.resume_button, 0, Qt.AlignVCenter)
        self.resume_bar.hide()
        holder.addWidget(self.resume_bar)
        holder.addWidget(self.queue)
        holder.addWidget(self.attachments)
        holder.addWidget(self.composer)
        self.options_bar = QtWidgets.QHBoxLayout()
        self.options_bar.setContentsMargins(0, 0, 0, 0)
        self.options_bar.setSpacing(2)
        self.options_bar.addWidget(self.model_picker)
        self.options_bar.addWidget(self.effort_picker)
        self.options_bar.addWidget(self.mic_button)
        self.options_bar.addStretch(1)
        holder.addLayout(self.options_bar)
        field.addLayout(holder)
        self.fill_model_pickers()
        self.following = True
        self.scroll.verticalScrollBar().valueChanged.connect(self.track_follow)
        self.scroll.verticalScrollBar().rangeChanged.connect(self.keep_following)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.tick)
        self.pending_next = False
        self.send_next = False
        self.setAcceptDrops(True)
        self.set_running(False)
        self.restore_history()
        self.rerender()

    def keyPressEvent(self, event):
        # Reached from the message box and from any text of the conversation: they leave Esc to their parents.
        if event.key() == Qt.Key_Escape:
            if self.busy():
                self.stop()
            # Never passed on: the panel closes on Esc, and the agent may have finished just before the key was pressed.
            event.accept()
            return
        super().keyPressEvent(event)

    def sent_texts(self):
        """What the user typed in this chat, newest first, without repeats in a row."""
        texts = []
        for widget in reversed(self.messages):
            if isinstance(widget, UserMessage) and widget.message.strip() and (not texts or texts[-1] != widget.message):
                texts.append(widget.message)
        return texts

    def eventFilter(self, watched, event):
        if event.type() == QtCore.QEvent.ContextMenu and watched in (self.content, self.scroll.viewport()):
            position = event.globalPos()
            target = self.content.childAt(self.content.mapFromGlobal(position)) or self.content
            self.show_context_menu(target, position)
            return True
        if event.type() == QtCore.QEvent.Resize and watched is self.scroll.viewport():
            self.place_latest()
        return super().eventFilter(watched, event)

    def scroll_to_latest(self):
        self.following = True
        self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum())
        self.update_latest()

    def update_latest(self):
        """The button shows only when the end of the conversation is out of view."""
        bar = self.scroll.verticalScrollBar()
        self.latest_button.setVisible(bool(self.messages) and not self.following and bar.maximum() - bar.value() > 8)
        self.latest_button.raise_()

    def place_latest(self):
        view, button = self.scroll.viewport(), self.latest_button
        button.move(view.x() + (view.width() - button.width()) // 2, view.y() + view.height() - button.height() - max(4, button.height() // 4))

    def menu_context(self, widget, position):
        """What is under the pointer: the message, a code block, a text widget, a link and the selection."""
        message = code = text = None
        node = widget
        while node is not None and node is not self.content and node is not self:
            if isinstance(node, CodeSegment) and code is None:
                code = node
            if isinstance(node, (AutoHeightBrowser, CodeEditor)) and text is None:
                text = node
            if isinstance(node, (AssistantMessage, UserMessage)) and message is None:
                message = node
            node = node.parentWidget()
        if text is None and isinstance(message, UserMessage) and (widget is message.label or message.bubble.isAncestorOf(widget) or widget is message.bubble):
            text = message.label
        link = ""
        if isinstance(text, AutoHeightBrowser):
            link = text.anchorAt(text.viewport().mapFromGlobal(position))
        if isinstance(text, QtWidgets.QLabel):
            selection = text.selectedText()
        elif text is not None:
            # The fragment's plain text turns table cells and paragraphs into lines, unlike selectedText().
            selection = text.textCursor().selection().toPlainText()
        else:
            selection = ""
        return {"message": message, "code": code, "text": text, "link": link, "selection": selection}

    def message_text(self, message):
        if isinstance(message, UserMessage):
            return message.label.text()
        if isinstance(message, AssistantMessage) and message is not self.current:
            return message.plain_text()
        return ""

    def chat_markdown(self):
        """The whole conversation as Markdown: who said what, without tool steps, stats or notes."""
        blocks = []
        for widget in self.messages:
            if isinstance(widget, UserMessage):
                blocks.append("**You**\n\n" + widget.label.text())
            elif isinstance(widget, AssistantMessage):
                text = widget.plain_text().strip()
                if text:
                    blocks.append("**{}**\n\n{}".format(widget.caption.text(), text))
            elif isinstance(widget, QtWidgets.QLabel) and widget.text():
                blocks.append("---\n\n_{}_".format(widget.text()))
        return "\n\n".join(blocks)

    def build_context_menu(self, widget, position):
        found = self.menu_context(widget, position)
        clipboard = QtWidgets.QApplication.clipboard()
        menu = chat_menu(self)
        if found["selection"]:
            add_menu_item(menu, self.root, "copy", "Copy", lambda: clipboard.setText(found["selection"]), QtGui.QKeySequence.Copy)
        if found["link"]:
            add_menu_item(menu, self.root, "link-2", "Copy Link", lambda: clipboard.setText(found["link"]))
        if found["code"] is not None and found["code"].source:
            add_menu_item(menu, self.root, "copy", "Copy Code", lambda: clipboard.setText(found["code"].source or ""))
        message_text = self.message_text(found["message"])
        if message_text:
            add_menu_item(menu, self.root, "copy", "Copy Message", lambda: clipboard.setText(message_text))
        if menu.actions():
            menu.addSeparator()
        text = found["text"]
        if text is not None:
            if isinstance(text, QtWidgets.QLabel):
                select = lambda: text.setSelection(0, len(text.text()))
            else:
                select = text.selectAll
            add_menu_item(menu, self.root, "square-dashed", "Select All", select, QtGui.QKeySequence.SelectAll)
        chat_text = self.chat_markdown()
        if chat_text:
            add_menu_item(menu, self.root, "copy", "Copy Chat", lambda: clipboard.setText(self.chat_markdown()))
        if menu.actions() and menu.actions()[-1].isSeparator():
            menu.removeAction(menu.actions()[-1])
        return menu

    def show_context_menu(self, widget, position):
        menu = self.build_context_menu(widget, position)
        if not menu.actions():
            menu.deleteLater()
            return
        try:
            menu.exec_(position)
        finally:
            menu.deleteLater()

    def composer_focus(self, focused):
        self.composer.setProperty("focused", focused)
        self.composer.style().unpolish(self.composer)
        self.composer.style().polish(self.composer)

    def build_empty_state(self):
        empty = QtWidgets.QWidget()
        empty.setObjectName("chatEmpty")
        empty.setStyleSheet("QWidget#chatEmpty { background:transparent; }")
        layout = QtWidgets.QVBoxLayout(empty)
        layout.setContentsMargins(0, 24, 0, 0)
        layout.setSpacing(12)
        self.empty_label = QtWidgets.QLabel()
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setWordWrap(True)
        themes.set_style(self.empty_label, "color:@muted_text; background:transparent;")
        self.empty_label.setTextFormat(Qt.RichText)
        self.empty_label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.empty_label.setOpenExternalLinks(False)
        self.empty_label.linkActivated.connect(self.open_link)
        layout.addWidget(self.empty_label)
        grid = QtWidgets.QGridLayout()
        self.suggestion_grid = grid
        self.suggestion_columns = 2
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        self.suggestions = []
        for index, suggestion in enumerate(SUGGESTIONS):
            label, prompt, changes = suggestion
            chip = QtWidgets.QToolButton()
            chip.setText(label)
            chip.setCursor(Qt.PointingHandCursor)
            chip.setToolTip(prompt + ("\n\nChanges the scene: asks before it starts." if changes else "\n\nRead-only: the scene is not changed."))
            chip.setAccessibleName(label)
            chip.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            themes.set_style(chip, CHIP_STYLE.replace("%PADDING%", "12px"))
            chip.clicked.connect(lambda checked=False, value=suggestion: self.use_suggestion(value))
            grid.addWidget(chip, index // 2, index % 2)
            self.suggestions.append(chip)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        row.addLayout(grid, 4)
        row.addStretch(1)
        layout.addLayout(row)
        # A quiet note under the suggestions: the agent's own app can do more than this compact chat.
        self.empty_hint = QtWidgets.QLabel()
        self.empty_hint.setAlignment(Qt.AlignCenter)
        self.empty_hint.setWordWrap(True)
        self.empty_hint.setTextFormat(Qt.PlainText)
        layout.addWidget(self.empty_hint)
        self.confirm = self.build_confirm()
        layout.addWidget(self.confirm)
        self.update_empty_text()
        return empty

    def build_confirm(self):
        """Inline question for a suggestion that changes the scene: what changes, then Yes or Cancel."""
        card = QtWidgets.QFrame()
        card.setObjectName("chatConfirm")
        themes.set_style(card, CONFIRM_STYLE)
        layout = QtWidgets.QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)
        self.confirm_title = QtWidgets.QLabel()
        self.confirm_title.setTextFormat(Qt.PlainText)
        layout.addWidget(self.confirm_title)
        self.confirm_text = QtWidgets.QLabel()
        self.confirm_text.setTextFormat(Qt.PlainText)
        self.confirm_text.setWordWrap(True)
        layout.addWidget(self.confirm_text)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        self.confirm_no = action(self.root, "close", "Cancel", self.cancel_suggestion)
        self.confirm_yes = action(self.root, "check", "Yes, Change the Scene", self.accept_suggestion)
        # Grey buttons look dirty on the warning card: Yes is green, Cancel is red, both small.
        themes.set_style(self.confirm_no, DESTRUCTIVE_STYLE)
        themes.set_style(self.confirm_yes, INSTALL_STYLE)
        buttons.setSpacing(6)
        buttons.addWidget(self.confirm_no)
        buttons.addWidget(self.confirm_yes)
        layout.addLayout(buttons)
        self.pending_suggestion = None
        card.hide()
        return card

    def update_empty_text(self):
        label = adapter_for(self.client_id).label
        themes.set_label(self.empty_label, link_text("Ask {} to work in this 3ds Max scene. It uses the Max Ultra MCP tools you connected in AI Client Setup.".format(label)))
        note = "This built-in chat has fewer features than the {0} app: for example, it does not ask before each action. For long tasks, the {0} app works best.".format(label)
        self.empty_hint.setText(note)
        # The note leaves with the first message; the agent picker keeps it within reach.
        self.picker.setToolTip(note)

    def open_link(self, address):
        if address == SETUP_LINK:
            self.open_setup()
        elif address.startswith(SIGN_IN_LINK):
            self.open_sign_in(address[len(SIGN_IN_LINK):])
        elif QtCore.QUrl(address).scheme().lower() in ("http", "https"):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(address))

    def open_sign_in(self, identifier):
        """Start the agent's own sign-in; the panel never sees the account or the password."""
        try:
            adapter = adapter_for(identifier)
            executable = find_executable(adapter)
            if executable is None:
                raise OSError(adapter.label + " was not found on this computer")
            start_sign_in(adapter, executable)
            self.log("info", "Sign-in opened for " + adapter.label)
        except (OSError, ValueError) as error:
            self.log("error", "Could not open the sign-in: {}".format(error))

    def open_setup(self):
        """Open AI Client Setup on the page that holds the selected agent: local models for OpenCode, cloud agents otherwise."""
        show = getattr(self.client, "show_onboarding", None)
        if show is None:
            return
        show()
        dialog = getattr(self.client, "dialogs", {}).get("onboarding")
        wanted = "local" if self.client_id == "opencode" else "cloud"
        if dialog is not None and getattr(dialog, "mode", wanted) != wanted and hasattr(dialog, "toggle_mode"):
            dialog.toggle_mode()

    def use_suggestion(self, suggestion):
        label, prompt, changes = suggestion
        if self.run is not None and self.current is not None:
            return
        if not changes:
            self.input.setPlainText(prompt)
            self.send()
            return
        self.pending_suggestion = suggestion
        self.confirm_title.setText(label + "?")
        self.confirm_text.setText("This changes the open scene. " + changes + " Save the scene first if you want a way back. The agent reports what it changed.")
        self.confirm.show()
        self.confirm_yes.setFocus()

    def cancel_suggestion(self):
        self.pending_suggestion = None
        self.confirm.hide()

    def accept_suggestion(self):
        suggestion, self.pending_suggestion = self.pending_suggestion, None
        self.confirm.hide()
        if suggestion is not None:
            self.input.setPlainText(suggestion[1])
            self.send()

    def resolved_models(self):
        """The model each choice opened last time, as the agent reported it: shows versions in the picker."""
        try:
            data = json.loads(self.setting("resolved_" + self.client_id, "{}") or "{}")
        except ValueError:
            data = {}
        return {str(key): str(value) for key, value in data.items()} if isinstance(data, dict) else {}

    def remember_model(self, choice, model):
        if not model:
            return
        resolved = self.resolved_models()
        if resolved.get(choice) == model:
            return
        resolved[choice] = model
        save = getattr(self.client, "save_setting", None)
        if save:
            save("chat", {"resolved_" + self.client_id: json.dumps(resolved, sort_keys=True)})
        index = self.model_picker.findData(choice)
        labels = dict(adapter_for(self.client_id).models(resolved))
        if index >= 0 and choice in labels:
            self.model_picker.setItemText(index, labels[choice])
            self.model_picker.fit_width()

    def maybe_ask_support(self, message, elapsed):
        """A long reply did real work: ask for support under it, at most once in 15 minutes across restarts."""
        if elapsed < SUPPORT_AFTER_SECONDS:
            return
        now = time.time()
        try:
            last = float(self.setting("supportShownAt", "0") or 0)
        except (TypeError, ValueError):
            last = 0.0
        if 0 <= now - last < SUPPORT_INTERVAL_SECONDS:
            return
        donate = getattr(self.client, "donate", None)
        if donate is None:
            return
        message.add_support(elapsed, lambda checked=False: donate())
        save = getattr(self.client, "save_setting", None)
        if save:
            save("chat", {"supportShownAt": str(int(now))})

    def setting(self, key, default=""):
        settings = getattr(self.client, "settings", None)
        return settings.get("chat", key, default) if settings else default

    REFRESH_MODELS = "__refresh__"
    MODEL_STATUS = "__status__"

    def fill_model_pickers(self):
        """Models and effort levels of the selected agent, with the last choice for that agent selected again."""
        adapter = adapter_for(self.client_id)
        listed = self.client_id == "opencode"
        if listed and OPENCODE_MODELS.snapshot()[0] == "idle":
            self.refresh_models()
        self.filling = True
        self.model_picker.clear()
        for value, label in adapter.models(self.resolved_models()):
            self.model_picker.addItem(label, value)
        tip = "Model the agent uses"
        if listed:
            # OpenCode's own list: Auto, the models it reports (local ones first), its state and a refresh entry.
            state, models, error = OPENCODE_MODELS.snapshot()
            status = {"loading": "Loading models...", "failed": "No model list"}.get(state)
            if status:
                self.model_picker.addItem(status, self.MODEL_STATUS)
                self.model_picker.model().item(self.model_picker.count() - 1).setEnabled(False)
            self.model_picker.addItem("Refresh Model List", self.REFRESH_MODELS)
            if state == "failed":
                tip = error + " The chat uses OpenCode's own model."
            elif state == "loading":
                tip = "OpenCode is listing its models; until then it uses its own model."
            else:
                tip = "Model OpenCode uses; Auto keeps its own. Refresh after starting Ollama or another local server."
        self.model_picker.setToolTip(tip)
        model = self.setting("model_" + self.client_id, adapter.default_model())
        index = self.model_picker.findData(model) if model not in (self.REFRESH_MODELS, self.MODEL_STATUS) else -1
        if index < 0:
            # A saved model that is no longer listed falls back to the agent's own default.
            index = max(0, self.model_picker.findData(adapter.default_model()))
        self.model_picker.setCurrentIndex(index)
        self.model_picker.setVisible(self.model_picker.count() > 1)
        self.model_picker.fit_width()
        self.filling = False
        self.fill_effort_picker()

    def refresh_models(self):
        """List OpenCode's models in the background; the picker fills in when the list arrives."""
        OPENCODE_MODELS.start()
        if not hasattr(self, "models_timer"):
            self.models_timer = QtCore.QTimer(self)
            self.models_timer.setInterval(300)
            self.models_timer.timeout.connect(self.check_models)
        self.models_timer.start()

    def check_models(self):
        if OPENCODE_MODELS.snapshot()[0] == "loading":
            return
        self.models_timer.stop()
        if self.client_id == "opencode":
            self.fill_model_pickers()

    def picked_model(self):
        value = self.model_picker.currentData() or ""
        return "" if self.model_picker.isHidden() or value in (self.REFRESH_MODELS, self.MODEL_STATUS) else value

    def fill_effort_picker(self):
        adapter = adapter_for(self.client_id)
        model = self.model_picker.currentData() or ""
        self.filling = True
        self.effort_picker.clear()
        for level in adapter.efforts(model):
            self.effort_picker.addItem(EFFORT_LABELS.get(level, level.title()), level)
        effort = self.setting("effort_" + self.client_id, adapter.default_effort(model))
        index = self.effort_picker.findData(effort)
        if index < 0:
            index = max(0, self.effort_picker.findData(adapter.default_effort(model)))
        self.effort_picker.setCurrentIndex(index)
        self.effort_picker.setVisible(self.effort_picker.count() > 0)
        self.filling = False

    def choose_model(self, index):
        if getattr(self, "filling", False) or index < 0:
            return
        if self.model_picker.itemData(index) == self.REFRESH_MODELS:
            self.refresh_models()
            self.fill_model_pickers()
            return
        save = getattr(self.client, "save_setting", None)
        if save:
            save("chat", {"model_" + self.client_id: self.model_picker.itemData(index) or ""})
        self.fill_effort_picker()

    def choose_effort(self, index):
        if getattr(self, "filling", False) or index < 0:
            return
        save = getattr(self.client, "save_setting", None)
        if save:
            save("chat", {"effort_" + self.client_id: self.effort_picker.itemData(index) or ""})

    def choose_client(self, index):
        identifier = self.picker.itemData(index)
        if not identifier or identifier == self.client_id:
            return
        self.client_id = identifier
        self.fill_model_pickers()
        save = getattr(self.client, "save_setting", None)
        if save:
            save("chat", {"client": identifier})
        if self.session:
            # A session belongs to one agent; the next message starts a fresh one there.
            self.session = ""
            self.add_divider("New conversation with " + adapter_for(identifier).label)
        self.set_read_only("")
        self.update_empty_text()
        self.save_history()

    def track_follow(self, value):
        bar = self.scroll.verticalScrollBar()
        self.following = value >= bar.maximum() - 8
        self.update_latest()

    def keep_following(self, minimum, maximum):
        if self.following:
            self.scroll.verticalScrollBar().setValue(maximum)
        self.update_latest()

    HISTORY_LIMIT = 200

    def history_path(self):
        """The single conversation file of 1.9; it is moved into the saved chats once."""
        return Path(getattr(self.client, "state_directory", self.root)) / "chat" / "history.json"

    def history_entries(self):
        entries = []
        for widget in self.messages:
            if isinstance(widget, UserMessage):
                entries.append({"role": "user", "text": widget.label.text(), "message": widget.message, "files": [str(path) for path in widget.files],
                                "copies": [copy.name if copy is not None else "" for copy in widget.copies]})
            elif isinstance(widget, AssistantMessage):
                parts = []
                for part in widget.parts:
                    if isinstance(part, TextPart) and part.text.strip():
                        parts.append({"text": part.text})
                    elif isinstance(part, ToolSteps):
                        parts.append({"steps": [[title.text(), note.text(), status.state, part.seconds.get(identifier)]
                                                + ([[thumbnail.path.name for thumbnail in part.pictures[identifier]]] if identifier in part.pictures else [])
                                                for identifier, (status, title, note, _) in part.rows.items()]})
                entries.append({"role": "assistant", "label": widget.caption.text(), "parts": parts,
                                "stats_data": widget.stats_data, "cost": widget.cost, "failed": widget.failed})
            elif isinstance(widget, QtWidgets.QLabel):
                entries.append({"role": "divider", "text": widget.text()})
        return entries[-self.HISTORY_LIMIT:]

    def remember_current(self):
        save = getattr(self.client, "save_setting", None)
        if save:
            save("chat", {"current": self.chat_id})

    def save_history(self):
        """Keep the open chat among the saved chats, so History lists it and the agent can resume the same session."""
        entries = self.history_entries()
        if not any(entry.get("role") in ("user", "assistant") for entry in entries):
            return
        if not self.chat_created:
            self.chat_created = time.time()
        try:
            identifier = self.store.save({"id": self.chat_id or None, "client": self.client_id, "session": self.session,
                                          "created": self.chat_created, "context": self.context_note, "name": self.chat_name, "messages": entries})
        except (OSError, ValueError) as error:
            self.log("warning", "Chat history was not saved: {}".format(error))
            return
        if identifier != self.chat_id:
            self.chat_id = identifier
            self.remember_current()

    def restore_history(self):
        """Open the chat that was open when the panel closed; a 1.9 conversation becomes the first saved chat."""
        legacy = self.history_path()
        if legacy.exists():
            migrated = self.store.migrate(legacy)
            if migrated:
                self.chat_id = migrated
                self.remember_current()
        current = self.chat_id or self.setting("current", "")
        if current:
            self.chat_id = ""
            self.open_chat(str(current), quiet=True)

    def open_chat(self, identifier, quiet=False):
        """Show a saved chat with its messages; the next message resumes its agent session when that still exists."""
        if self.busy():
            return
        chat = self.store.load(identifier)
        if chat is None:
            if not quiet:
                self.log("warning", "That chat is no longer saved.")
            self.chat_id = ""
            self.remember_current()
            return
        if self.messages:
            self.save_history()
        self.clear_view()
        client = chat.get("client")
        if client in [adapter.identifier for adapter in ADAPTERS] and client != self.client_id:
            self.picker.blockSignals(True)
            self.picker.setCurrentIndex(max(0, self.picker.findData(client)))
            self.picker.blockSignals(False)
            self.client_id = client
            self.fill_model_pickers()
            save = getattr(self.client, "save_setting", None)
            if save:
                save("chat", {"client": client})
        self.chat_id = identifier
        self.chat_created = chat.get("created") or time.time()
        self.session = str(chat.get("session") or "")
        self.context_note = str(chat.get("context") or "")
        self.chat_name = str(chat.get("name") or "")
        self.load_entries(chat["messages"])
        self.remember_current()
        self.update_empty_text()
        self.check_resume()
        self.following = True
        self.rerender()

    def check_resume(self):
        adapter = adapter_for(self.client_id)
        reason = ""
        if self.session and self.messages:
            if find_executable(adapter) is None:
                reason = "{} is not on this computer anymore.".format(adapter.label)
            elif adapter.session_exists(self.session) is False:
                reason = "{} no longer has this conversation.".format(adapter.label)
        self.set_read_only(reason)

    def set_read_only(self, reason):
        """A chat whose agent session is gone stays readable; it can go on in a new chat that gets it as context."""
        self.read_only = bool(reason)
        self.resume_label.setText(reason + " You can still read it, or continue in a new chat." if reason else "")
        self.resume_bar.setVisible(self.read_only)
        self.input.setEnabled(not self.read_only)
        self.attach_button.setEnabled(not self.read_only)
        self.viewport_button.setEnabled(not self.read_only)
        self.update_send_button()
        self.update_message_actions()

    def continue_in_new_chat(self):
        entries = self.history_entries()
        title = self.chat_name or chat_title(entries)
        note = transcript(entries)
        self.new_chat()
        self.context_note = note
        self.add_divider("Continues \u201c{}\u201d".format(title))
        self.input.setFocus()

    def rename_chat(self, identifier, name):
        try:
            name = self.store.rename(identifier, name)
        except (OSError, ValueError) as error:
            self.log("warning", "Chat was not renamed: {}".format(error))
            return
        if identifier == self.chat_id:
            self.chat_name = name

    def delete_chat(self, identifier):
        """Delete one chat from the panel history only; the agent's own session files stay."""
        try:
            self.store.delete(identifier)
        except (OSError, ValueError) as error:
            self.log("warning", "Chat was not deleted: {}".format(error))
            return
        if identifier == self.chat_id:
            self.new_chat(save=False)

    def clear_chats(self):
        try:
            self.store.clear()
        except OSError as error:
            self.log("warning", "Chat history was not cleared: {}".format(error))
            return
        self.new_chat(save=False)

    def show_history(self):
        if self.history_popup is None:
            self.history_popup = ChatHistoryPopup(self)
        if self.messages:
            self.save_history()
        self.history_popup.show_for(self.history_button)

    def load_entries(self, messages):
        for entry in messages[-self.HISTORY_LIMIT:]:
            if not isinstance(entry, dict):
                continue
            role = entry.get("role")
            if role == "user":
                message_text = entry.get("message")
                files = [str(path) for path in entry.get("files") or [] if isinstance(path, str)]
                copies = entry.get("copies") if isinstance(entry.get("copies"), list) and len(entry["copies"]) == len(files) else []
                user = UserMessage(str(entry.get("text", "")), files=files, copies=[self.store.attachment_path(name) for name in copies],
                                   message=message_text if isinstance(message_text, str) else None)
                self.append(user)
            elif role == "assistant":
                message = AssistantMessage(self.root, str(entry.get("label") or adapter_for(self.client_id).label), on_link=self.open_link)
                self.append(message)
                for number, part in enumerate(entry.get("parts") or []):
                    if isinstance(part, dict) and "text" in part:
                        message.add_text(str(part["text"]))
                    elif isinstance(part, dict) and isinstance(part.get("steps"), list):
                        for index, step in enumerate(part["steps"]):
                            if isinstance(step, list) and len(step) in (3, 4, 5):
                                identifier = "restored-{}-{}".format(number, index)
                                seconds = step[3] if len(step) > 3 and isinstance(step[3], (int, float)) else None
                                message.add_tool(identifier, str(step[0]), str(step[1]), seconds)
                                if seconds is None:
                                    # Saved before steps were timed: keep the time empty.
                                    message.parts[-1].seconds[identifier] = None
                                message.finish_tool(identifier, step[2] != "failed", "")
                                if len(step) == 5 and isinstance(step[4], list):
                                    message.add_pictures(identifier, [path for path in map(self.store.picture_path, step[4]) if path is not None])
                message.finish(entry.get("failed") is not True)
                message.cost = entry.get("cost") if isinstance(entry.get("cost"), (int, float)) else None
                data = entry.get("stats_data")
                message.set_stats(data if isinstance(data, dict) and isinstance(data.get("usage", {}), (dict, type(None))) else None)
            elif role == "divider":
                self.add_divider(str(entry.get("text", "")))
        self.rerender()

    def append(self, widget):
        self.empty.hide()
        self.list.insertWidget(self.list.count() - 1, widget)
        self.messages.append(widget)
        if isinstance(widget, UserMessage):
            widget.edit_button.clicked.connect(lambda checked=False, user=widget: self.edit_message(user))
        elif isinstance(widget, AssistantMessage):
            widget.retry_button.clicked.connect(lambda checked=False, reply=widget: self.retry(reply))
        self.update_message_actions()

    def update_message_actions(self):
        """Retry and Edit only while the chat can take a new message: not read-only and no reply running."""
        allowed = not self.read_only and not self.busy()
        for widget in self.messages:
            if isinstance(widget, UserMessage):
                widget.set_actions_allowed(allowed)
            elif isinstance(widget, AssistantMessage):
                widget.actions_allowed = allowed
                widget.update_stats_row()

    def request_for(self, reply):
        """The user message a reply answers: the nearest one before it."""
        index = self.messages.index(reply) if reply in self.messages else -1
        for widget in reversed(self.messages[:max(0, index)]):
            if isinstance(widget, UserMessage):
                return widget
        return None

    def retry(self, reply):
        user = self.request_for(reply)
        if user is None or self.read_only or self.busy():
            return
        files = user.available_files()
        if len(files) < len(user.files):
            missing = [path.name for path, copy in zip(user.files, user.copies) if not path.is_file() and not (copy is not None and copy.is_file())]
            self.log("warning", "Retry without attachments that are gone: " + ", ".join(missing))
        if user.message or files:
            self.send_text(user.message, files)

    def edit_message(self, user):
        """The message goes back into the box to be changed and sent as a new one."""
        if self.read_only or self.busy():
            return
        self.put_in_box(user.message, user.available_files())

    def edit_queued(self, index):
        """A queued message leaves the queue and goes back into the box."""
        if 0 <= index < len(self.queue.items):
            self.put_in_box(*self.queue.take(index))

    def send_queued_now(self, index):
        """The running reply is stopped and this message is sent next; the rest of the queue follows it as usual."""
        if self.read_only or not 0 <= index < len(self.queue.items):
            return
        if self.busy():
            self.queue.move_first(index)
            self.send_next = True
            self.stop()
        elif self.pending_next:
            self.queue.move_first(index)
        else:
            self.send_text(*self.queue.take(index))

    def put_in_box(self, text, files):
        """Text and attachments into the message box; a draft already there is kept."""
        draft = self.input.toPlainText()
        cursor = self.input.textCursor()
        if draft.strip():
            # Never lose a draft: the earlier message goes below it, selected, so one key replaces or removes it.
            cursor.movePosition(QtGui.QTextCursor.End)
            cursor.insertText("\n\n")
            start = cursor.position()
            cursor.insertText(text)
            cursor.setPosition(start)
            cursor.movePosition(QtGui.QTextCursor.End, QtGui.QTextCursor.KeepAnchor)
        else:
            self.input.setPlainText(text)
            cursor = self.input.textCursor()
            cursor.movePosition(QtGui.QTextCursor.End)
        self.input.setTextCursor(cursor)
        known = {str(path) for path in self.attachments.files}
        for path in files:
            if str(path) not in known:
                self.attachments.add(path)
        self.input.setFocus()

    def add_divider(self, text):
        label = QtWidgets.QLabel(text)
        label.setAlignment(Qt.AlignCenter)
        label.setWordWrap(True)
        label.setObjectName("chatDivider")
        set_font(label, "QLabel { color:@muted_text; background:transparent; }", self.points - 1)
        self.append(label)

    def busy(self):
        return self.run is not None and not self.run.finished and self.current is not None

    def send_or_stop(self):
        """While the agent works, text goes to the queue and an empty box means Stop; when idle, Send, or send the next queued message."""
        text = self.input.toPlainText().strip()
        if self.busy():
            if text or self.attachments.files:
                self.input.clear()
                self.queue.add(text, self.attachments.take())
            elif self.sender() is not self.input:
                self.stop()
        elif text or self.attachments.files:
            self.send()
        elif self.queue.items:
            self.send_text(*self.queue.take())

    def update_send_button(self):
        self.send_button.setEnabled(not self.read_only)
        busy = self.busy()
        text = bool(self.input.toPlainText().strip()) or bool(self.attachments.files)
        if busy and not text:
            label, icon, tip, style = "Stop", "square", "Stop the agent", DESTRUCTIVE_STYLE
        elif busy:
            label, icon, tip, style = "Queue", "plus", "Queue this message; it is sent when the agent finishes (Enter)", ""
        elif not text and self.queue.items:
            label, icon, tip, style = "Send Queued", "send", "Send the next queued message", ""
        else:
            label, icon, tip, style = "Send", "send", "Send (Enter)", ""
        self.send_button.setText(label)
        self.send_button.setToolTip(tip)
        self.send_button.setAccessibleName(label)
        self.send_button.setIcon(QtGui.QIcon(str(self.root / "assets/icons" / (icon + ".svg"))))
        themes.set_style(self.send_button, style)

    def send(self):
        text = self.input.toPlainText().strip()
        if not (text or self.attachments.files) or self.busy():
            return
        self.input.clear()
        self.send_text(text, self.attachments.take())

    def send_text(self, text, files=()):
        files = [Path(path) for path in files or []]
        if not (text or files) or self.busy() or self.read_only:
            return
        prompt = attachment_prompt(text or "Look at the attached files.", files)
        if self.context_note and not self.session:
            # A chat continued from one whose session is gone carries that conversation as context, once.
            prompt = "Earlier conversation from the Max Ultra MCP panel, for context:\n\n" + self.context_note + "\n\n---\n\n" + prompt
        self.following = True
        user = UserMessage(attachment_caption(text, files), files=files, copies=self.keep_attachments(files))
        self.append(user)
        user.set_limits(self.scroll.viewport().width() - 28, self.points)
        adapter_class = adapter_for(self.client_id)
        message = AssistantMessage(self.root, adapter_class.label, on_link=self.open_link)
        self.append(message)
        message.render(self.points, True)
        executable = find_executable(adapter_class)
        if executable is None:
            message.add_banner("{0} was not found on this computer. Install it from {1}, sign in, then connect it in AI Client Setup.".format(adapter_class.label, adapter_class.install_url), "error")
            message.finish(False)
            self.update_message_actions()
            self.save_history()
            return
        state = self.client.client_state(self.client_id) if hasattr(self.client, "client_state") else "configured"
        if state not in ("configured", "unknown", "checking"):
            message.add_banner("Max Ultra MCP is not connected to {} yet. Open AI Client Setup at the top of the panel and connect it, otherwise the agent cannot reach 3ds Max.".format(adapter_class.label), "warning")
        adapter = adapter_class()
        adapter.model = self.picked_model()
        adapter.effort = self.effort_picker.currentData() or "" if not self.effort_picker.isHidden() else ""
        system = SYSTEM_PROMPT.format(year=self.max_year(), pid=os.getpid())
        if self.run is not None:
            self.run.stop()
        try:
            self.run = AgentRun(adapter, executable, prompt, self.session, system, Path(getattr(self.client, "state_directory", self.root)) / "chat")
        except Exception as error:
            message.add_banner("Could not start {}: {}".format(adapter_class.label, error), "error")
            message.finish(False)
            self.run = None
            self.update_message_actions()
            self.save_history()
            return
        self.log("info", "Chat message sent to " + adapter_class.label)
        self.context_note = ""
        self.current = message
        message.set_running(True)
        self.set_running(True)
        self.timer.start()

    def keep_attachments(self, files):
        """The chat's own copy of each file. The agent still gets the original path, so a texture it assigns stays where the user keeps it."""
        known = [(path, copy) for widget in self.messages if isinstance(widget, UserMessage) for path, copy in zip(widget.files, widget.copies) if copy is not None]
        copies = []
        for path in files:
            copy = None
            try:
                state = path.stat()
                for earlier, kept in known:
                    if earlier == path and kept.is_file() and (kept.stat().st_size, int(kept.stat().st_mtime)) == (state.st_size, int(state.st_mtime)):
                        copy = kept
                        break
                else:
                    copy = self.store.keep_attachment(path)
            except OSError as error:
                self.log("warning", "The chat keeps no copy of {}: {}".format(path.name, error))
            copies.append(copy)
        return copies

    def choose_files(self):
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(self.window(), "Attach Files", "", "All files (*)")
        for path in files:
            self.attachments.add(path)
        self.input.setFocus()

    def attachment_path(self, prefix):
        """A new PNG path in the chat's attachment folder, or None when the folder cannot be made."""
        folder = Path(getattr(self.client, "state_directory", self.root)) / "chat" / "attachments"
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self.log("warning", "Picture was not saved: {}".format(error))
            return None
        path = folder / "{}-{}.png".format(prefix, time.strftime("%Y%m%d-%H%M%S"))
        number = 1
        while path.exists():
            number += 1
            path = folder / "{}-{}-{}.png".format(prefix, time.strftime("%Y%m%d-%H%M%S"), number)
        return path

    def save_pictures(self, images):
        """Pictures a step returned, kept beside the saved chats so History shows them again."""
        paths = []
        for data, suffix in images:
            try:
                paths.append(self.store.save_picture(data, suffix))
            except OSError as error:
                self.log("warning", "Picture was not saved: {}".format(error))
        return paths

    def attach_image(self, image):
        """A pasted picture is saved as PNG in the chat folder, then attached like a file."""
        image = QtGui.QImage(image)
        if image.isNull():
            return
        path = self.attachment_path("pasted")
        if path is not None and image.save(str(path), "PNG"):
            self.attachments.add(path)

    def attach_viewport(self):
        """The active viewport as it is now becomes a normal attachment; nothing is sent."""
        if self.read_only:
            return
        path = self.attachment_path("viewport")
        if path is None:
            return
        try:
            capture_viewport(path)
        except Exception as error:
            self.log("warning", "The viewport could not be captured: {}".format(error))
            QtWidgets.QToolTip.showText(self.viewport_button.mapToGlobal(QtCore.QPoint(0, self.viewport_button.height())),
                                        "The viewport could not be captured: {}".format(error), self.viewport_button)
            return
        self.attachments.add(path)
        self.input.setFocus()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasImage():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.input.insertFromMimeData(event.mimeData())
        event.acceptProposedAction()

    def dictate(self):
        """Windows voice typing types into the focused field, so focus the message box and open it with Win+H."""
        self.input.window().activateWindow()
        self.input.setFocus(Qt.OtherFocusReason)
        QtCore.QTimer.singleShot(120, press_voice_typing)

    def max_year(self):
        match = re.match(r"max-(\d{4})-", str(getattr(self.client, "instance_id", "")))
        return match.group(1) if match else ""

    def log(self, category, text):
        log = getattr(self.client, "log", None)
        if log:
            log(category, text)

    def stop(self):
        if self.run is not None:
            self.run.stop()

    def new_chat(self, save=True):
        """The open chat stays in History; the view starts empty with a fresh agent session."""
        if save and self.messages:
            self.save_history()
        self.clear_view()
        self.chat_id = ""
        self.chat_created = None
        self.chat_name = ""
        self.context_note = ""
        self.remember_current()
        self.set_read_only("")
        self.update_empty_text()
        self.input.setFocus()

    def clear_view(self):
        self.stop()
        self.run = None
        self.current = None
        self.session = ""
        for widget in self.messages:
            self.list.removeWidget(widget)
            widget.hide()
            widget.deleteLater()
        self.messages = []
        self.pending_next = False
        self.send_next = False
        self.queue.clear()
        self.attachments.take()
        self.empty.show()
        self.set_running(False)

    def set_running(self, running):
        self.update_message_actions()
        self.picker.setEnabled(not running)
        self.history_button.setEnabled(not running)
        self.model_picker.setEnabled(not running)
        self.effort_picker.setEnabled(not running)
        self.update_send_button()

    def tick(self):
        run, message = self.run, self.current
        if run is None:
            self.timer.stop()
            return
        for event in run.poll():
            kind = event["kind"]
            if message is None:
                continue
            if kind == "session":
                self.session = event["id"] or self.session
                self.remember_model(getattr(run.adapter, "model", ""), event.get("model", ""))
            elif kind == "text":
                message.add_text(event["text"])
                message.set_running(True, "Writing...")
            elif kind == "thinking":
                message.set_running(True, "Thinking...")
            elif kind == "tool":
                message.add_tool(event["id"], event["name"], event["detail"])
                message.set_running(True, "Working in 3ds Max...")
            elif kind == "tool_done":
                message.finish_tool(event["id"], event["ok"], event.get("detail", ""))
                # Only what Max Ultra MCP captured or rendered: a file the agent read is already the user's own.
                name = message.tool_name(event["id"])
                if event.get("images") and name.startswith("max_") and not name.startswith("max_skill"):
                    message.add_pictures(event["id"], self.save_pictures(event["images"]))
            elif kind == "notice":
                message.add_banner(event["text"], "warning")
            elif kind == "done":
                message.render(self.points)
                message.finish(event["ok"])
                usage = event.get("usage")
                message.cost = usage.get("cost") if usage else None
                spent = sum(widget.cost or 0 for widget in self.messages if isinstance(widget, AssistantMessage))
                replies = sum(1 for widget in self.messages if isinstance(widget, AssistantMessage) and widget.cost)
                elapsed = time.monotonic() - message.started
                model = getattr(run.adapter, "model", "") or ""
                if not model and self.client_id == "openai":
                    model = codex_model()
                message.set_stats({"seconds": elapsed, "usage": usage, "chat_cost": spent if replies > 1 else None, "model": model})
                if event["ok"] and not event.get("stopped"):
                    self.maybe_ask_support(message, elapsed)
                if event.get("stopped"):
                    message.add_note("Stopped.")
                elif not event["ok"]:
                    message.add_banner(event.get("error") or "The agent stopped with an error.", "error")
                    self.log("error", "Chat: " + (event.get("error") or "agent error"))
                    if self.session and run.adapter.resume_failed(event.get("error")):
                        self.set_read_only("{} no longer has this conversation.".format(run.adapter.label))
                self.session = run.adapter.session or self.session
                self.current = message = None
                self.set_running(False)
                self.save_history()
                wanted, self.send_next = self.send_next, False
                if self.queue.items and not self.read_only and (wanted or (event["ok"] and not event.get("stopped"))):
                    self.pending_next = True
                else:
                    # The agent is done, failed, stopped or waits with a paused queue: the user may want to look.
                    self.reply_finished.emit()
        if self.current is not None:
            self.current.render(self.points)
            self.current.update_clock()
            for spinner in self.current.findChildren(Spinner):
                if spinner.isVisible():
                    spinner.advance()
        if run.finished and self.current is None:
            self.run = None
            self.timer.stop()
            if self.pending_next:
                self.pending_next = False
                self.send_text(*self.queue.take())
            else:
                self.update_send_button()

    def set_controls(self, button_size, glyph, tiny, large, extra_large):
        """Follow the panel's size tier: the same button heights, icons and scrollbars as the rest of the window."""
        for button in (self.confirm_no, self.confirm_yes):
            small = 20 if tiny else 34 if extra_large else 28 if large else 24
            base = DESTRUCTIVE_STYLE if button is self.confirm_no else INSTALL_STYLE
            type_size = 8 if tiny else 14 if extra_large else 12 if large else 10
            themes.set_style(button, base + " QToolButton { font-size:%dpt; min-height:0; padding:0px %dpx; border-radius:%dpx; }" % (type_size, 4 if tiny else 9, 4 if tiny else 6))
            button.setFixedHeight(small)
            button.setIconSize(QtCore.QSize(small - 10, small - 10))
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        for button in (self.viewport_button, self.attach_button):
            button.setFixedSize(button_size, button_size)
            button.setIconSize(QtCore.QSize(glyph, glyph))
        edge = 20 if tiny else 38 if extra_large else 34 if large else 28
        themes.set_style(self.latest_button, "QToolButton { background:@button_background; border:1px solid @border; border-radius:%dpx; padding:0px; min-width:0; min-height:0; }"
                         " QToolButton:hover { background:@button_hover; border-color:@accent; }" % (edge // 2))
        self.latest_button.setFixedSize(edge, edge)
        self.latest_button.setIconSize(QtCore.QSize(edge // 2 + 2, edge // 2 + 2))
        self.place_latest()
        # The row under the message box is miniature: small pickers and a small microphone of one height.
        mini = 16 if tiny else 30 if extra_large else 24 if large else 20
        for combo in (self.model_picker, self.effort_picker):
            combo.set_size(mini, 7 if tiny else 13 if extra_large else 11 if large else 9)
        self.mic_button.setFixedSize(mini, mini)
        self.mic_button.setIconSize(QtCore.QSize(mini - 4, mini - 4))
        themes.set_style(self.mic_button, "QToolButton { background:transparent; border:none; border-radius:%dpx; padding:0px; min-height:0; } QToolButton:hover { background:@recessed_background; }" % max(4, mini // 4))
        for button in (self.history_button, self.new_button, self.send_button):
            button.setProperty("ultraCompact", tiny)
            button.setProperty("largeControls", large)
            button.setProperty("extraLargeControls", extra_large)
            button.style().unpolish(button)
            button.style().polish(button)
            button.setMinimumHeight(button_size)
            button.setMaximumHeight(24 if tiny else 16777215)
            button.setIconSize(QtCore.QSize(glyph, glyph))
            button.setToolButtonStyle(Qt.ToolButtonIconOnly if tiny else Qt.ToolButtonTextBesideIcon)
        for control in (self.picker, self.scroll.verticalScrollBar()):
            control.setProperty("largeControls", large)
            control.setProperty("extraLargeControls", extra_large)
            control.setProperty("scrollDensity", "tiny" if tiny else "normal")
            control.style().unpolish(control)
            control.style().polish(control)
        if not hasattr(self, "picker_style"):
            self.picker_style = self.picker._theme_style
        # Text keeps clear of the left border at every size, like the other fields.
        left = 6 if tiny else 14 if extra_large else 12 if large else 9
        for combo in (self.picker,):
            themes.set_style(combo, self.picker_style + (" QComboBox { font-size:8pt; padding-top:0px; padding-bottom:0px; padding-left:%dpx; }" % left if tiny else " QComboBox { padding-left:%dpx; }" % left))
            # The pickers and New Chat always share one height.
            combo.setFixedHeight(button_size)
        self.new_button.setFixedHeight(button_size)
        self.history_button.setFixedHeight(button_size)
        self.send_button.setFixedHeight(button_size)
        small = 20 if tiny else 34 if extra_large else 28 if large else 24
        themes.set_style(self.resume_button, INSTALL_STYLE + " QToolButton { font-size:%dpt; min-height:0; padding:0px %dpx; border-radius:%dpx; }" % (8 if tiny else 14 if extra_large else 12 if large else 10, 4 if tiny else 9, 4 if tiny else 6))
        self.resume_button.setFixedHeight(small)
        self.resume_button.setText("Continue" if tiny else "Continue in New Chat")
        self.resume_layout.setContentsMargins(*((6, 4, 4, 4) if tiny else (10, 6, 6, 6)))
        self.confirm_yes.setText("Yes" if tiny else "Yes, Change the Scene")
        self.confirm_yes.setToolTip("Yes, change the scene")
        # A wrapped placeholder would read as two broken lines in a tiny panel.
        self.input.setPlaceholderText("Ask the agent" if tiny else "Ask the agent to work in this scene")
        # Inside the chat field the gaps match the panel's own outer margins for the same size tier.
        side, gap = (4, 3) if tiny else (16, 12) if extra_large else (12, 9) if large else (8, 6)
        # Send sits close to the message box border, like a button inside a field.
        inner = 1 if tiny else 4 if extra_large else 3 if large else 2
        self.toolbar.setContentsMargins(side, gap, side, gap)
        self.toolbar.setSpacing(side)
        self.list.setContentsMargins(side, gap, side, gap)
        self.list.setSpacing(gap * 2)
        # The row under the message box sits in the middle of its own strip: as much room above as below.
        around = 4 if tiny else 9 if extra_large else 7 if large else 5
        self.holder.setContentsMargins(side, gap, side, around)
        self.options_bar.setContentsMargins(0, max(0, around - self.holder.spacing()), 0, 0)
        self.options_around = around
        self.composer_layout.setContentsMargins(side, inner, inner, inner)
        self.composer_layout.setSpacing(side)
        self.composer_actions.setSpacing(inner)

    def minimum_body_height(self):
        """The toolbar, the message box with its rows and room for about two lines of conversation."""
        lines = int(self.points * 2 * 1.6) + 2 * self.list.contentsMargins().top()
        self.setMinimumHeight(0)
        fixed = self.toolbar.sizeHint().height() + 1 + max(self.holder.sizeHint().height(), self.holder.minimumSize().height()) + 2
        return max(fixed, self.layout().minimumSize().height()) + lines

    def set_points(self, points):
        if points == self.points:
            return
        self.points = points
        self.rerender()

    def rerender(self):
        set_font(self.input, INPUT_STYLE, self.points)
        for widget in self.messages:
            if isinstance(widget, QtWidgets.QLabel) and widget.objectName() == "chatDivider":
                set_font(widget, "QLabel { color:@muted_text; background:transparent; }", self.points - 1)
        set_font(self.resume_label, "QLabel { color:@muted_text; background:transparent; }", self.points - 1)
        self.queue.set_points(self.points)
        self.attachments.set_points(self.points)
        set_font(self.empty_label, "QLabel { color:@muted_text; background:transparent; }", self.points)
        set_font(self.empty_hint, "QLabel { color:@muted_text; background:transparent; }", self.points - 2)
        for chip in self.suggestions:
            set_font(chip, CHIP_STYLE.replace("%PADDING%", "12px"), self.points)
            # Fully rounded like the scene pills: the radius is half the height.
            height = chip.sizeHint().height()
            chip.setFixedHeight(height)
            set_font(chip, CHIP_STYLE.replace("%PADDING%", "12px").replace("border-radius:11px", "border-radius:%dpx" % (height // 2)), self.points)
        set_font(self.confirm_title, "QLabel { background:transparent; color:@text; font-weight:600; }", self.points)
        set_font(self.confirm_text, "QLabel { background:transparent; color:@text; }", self.points)
        width = self.scroll.viewport().width() - 28
        for widget in self.messages:
            if isinstance(widget, AssistantMessage):
                widget.render(self.points, True)
            elif isinstance(widget, UserMessage):
                widget.set_limits(width, self.points)
        self.input.fit_height()

    def apply_theme(self):
        for widget in self.findChildren(CodeHighlighter):
            widget.refresh_formats()
        self.rerender()

    def arrange_suggestions(self):
        """Two columns while both labels fit, one column in a narrow panel."""
        columns = 2 if self.width() >= 420 else 1
        if columns == self.suggestion_columns:
            return
        self.suggestion_columns = columns
        for chip in self.suggestions:
            self.suggestion_grid.removeWidget(chip)
        for index, chip in enumerate(self.suggestions):
            self.suggestion_grid.addWidget(chip, index // columns, index % columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_suggestions()
        # The most lines the message box may take depends on the height of the chat.
        QtCore.QTimer.singleShot(0, self.input.fit_height)
        width = self.scroll.viewport().width() - 28
        for widget in self.messages:
            if isinstance(widget, UserMessage):
                widget.set_limits(width, self.points)

    def dispose(self):
        self.timer.stop()
        self.stop()
        if self.messages:
            self.save_history()
