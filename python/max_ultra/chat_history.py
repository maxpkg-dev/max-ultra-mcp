# Saved chats of the Max Ultra MCP panel: one JSON file per chat plus a small index, in the package data folder.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import time
import uuid

CHAT_LIMIT = 100
MESSAGE_LIMIT = 200
TITLE_LENGTH = 60
NAME_LENGTH = 120
# A larger attachment is not copied: the chat keeps only its path.
COPY_LIMIT = 25 * 1024 * 1024


def chat_title(messages):
    """The first line of the first user message, short enough for one row of the history list."""
    for entry in messages or []:
        if isinstance(entry, dict) and entry.get("role") == "user":
            for line in str(entry.get("text", "")).splitlines():
                line = " ".join(line.split())
                if line:
                    return line if len(line) <= TITLE_LENGTH else line[:TITLE_LENGTH - 1].rstrip() + "\u2026"
    return "New chat"


def transcript(messages, limit=12000):
    """Plain text of a saved conversation, newest kept when it is long, to carry it into a new chat as context."""
    lines = []
    for entry in messages or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("role") == "user":
            lines.append("User: " + str(entry.get("text", "")).strip())
        elif entry.get("role") == "assistant":
            text = "\n".join(str(part.get("text", "")).strip() for part in entry.get("parts") or [] if isinstance(part, dict) and part.get("text"))
            if text:
                lines.append("Assistant: " + text)
    text = "\n\n".join(lines)
    return text if len(text) <= limit else "\u2026" + text[-limit:]


def message_text(messages):
    """Everything said in a chat as one line of text, for the search; tool steps are left out."""
    texts = []
    for entry in messages or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("role") == "user":
            texts.append(str(entry.get("text", "")))
        elif entry.get("role") == "assistant":
            texts.extend(str(part.get("text", "")) for part in entry.get("parts") or [] if isinstance(part, dict) and part.get("text"))
    # Without the Markdown marks a reader does not see in the chat.
    return " ".join(re.sub(r"[*`]|^#+ ", "", "\n".join(texts), flags=re.MULTILINE).split())


def snippet(text, word, before=16, after=80):
    """The found word with a little of its text around it."""
    place = text.lower().find(word)
    if place < 0:
        return ""
    start = max(0, place - before)
    return ("\u2026" if start else "") + text[start:place + after] + ("\u2026" if place + after < len(text) else "")


def recycle(path):
    """Move one file to the Windows Recycle Bin, without a dialog. Returns whether it is gone."""
    class Operation(ctypes.Structure):
        _fields_ = [("window", ctypes.c_void_p), ("function", ctypes.c_uint), ("source", ctypes.c_void_p), ("target", ctypes.c_void_p),
                    ("flags", ctypes.c_ushort), ("aborted", ctypes.c_int), ("mappings", ctypes.c_void_p), ("title", ctypes.c_void_p)]
    # The list of names ends with two zero characters; create_unicode_buffer adds the second one.
    names = ctypes.create_unicode_buffer(str(path) + "\0")
    delete, silent = 3, 0x0004 | 0x0010 | 0x0040 | 0x0400
    operation = Operation(None, delete, ctypes.cast(names, ctypes.c_void_p), None, silent, 0, None, None)
    ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    return not Path(path).exists()


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(str(temporary), str(path))


class ChatStore:
    """Chats live in <folder>/chats/<id>.json; <folder>/index.json lists them for the history without reading every chat."""
    ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
    PICTURE_PATTERN = re.compile(r"^shot-[0-9]{8}-[0-9]{6}-[0-9]+\.(png|jpg|webp)$")
    ATTACHMENT_PATTERN = re.compile(r"^(pasted|viewport|file)-[0-9]{8}-[0-9]{6}(-[0-9]+)?\.[0-9A-Za-z]{1,12}$")

    def __init__(self, folder, limit=CHAT_LIMIT):
        self.folder = Path(folder)
        self.limit = limit
        self.recycle = recycle
        self.texts = {}

    @property
    def chats_folder(self):
        return self.folder / "chats"

    @property
    def pictures_folder(self):
        """Pictures the agent's tools returned; a chat's own pictures go away with the chat."""
        return self.folder / "pictures"

    def save_picture(self, data, suffix):
        """Keep one returned picture and give its path."""
        self.pictures_folder.mkdir(parents=True, exist_ok=True)
        stamp, number = time.strftime("%Y%m%d-%H%M%S"), 1
        while (self.pictures_folder / "shot-{}-{}{}".format(stamp, number, suffix)).exists():
            number += 1
        path = self.pictures_folder / "shot-{}-{}{}".format(stamp, number, suffix)
        path.write_bytes(data)
        return path

    def picture_path(self, name):
        """The path of a saved picture name, or None for anything that is not one of ours."""
        path = self.pictures_folder / str(name) if self.PICTURE_PATTERN.match(str(name)) else None
        return path if path is not None and path.is_file() else None

    @property
    def attachments_folder(self):
        """Pasted pictures, viewport captures and copies of attached files."""
        return self.folder / "attachments"

    def attachment_path(self, name):
        """The path of a kept attachment name, or None for anything that is not one of ours."""
        path = self.attachments_folder / str(name) if self.ATTACHMENT_PATTERN.match(str(name or "")) else None
        return path if path is not None and path.is_file() else None

    def own_attachment(self, path):
        return bool(self.ATTACHMENT_PATTERN.match(Path(path).name)) and os.path.normcase(str(Path(path).parent)) == os.path.normcase(str(self.attachments_folder))

    def keep_attachment(self, path):
        """Copy an attached file beside the chats, so the chat still shows it after the original moved. None when there is nothing to copy."""
        path = Path(path)
        if self.own_attachment(path) or path.stat().st_size > COPY_LIMIT:
            return None
        suffix = path.suffix if re.match(r"^\.[0-9A-Za-z]{1,12}$", path.suffix) else ".dat"
        self.attachments_folder.mkdir(parents=True, exist_ok=True)
        stamp, number = time.strftime("%Y%m%d-%H%M%S"), 1
        while (self.attachments_folder / "file-{}-{}{}".format(stamp, number, suffix)).exists():
            number += 1
        target = self.attachments_folder / "file-{}-{}{}".format(stamp, number, suffix)
        shutil.copy2(str(path), str(target))
        return target

    def remove_attachments(self, chat, pasted):
        """Copies are deleted. Pasted pictures and captures exist nowhere else and a scene may use one, so they go to the Recycle Bin, and only when the user deletes the chat."""
        names = set()
        for entry in (chat or {}).get("messages") or []:
            if isinstance(entry, dict) and entry.get("role") == "user":
                names.update(Path(path).name for path in entry.get("files") or [] if isinstance(path, str) and self.own_attachment(path))
                names.update(name for name in entry.get("copies") or [] if isinstance(name, str))
        paths = [path for path in map(self.attachment_path, sorted(names)) if path is not None and (pasted or path.name.startswith("file-"))]
        if not paths:
            return
        # The user may have attached the same kept file to another chat.
        others = []
        for other in self.chats_folder.glob("*.json"):
            try:
                others.append(other.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
        for path in paths:
            if not any(path.name in text for text in others):
                self.discard(path)

    def discard(self, path):
        try:
            if path.name.startswith("file-"):
                path.unlink()
            else:
                self.recycle(path)
        except OSError:
            pass

    def remove_chat(self, identifier, pasted=False):
        """Delete a chat file, the pictures it names and its attachments."""
        chat = self.load(identifier)
        self.chat_path(identifier).unlink()
        self.texts.pop(identifier, None)
        self.remove_attachments(chat, pasted)
        for entry in (chat or {}).get("messages") or []:
            for part in (entry.get("parts") or []) if isinstance(entry, dict) else []:
                for step in (part.get("steps") or []) if isinstance(part, dict) else []:
                    for name in step[4] if isinstance(step, list) and len(step) > 4 and isinstance(step[4], list) else []:
                        path = self.picture_path(name)
                        try:
                            if path is not None:
                                path.unlink()
                        except OSError:
                            pass

    @property
    def index_path(self):
        return self.folder / "index.json"

    def chat_path(self, identifier):
        if not self.ID_PATTERN.match(str(identifier or "")):
            raise ValueError("Invalid chat id.")
        return self.chats_folder / (identifier + ".json")

    @staticmethod
    def new_id():
        return uuid.uuid4().hex

    def entries(self):
        """Every saved chat, newest first: id, title, client, session, created, updated and count."""
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            chats = data.get("chats") if isinstance(data, dict) else None
            if not isinstance(chats, list):
                raise ValueError("index")
        except (OSError, ValueError):
            chats = self.rebuild_index()
        chats = [entry for entry in chats if isinstance(entry, dict) and self.ID_PATTERN.match(str(entry.get("id", "")))]
        return sorted(chats, key=lambda entry: entry.get("updated") or 0, reverse=True)

    def search(self, query=""):
        """Chats whose title or messages hold every word; a word found only in the messages adds a snippet of them."""
        words = str(query or "").lower().split()
        if not words:
            return self.entries()
        found = []
        for entry in self.entries():
            title = str(entry.get("title", "")).lower()
            missing = [word for word in words if word not in title]
            if missing:
                text = self.chat_text(entry["id"])
                lowered = text.lower()
                if not all(word in lowered for word in missing):
                    continue
                entry = dict(entry, snippet=snippet(text, missing[0]))
            found.append(entry)
        return found

    def chat_text(self, identifier):
        """The text of one chat, read again only after its file changed."""
        try:
            stamp = self.chat_path(identifier).stat().st_mtime_ns
        except (OSError, ValueError):
            return ""
        known = self.texts.get(identifier)
        if known is None or known[0] != stamp:
            known = self.texts[identifier] = (stamp, message_text((self.load(identifier) or {}).get("messages")))
        return known[1]

    def rename(self, identifier, name):
        """Give a chat a name of its own; an empty one brings back the title from its first message. Returns the name kept."""
        chat = self.load(identifier)
        if chat is None:
            return ""
        name = " ".join(str(name or "").split())[:NAME_LENGTH]
        automatic = chat_title(chat["messages"])
        name = "" if name == automatic else name
        chat["name"], chat["title"] = name, name or automatic
        _write_json(self.chat_path(identifier), chat)
        chats = [dict(entry, title=chat["title"]) if entry.get("id") == identifier else entry for entry in self.entries()]
        _write_json(self.index_path, {"version": 1, "chats": chats})
        return name

    def rebuild_index(self):
        chats = []
        if self.chats_folder.is_dir():
            for path in self.chats_folder.glob("*.json"):
                try:
                    chats.append(self.summary(json.loads(path.read_text(encoding="utf-8"))))
                except (OSError, ValueError, AttributeError):
                    continue
        chats = [entry for entry in chats if self.ID_PATTERN.match(str(entry.get("id", "")))]
        try:
            _write_json(self.index_path, {"version": 1, "chats": chats})
        except OSError:
            pass
        return chats

    @staticmethod
    def summary(chat):
        messages = chat.get("messages") or []
        return {"id": chat.get("id"), "title": chat.get("title") or chat_title(messages), "client": chat.get("client", ""),
                "session": chat.get("session", ""), "created": chat.get("created") or 0, "updated": chat.get("updated") or 0,
                "count": sum(1 for entry in messages if isinstance(entry, dict) and entry.get("role") in ("user", "assistant"))}

    def load(self, identifier):
        try:
            chat = json.loads(self.chat_path(identifier).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(chat, dict) or not isinstance(chat.get("messages"), list):
            return None
        chat["id"] = identifier
        return chat

    def save(self, chat):
        """Write one chat and its index row, then drop the oldest chats over the limit. Returns the chat id."""
        identifier = chat.get("id") or self.new_id()
        now = time.time()
        chat = dict(chat, id=identifier, version=2, updated=now)
        chat.setdefault("created", now)
        chat["messages"] = list(chat.get("messages") or [])[-MESSAGE_LIMIT:]
        chat["title"] = str(chat.get("name") or "") or chat_title(chat["messages"])
        _write_json(self.chat_path(identifier), chat)
        chats = [entry for entry in self.entries() if entry.get("id") != identifier]
        chats.insert(0, self.summary(chat))
        for old in chats[self.limit:]:
            try:
                self.remove_chat(old["id"])
            except (OSError, ValueError):
                pass
        _write_json(self.index_path, {"version": 1, "chats": chats[:self.limit]})
        return identifier

    def delete(self, identifier):
        """Remove one chat from the panel history. The agent's own session files are never touched."""
        try:
            self.remove_chat(identifier, pasted=True)
        except FileNotFoundError:
            pass
        _write_json(self.index_path, {"version": 1, "chats": [entry for entry in self.entries() if entry.get("id") != identifier]})

    def clear(self):
        for entry in self.entries():
            try:
                self.chat_path(entry["id"]).unlink()
            except (OSError, ValueError):
                pass
        for folder, pattern in ((self.chats_folder, "*.json"), (self.pictures_folder, "shot-*")):
            for path in folder.glob(pattern) if folder.is_dir() else ():
                try:
                    path.unlink()
                except OSError:
                    pass
        for path in self.attachments_folder.glob("*") if self.attachments_folder.is_dir() else ():
            if self.own_attachment(path):
                self.discard(path)
        self.texts = {}
        _write_json(self.index_path, {"version": 1, "chats": []})

    def migrate(self, legacy_path):
        """The single conversation of 1.9 (history.json) becomes the first saved chat. Returns its id or ""."""
        legacy_path = Path(legacy_path)
        try:
            data = json.loads(legacy_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        identifier = ""
        if isinstance(data, dict) and isinstance(data.get("messages"), list) and data["messages"]:
            try:
                created = legacy_path.stat().st_mtime
            except OSError:
                created = time.time()
            identifier = self.save({"client": data.get("client", ""), "session": data.get("session", ""), "created": created, "messages": data["messages"]})
        try:
            legacy_path.unlink()
        except OSError:
            pass
        return identifier
