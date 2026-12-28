# Saved chats of the Max Ultra MCP panel: one JSON file per chat plus a small index, in the package data folder.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

import json
import os
from pathlib import Path
import re
import time
import uuid

CHAT_LIMIT = 100
MESSAGE_LIMIT = 200
TITLE_LENGTH = 60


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


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(str(temporary), str(path))


class ChatStore:
    """Chats live in <folder>/chats/<id>.json; <folder>/index.json lists them for the history without reading every chat."""
    ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
    PICTURE_PATTERN = re.compile(r"^shot-[0-9]{8}-[0-9]{6}-[0-9]+\.(png|jpg|webp)$")

    def __init__(self, folder, limit=CHAT_LIMIT):
        self.folder = Path(folder)
        self.limit = limit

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

    def remove_chat(self, identifier):
        """Delete a chat file and the pictures it names."""
        chat = self.load(identifier)
        self.chat_path(identifier).unlink()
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
        words = str(query or "").lower().split()
        return [entry for entry in self.entries() if all(word in str(entry.get("title", "")).lower() for word in words)]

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
        chat["title"] = chat_title(chat["messages"])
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
            self.remove_chat(identifier)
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
