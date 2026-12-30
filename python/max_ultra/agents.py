# Headless AI agents for the in-panel chat: find the client, run one turn, read its JSON stream off the main thread.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

import base64
import glob
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading

SERVER = "max-ultra-mcp"
# The chat lists attached files after this line; adapters that take pictures as arguments read the paths back from it.
ATTACHMENT_HEADER = "Attached files (read them from these paths):"
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")


def attached_images(prompt):
    paths = []
    lines = str(prompt or "").splitlines()
    if ATTACHMENT_HEADER in lines:
        for line in lines[lines.index(ATTACHMENT_HEADER) + 1:]:
            if not line.startswith("- "):
                break
            path = line[2:].strip()
            if path.lower().endswith(IMAGE_SUFFIXES) and os.path.isfile(path):
                paths.append(path)
    return paths


EFFORT_LABELS = {"": "Auto", "minimal": "Minimal", "low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra High", "max": "Max", "ultra": "Ultra"}


# The model each Claude Code alias opened when this was written. The chat replaces an entry with the model the agent
# reports at the start of a run, so the labels follow new releases without a code change.
CLAUDE_ALIASES = {"fable": "claude-fable-5-2", "opus": "claude-opus-5-6", "sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5"}


def model_label(model_id):
    """claude-opus-5-6 -> Opus 5.6; other names stay as they are."""
    match = re.match(r"^claude-([a-z]+)-(\d+)-(\d+)", str(model_id or ""))
    if not match:
        return str(model_id or "")
    return "{} {}.{}".format(match.group(1).title(), match.group(2), match.group(3))


# OpenAI API prices in US dollars per million tokens (input, cached input, output), checked December 2026.
# Codex reports no price, so the chat estimates one from these and marks it as approximate.
CODEX_PRICES = {"gpt-6-luna": (0.10, 0.01, 0.50), "gpt-5.6-luna": (0.20, 0.02, 1.20)}


# What the same tokens would cost on a paid API, for replies from a local model that bills nothing.
REFERENCE_MODEL = "gpt-5.6-luna"


def estimated_cost(model, uncached, cached, output):
    price = CODEX_PRICES.get(model)
    if price is None:
        return None
    return (uncached * price[0] + cached * price[1] + output * price[2]) / 1000000.0


def codex_home():
    return os.environ.get("CODEX_HOME") or os.path.join(os.environ.get("USERPROFILE", ""), ".codex")


def codex_models():
    """Models Codex lists for the command line, with the reasoning levels each one accepts."""
    try:
        with open(os.path.join(codex_home(), "models_cache.json"), encoding="utf-8") as handle:
            models = json.load(handle).get("models") or []
    except (OSError, ValueError, AttributeError):
        return []
    found = []
    for model in models:
        if isinstance(model, dict) and model.get("visibility") == "list" and model.get("slug"):
            levels = [level.get("effort") for level in model.get("supported_reasoning_levels") or [] if isinstance(level, dict) and level.get("effort")]
            found.append((model["slug"], str(model.get("display_name") or model["slug"]), levels))
    return found


def configured_codex_model():
    try:
        with open(os.path.join(codex_home(), "config.toml"), encoding="utf-8") as handle:
            match = re.search(r'(?m)^\s*model\s*=\s*"([^"]+)"', handle.read().split("\n[", 1)[0])
        return match.group(1) if match else ""
    except OSError:
        return ""


def codex_model():
    """The model from the user's Codex config, or the first listed one when Codex's own model list does not offer it.

    The desktop app may set a model that a ChatGPT account cannot use from the command line; Codex then fails every turn.
    """
    home = codex_home()
    try:
        with open(os.path.join(home, "config.toml"), encoding="utf-8") as handle:
            match = re.search(r'(?m)^\s*model\s*=\s*"([^"]+)"', handle.read().split("\n[", 1)[0])
        configured = match.group(1) if match else ""
    except OSError:
        configured = ""
    try:
        with open(os.path.join(home, "models_cache.json"), encoding="utf-8") as handle:
            models = json.load(handle).get("models") or []
    except (OSError, ValueError, AttributeError):
        return ""
    slugs = [model.get("slug") for model in models if isinstance(model, dict)]
    if not configured or configured in slugs:
        return ""
    listed = [model.get("slug") for model in models if isinstance(model, dict) and model.get("visibility") == "list" and model.get("slug")]
    return listed[0] if listed else ""
# Everything the agent is told about where it runs. It is passed on the command line, so it must stay free of
# characters a .cmd shim would interpret.
SYSTEM_PROMPT = (
    "You are answering inside the chat of the Max Ultra MCP panel in Autodesk 3ds Max {year}. "
    "The user is looking at this 3ds Max window, process id {pid}. Work in it through the Max Ultra MCP tools. "
    "Start with max_list_instances; if several instances are connected, select the one with process id {pid}. "
    "Work as in a normal session: open web pages the user links, search the web, and read attached files such as images and PDFs from the paths given. "
    "Before modeling, materials, rendering, scene cleanup or other work of several steps, call max_skills_list and read the matching skill with max_skill_read, then follow it. "
    "Pictures pasted into this chat and its viewport captures are deleted together with the chat: before the scene uses one, for example as a texture, copy it to the folder of the scene. "
    "Reply in the language of the user. Keep replies short and use Markdown: bold, lists, tables and fenced code blocks with a language. "
    "Never print secrets or full local paths of the user."
)
# Claude Code loads deferred tool schemas through ToolSearch; that bookkeeping is not a step the user cares about.
HIDDEN_TOOLS = {"ToolSearch", "SubagentHandback"}
UNSAFE_FOR_SHIM = re.compile(r'["%^&|<>!\r\n]')


def short_tool_name(name):
    """Show mcp__max-ultra-mcp__max_create_box and max-ultra-mcp_max_create_box as max_create_box."""
    name = str(name or "tool")
    for prefix in ("mcp__" + SERVER + "__", SERVER + "_", SERVER + "."):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


def tool_detail(arguments):
    """One short line about a call: the activity label our tools require, else a name or a path's last part."""
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except ValueError:
            return ""
    if not isinstance(arguments, dict):
        return ""
    for key in ("activity", "description", "name", "label", "query", "url", "pattern", "id"):
        value = arguments.get(key)
        if isinstance(value, str) and value.strip():
            value = " ".join(value.split())
            if key == "url":
                value = re.sub(r"^https?://(www\.)?", "", value)
            return value if len(value) <= 80 else value[:77] + "..."
    for key in ("file_path", "path", "notebook_path"):
        value = arguments.get(key)
        if isinstance(value, str) and value.strip():
            # Only the last part of a path: full local paths stay out of the chat.
            return re.split(r"[\\/]", value.rstrip("\\/"))[-1]
    return ""


def result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(part.get("text", "") for part in content if isinstance(part, dict))
    if isinstance(content, dict):
        return str(content.get("text") or content.get("message") or "")
    return ""


PICTURE_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
PICTURE_LIMIT = 4
PICTURE_BASE64_LIMIT = 24 * 1024 * 1024


def result_images(content):
    """Pictures inside a tool result as (bytes, suffix). Claude Code nests them in a source, MCP results carry data and
    mimeType, and OpenCode attaches files with a data: address. Anything else is left out."""
    images = []
    for part in content if isinstance(content, list) else []:
        if not isinstance(part, dict):
            continue
        source = part.get("source") if isinstance(part.get("source"), dict) else part
        mime = source.get("media_type") or source.get("mimeType") or source.get("mime") or ""
        data = source.get("data")
        url = source.get("url")
        if not data and isinstance(url, str) and url.startswith("data:") and ";base64," in url:
            head, data = url.split(";base64,", 1)
            mime = head[5:]
        if mime not in PICTURE_TYPES or not isinstance(data, str) or not data or len(data) > PICTURE_BASE64_LIMIT:
            continue
        try:
            images.append((base64.b64decode(data, validate=True), PICTURE_TYPES[mime]))
        except ValueError:
            continue
        if len(images) == PICTURE_LIMIT:
            break
    return images


def tool_done(identifier, ok, detail="", content=None):
    event = {"kind": "tool_done", "id": identifier, "ok": ok, "detail": detail}
    images = result_images(content) if ok else []
    if images:
        event["images"] = images
    return event


def number(value):
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def usage_summary(input_tokens=0, cached=0, output=0, cost=None):
    """Token counts of one reply and its price in US dollars when the agent reports one."""
    usage = {"input": number(input_tokens), "cached": number(cached), "output": number(output), "cost": None, "approximate": False}
    try:
        usage["cost"] = None if cost is None else max(0.0, float(cost))
    except (TypeError, ValueError):
        usage["cost"] = None
    return usage


def first_line(text, limit=160):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


class Adapter:
    """Turns one client's JSON lines into chat events (plain dicts with a 'kind')."""
    identifier = label = executable = ""
    install_url = ""
    prompt_on_stdin = True

    def __init__(self):
        self.session = ""
        # The model and effort the user picked in the chat; empty means the agent's own default.
        self.model = ""
        self.effort = ""

    def command(self, executable, prompt, session, system):
        raise NotImplementedError

    @classmethod
    def models(cls, resolved=None):
        """(value, label) pairs for the model picker; an empty value keeps the agent's own default."""
        return [("", "Auto")]

    @classmethod
    def default_model(cls):
        return ""

    @classmethod
    def efforts(cls, model):
        return []

    @classmethod
    def default_effort(cls, model):
        return ""

    def parse(self, event):
        raise NotImplementedError

    @classmethod
    def session_exists(cls, session):
        """True or False when the agent's own files show whether a saved session can be resumed; None when unknown."""
        return None

    # The agent's own command that opens its sign-in page in the browser.
    sign_in = ("auth", "login")
    sign_in_note = ""

    @staticmethod
    def resume_failed(text):
        lowered = str(text or "").lower()
        return any(phrase in lowered for phrase in ("no conversation found", "session not found", "no session found",
                                                     "could not find session", "conversation not found", "no rollout found"))

    def failure_hint(self, text):
        lowered = text.lower()
        if any(word in lowered for word in ("login", "log in", "sign in", "not logged", "unauthorized", "authenticat", "api key")):
            return "{} is not signed in. Sign in here, finish in the browser, then send the message again.{}".format(self.label, self.sign_in_note)
        return ""


class ClaudeCode(Adapter):
    identifier, label, executable = "claudeCode", "Claude Code", "claude"
    sign_in_note = " This sign-in is separate from the Claude desktop app."
    install_url = "https://claude.ai/download"

    @classmethod
    def session_exists(cls, session):
        if not re.match(r"^[0-9A-Za-z-]{8,64}$", str(session or "")):
            return False
        home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.environ.get("USERPROFILE", ""), ".claude")
        projects = os.path.join(home, "projects")
        if not os.path.isdir(projects):
            return None
        return bool(glob.glob(os.path.join(glob.escape(projects), "*", session + ".jsonl")))

    def __init__(self):
        super().__init__()
        self.streamed = set()
        self.hidden = set()

    @classmethod
    def models(cls, resolved=None):
        """Aliases follow the newest release; the label names the version the alias opens."""
        resolved = dict(CLAUDE_ALIASES, **(resolved or {}))
        auto = model_label(resolved.get("")) if resolved.get("") else ""
        return [("", "Auto (" + auto + ")" if auto else "Auto")] + [(alias, model_label(resolved[alias])) for alias in ("fable", "opus", "sonnet", "haiku")]

    @classmethod
    def efforts(cls, model):
        return ["", "low", "medium", "high", "xhigh", "max"]

    def command(self, executable, prompt, session, system):
        choice = (["--model", self.model] if self.model else []) + (["--effort", self.effort] if self.effort else [])
        arguments = [executable, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages"] + choice + [
                     # The same automatic permission mode as an interactive session: web pages, files and commands
                     # work without prompts, and risky actions are refused. Max Ultra MCP tools are always allowed.
                     "--permission-mode", "auto", "--allowedTools", "mcp__" + SERVER, "--append-system-prompt", system]
        return arguments + (["--resume", session] if session else [])

    def parse(self, event):
        kind = event.get("type")
        if event.get("session_id"):
            self.session = event["session_id"]
        if kind == "system" and event.get("subtype") == "init":
            servers = {item.get("name"): item.get("status") for item in event.get("mcp_servers") or [] if isinstance(item, dict)}
            events = [{"kind": "session", "id": self.session, "model": event.get("model", "")}]
            if servers.get(SERVER) not in ("connected", None):
                events.append({"kind": "notice", "text": "Max Ultra MCP is {} in Claude Code. Click Refresh in the panel or open AI Client Setup.".format(servers.get(SERVER))})
            elif SERVER not in servers:
                events.append({"kind": "notice", "text": "Claude Code has no Max Ultra MCP server. Connect it in AI Client Setup."})
            return events
        if kind == "stream_event":
            inner = event.get("event") or {}
            if inner.get("type") == "message_start":
                self.message = (inner.get("message") or {}).get("id", "")
                return [{"kind": "thinking"}]
            if inner.get("type") == "content_block_delta":
                delta = inner.get("delta") or {}
                if delta.get("type") == "text_delta" and delta.get("text"):
                    self.streamed.add(getattr(self, "message", ""))
                    return [{"kind": "text", "text": delta["text"]}]
            return []
        if kind == "assistant":
            message = event.get("message") or {}
            events = []
            for block in message.get("content") or []:
                if block.get("type") == "text" and message.get("id") not in self.streamed and block.get("text"):
                    events.append({"kind": "text", "text": block["text"]})
                elif block.get("type") == "tool_use" and block.get("name") in HIDDEN_TOOLS:
                    self.hidden.add(block.get("id"))
                elif block.get("type") == "tool_use":
                    events.append({"kind": "tool", "id": block.get("id", ""), "name": short_tool_name(block.get("name")), "detail": tool_detail(block.get("input"))})
            return events
        if kind == "user":
            events = []
            for block in (event.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("tool_use_id") not in self.hidden:
                    failed = bool(block.get("is_error"))
                    events.append(tool_done(block.get("tool_use_id", ""), not failed, first_line(result_text(block.get("content"))) if failed else "", block.get("content")))
            return events
        if kind == "result":
            failed = bool(event.get("is_error")) or event.get("subtype") not in (None, "success")
            text = str(event.get("result") or "") if failed else ""
            if failed and not text:
                text = "Claude Code stopped: " + str(event.get("subtype") or "error")
            usage = event.get("usage") or {}
            summary = usage_summary(usage.get("input_tokens", 0) + number(usage.get("cache_creation_input_tokens")),
                                    usage.get("cache_read_input_tokens"), usage.get("output_tokens"), event.get("total_cost_usd"))
            return [{"kind": "done", "ok": not failed, "error": self.failure_hint(text) or first_line(text, 400), "usage": summary}]
        return []


class Codex(Adapter):
    identifier, label, executable = "openai", "Codex", "codex"
    sign_in = ("login",)
    install_url = "https://chatgpt.com/download/"
    # Programs that refused the switches of a newer Codex; they get the same settings as config values.
    older = set()

    @classmethod
    def retry_older(cls, executable, errors):
        """True once per program: it stopped on an unknown switch before the request, so it can be started again."""
        if executable in cls.older or not re.search("unexpected argument '--(web-search|effort|approvals-reviewer)'", errors):
            return False
        cls.older.add(executable)
        return True

    @classmethod
    def session_exists(cls, session):
        if not re.match(r"^[0-9A-Za-z-]{8,64}$", str(session or "")):
            return False
        sessions = os.path.join(codex_home(), "sessions")
        if not os.path.isdir(sessions):
            return None
        for _, _, files in os.walk(sessions):
            if any(name.endswith(session + ".jsonl") for name in files):
                return True
        return False

    @classmethod
    def models(cls, resolved=None):
        # Auto keeps Codex's own model, or the first one it lists when its configured model is app-only.
        return [("", "Auto")] + [(slug, label) for slug, label, _ in codex_models()]

    @classmethod
    def default_model(cls):
        return ""

    @classmethod
    def efforts(cls, model):
        model = model or codex_model() or configured_codex_model()
        levels = [""]
        for slug, _, found in codex_models():
            if slug == model:
                return levels + found
        return levels + ["low", "medium", "high"]

    @classmethod
    def default_effort(cls, model):
        # High by default, the level the chat is tuned for, when the model offers it.
        levels = cls.efforts(model)
        return "high" if "high" in levels else ""

    def command(self, executable, prompt, session, system):
        # Codex has no separate system prompt switch; the context goes in front of the first message only.
        # Live web search and automatic review of approvals make it work like an interactive session without prompts.
        # An older Codex, such as 0.167, has no switches for these settings, and newer ones call the config values deprecated.
        older = executable in self.older
        model = self.model or codex_model()
        options = ["--json", "--skip-git-repo-check"] + (["-c", "web_search=live"] if older else ["--web-search", "live"])
        options += ["-m", model] if model else []
        if self.effort:
            options += ["-c", "model_reasoning_effort=" + self.effort] if older else ["--effort", self.effort]
        options += ["--image=" + path for path in attached_images(prompt)]
        if session:
            reviewer = ["-c", "approvals_reviewer=auto_review"] if older else ["--approvals-reviewer", "auto-review"]
            return [executable, "exec", "resume"] + options + reviewer + [session, "-"]
        return [executable, "exec"] + options + ["--approve-for-me", "-"]

    def prepare(self, prompt, session, system):
        return prompt if session else system + "\n\n" + prompt

    def parse(self, event):
        kind = event.get("type", "")
        if kind == "thread.started":
            self.session = event.get("thread_id", "")
            return [{"kind": "session", "id": self.session, "model": ""}]
        if kind == "turn.started":
            return [{"kind": "thinking"}]
        item = event.get("item") or {}
        if kind in ("item.started", "item.completed") and item.get("type") == "web_search":
            action = item.get("action") or {}
            detail = re.sub(r"^https?://(www\.)?", "", str(action.get("url") or item.get("query") or ""))
            name = "open page" if action.get("type") == "open_page" else "web search"
            events = [{"kind": "tool", "id": item.get("id", ""), "name": name, "detail": first_line(detail, 80)}]
            return events + ([{"kind": "tool_done", "id": item.get("id", ""), "ok": True, "detail": ""}] if kind == "item.completed" else [])
        if item.get("type") == "mcp_tool_call" and item.get("tool") == "js" and item.get("server") != SERVER:
            # Codex's own code runner around its tools, not a step of the user's task.
            return []
        if kind in ("item.started", "item.completed") and item.get("type") == "mcp_tool_call":
            name = short_tool_name(item.get("tool"))
            if kind == "item.started":
                return [{"kind": "tool", "id": item.get("id", ""), "name": name, "detail": tool_detail(item.get("arguments"))}]
            failed = item.get("status") == "failed" or bool(item.get("error"))
            return [{"kind": "tool", "id": item.get("id", ""), "name": name, "detail": tool_detail(item.get("arguments"))},
                    tool_done(item.get("id", ""), not failed, first_line(result_text(item.get("error"))) if failed else "",
                              (item.get("result") or {}).get("content") if isinstance(item.get("result"), dict) else None)]
        if kind in ("item.started", "item.completed") and item.get("type") == "command_execution":
            if kind == "item.started":
                return [{"kind": "tool", "id": item.get("id", ""), "name": "shell", "detail": first_line(item.get("command"), 80)}]
            return [{"kind": "tool_done", "id": item.get("id", ""), "ok": item.get("exit_code") in (0, None), "detail": ""}]
        if kind == "item.completed" and item.get("type") == "agent_message" and item.get("text"):
            return [{"kind": "text", "text": item["text"] + "\n\n"}]
        if kind == "turn.completed":
            usage = event.get("usage") or {}
            # Codex reports tokens but no price: the chat estimates one from OpenAI's API prices for the model.
            cached = number(usage.get("cached_input_tokens"))
            uncached = max(0, number(usage.get("input_tokens")) - cached)
            model = self.model or codex_model() or configured_codex_model()
            summary = usage_summary(uncached, cached, usage.get("output_tokens"), estimated_cost(model, uncached, cached, number(usage.get("output_tokens"))))
            summary["approximate"] = summary["cost"] is not None
            return [{"kind": "done", "ok": True, "error": "", "usage": summary}]
        if kind in ("turn.failed", "error"):
            text = result_text(event.get("error")) or str(event.get("message") or "Codex reported an error")
            return [{"kind": "done", "ok": False, "error": self.failure_hint(text) or first_line(text, 400)}]
        return []


# OpenCode 2.6 prints one provider/model per line for `opencode models`; the provider ends at the first slash.
OPENCODE_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@+-]*/[A-Za-z0-9._:@+/-]+$")
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
LOCAL_PROVIDERS = {"ollama": "Ollama", "lmstudio": "LM Studio", "lm-studio": "LM Studio", "vllm": "vLLM", "llama.cpp": "llama.cpp",
                   "llamacpp": "llama.cpp", "local": "Local"}


def parse_opencode_models(text):
    """Model ids from `opencode models`, local ones first; anything that is not a plain provider/model line is skipped."""
    found = []
    for line in ANSI_ESCAPE.sub("", str(text or "")).splitlines():
        line = line.strip()
        if OPENCODE_MODEL.match(line) and not UNSAFE_FOR_SHIM.search(line) and line not in found:
            found.append(line)
    local = [model for model in found if model.split("/", 1)[0].lower() in LOCAL_PROVIDERS]
    return local + [model for model in found if model not in local]


def opencode_model_label(model):
    provider, _, name = model.partition("/")
    local = LOCAL_PROVIDERS.get(provider.lower())
    return "{} ({}, local)".format(name, local) if local else "{} ({})".format(name, provider)


class ModelListing:
    """`opencode models --standalone` as a hidden owned process on a worker thread, once per session, with a timeout.
    The standalone server lives only for that command, so no OpenCode service is left running."""
    TIMEOUT = 45

    def __init__(self):
        self.lock = threading.Lock()
        self.state = "idle"
        self.models = []
        self.error = ""
        self.thread = None

    def snapshot(self):
        with self.lock:
            return self.state, list(self.models), self.error

    def start(self, executable=None, launcher=None, timeout=None):
        with self.lock:
            if self.state == "loading":
                return False
            self.state, self.error = "loading", ""
        self.thread = threading.Thread(target=self._run, args=(executable, launcher, timeout or self.TIMEOUT), name="MaxUltraOpenCodeModels", daemon=True)
        self.thread.start()
        return True

    def _finish(self, models, error):
        with self.lock:
            self.models = models
            self.error = error
            self.state = "ready" if models else "failed"

    def _run(self, executable, launcher, timeout):
        executable = executable or find_executable(OpenCode)
        if not executable:
            self._finish([], "OpenCode was not found on this computer.")
            return
        process = None
        try:
            process = (launcher or start_piped)([executable, "models", "--standalone"], os.path.expanduser("~"), dict(os.environ))
            try:
                process.stdin.close()
            except (OSError, ValueError, AttributeError):
                pass
            output, errors = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self._kill(process)
            self._finish([], "OpenCode did not list its models within {} seconds.".format(timeout))
            return
        except (OSError, ValueError) as error:
            self._kill(process)
            self._finish([], "OpenCode could not list its models: {}".format(error))
            return
        finally:
            job = getattr(process, "owned_job", None)
            if job is not None:
                try:
                    job.close()
                except Exception:
                    pass
        models = parse_opencode_models(output.decode("utf-8", "replace") if isinstance(output, bytes) else output)
        if models:
            self._finish(models, "")
        else:
            detail = first_line(errors.decode("utf-8", "replace") if isinstance(errors, bytes) else (errors or ""))
            self._finish([], "OpenCode listed no models" + (": " + detail if detail else ". Connect a provider or start Ollama, then refresh."))

    @staticmethod
    def _kill(process):
        if process is None:
            return
        try:
            process.kill()
            process.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass


OPENCODE_MODELS = ModelListing()


class OpenCode(Adapter):
    identifier, label, executable = "opencode", "OpenCode", "opencode"
    install_url = "https://opencode.ai/download"

    @classmethod
    def models(cls, resolved=None):
        # Auto passes no --model: OpenCode keeps the session's model, then its configured one.
        _, models, _ = OPENCODE_MODELS.snapshot()
        return [("", "Auto")] + [(model, opencode_model_label(model)) for model in models]

    def command(self, executable, prompt, session, system):
        arguments = [executable, "run", "--format", "json"] + (["--session", session] if session else [])
        if self.model:
            # Its own argument, also when a session resumes; the shim check covers it like any other argument.
            arguments += ["--model", self.model]
        return arguments

    def prepare(self, prompt, session, system):
        return prompt if session else system + "\n\n" + prompt

    # OpenCode ends a normal reply by exiting; the run then reports done with these totals.
    done_on_exit = True

    def __init__(self):
        super().__init__()
        self.tokens = [0, 0, 0]
        self.cost = 0.0

    def final_usage(self):
        summary = usage_summary(self.tokens[0], self.tokens[1], self.tokens[2], self.cost if self.cost > 0 else None)
        if self.cost <= 0 and any(self.tokens):
            # A local model: nothing to pay, so show what the same tokens would have cost on an API.
            summary["saved"] = estimated_cost(REFERENCE_MODEL, *self.tokens)
        return summary

    def parse(self, event):
        if event.get("sessionID") and not self.session:
            self.session = event["sessionID"]
            events = [{"kind": "session", "id": self.session, "model": ""}]
        else:
            events = []
        kind = event.get("type", "")
        part = event.get("part") or {}
        if kind == "step_start":
            events.append({"kind": "thinking"})
        elif kind == "text" and part.get("text"):
            events.append({"kind": "text", "text": part["text"] + "\n\n"})
        elif kind == "tool_use":
            state = part.get("state") or {}
            identifier = part.get("callID") or part.get("id", "")
            events.append({"kind": "tool", "id": identifier, "name": short_tool_name(part.get("tool")), "detail": tool_detail(state.get("input"))})
            if state.get("status") in ("completed", "error"):
                failed = state.get("status") == "error"
                events.append(tool_done(identifier, not failed, first_line(state.get("error")) if failed else "", state.get("attachments")))
        elif kind == "step_finish":
            # Each step reports its tokens and, for paid providers, its price; the reply total is sent on exit.
            tokens = part.get("tokens") or {}
            cache = tokens.get("cache") or {}
            self.tokens[0] += number(tokens.get("input")) + number(cache.get("write"))
            self.tokens[1] += number(cache.get("read"))
            self.tokens[2] += number(tokens.get("output")) + number(tokens.get("reasoning"))
            try:
                self.cost += float(part.get("cost") or 0)
            except (TypeError, ValueError):
                pass
        elif kind == "error":
            error = event.get("error") or {}
            text = result_text(error.get("data") or error) or "OpenCode reported an error"
            events.append({"kind": "done", "ok": False, "error": self.failure_hint(text) or first_line(text, 400)})
        return events


ADAPTERS = (ClaudeCode, Codex, OpenCode)


def package_version(name):
    match = re.match(r"[^_]+_([0-9.]+)_", name)
    return tuple(int(part) for part in match.group(1).split(".")) if match else ()


def opencode_places(home, appdata, local):
    """Where OpenCode installs. Keep in step with Resolve-OpenCodeCommandPath in scripts/local-clients-integration.ps1."""
    if home:
        for parts in ((".opencode", "bin"), (".bun", "bin"), ("scoop", "shims")):
            yield os.path.join(home, *parts, "opencode.exe")
    if appdata:
        yield os.path.join(appdata, "npm", "opencode.cmd")
        yield os.path.join(appdata, "npm", "opencode.exe")
    if local:
        for parts in (("pnpm", "opencode.exe"), ("pnpm", "opencode.cmd"), ("mise", "shims", "opencode.exe"), ("mise", "shims", "opencode.cmd"),
                      ("Microsoft", "WinGet", "Links", "opencode.exe")):
            yield os.path.join(local, *parts)
    # The desktop app carries the CLI as opencode-cli.exe in a folder named after its app id, such as ai.opencode.desktop.
    # Only that name is taken: OpenCode.exe and opencode-desktop.exe are the program itself and would open a window.
    for root in (os.path.join(local, "Programs") if local else "", local, os.environ.get("ProgramFiles", "")):
        try:
            names = sorted(os.listdir(root)) if root else []
        except OSError:
            names = []
        for name in names:
            if "opencode" not in name.lower() or re.search("updater|cache|temp", name, re.IGNORECASE):
                continue
            top = os.path.join(root, name)
            for folder, folders, files in os.walk(top):
                if os.path.relpath(folder, top).count(os.sep) >= 2:
                    folders[:] = []
                for file in sorted(files):
                    if file.lower().startswith("opencode-cli") and file.lower().endswith(".exe"):
                        yield os.path.join(folder, file)


def candidates(adapter):
    """The same places AI Client Setup looks: PATH, the native installers, then npm shims."""
    name = adapter.executable
    found = shutil.which(name)
    if found:
        yield found
    home, appdata, local = os.environ.get("USERPROFILE", ""), os.environ.get("APPDATA", ""), os.environ.get("LOCALAPPDATA", "")
    if home:
        yield os.path.join(home, ".local", "bin", name + ".exe")
    if adapter is Codex and local:
        yield os.path.join(local, "Programs", "OpenAI", "Codex", "bin", "codex.exe")
    if adapter is Codex:
        # The Codex desktop app carries its own command-line Codex; the newest package comes first.
        packages = os.path.join(os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles", r"C:\Program Files"), "WindowsApps")
        try:
            apps = sorted((app for app in os.listdir(packages) if app.startswith("OpenAI.Codex_")), key=package_version, reverse=True)
        except OSError:
            apps = []
        for app in apps:
            yield os.path.join(packages, app, "app", "resources", "codex.exe")
        if local:
            folder = os.path.join(local, "OpenAI", "Codex", "bin")
            try:
                builds = sorted((os.path.join(folder, build, "codex.exe") for build in os.listdir(folder)),
                                key=lambda path: os.path.getmtime(path) if os.path.isfile(path) else 0, reverse=True)
            except OSError:
                builds = []
            for path in builds:
                yield path
    if adapter is OpenCode:
        for path in opencode_places(home, appdata, local):
            yield path
    elif appdata:
        yield os.path.join(appdata, "npm", name + ".cmd")


def find_executable(adapter):
    for candidate in candidates(adapter):
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def available_clients():
    return [(adapter.identifier, adapter.label, find_executable(adapter)) for adapter in ADAPTERS]


def start_sign_in(adapter, executable, launcher=subprocess.Popen):
    """Open the agent's own sign-in in a console window by full path, so it works when the program is not in PATH.

    The window closes after a successful sign-in and stays open on an error, so the user can read it.
    """
    environment = dict(os.environ)
    environment.pop("CLAUDECODE", None)
    shell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
    command = '"{}" /d /s /c ""{}" {} || pause"'.format(shell, executable, " ".join(adapter.sign_in))
    return launcher(command, cwd=os.environ.get("USERPROFILE") or None, env=environment, creationflags=subprocess.CREATE_NEW_CONSOLE)


def adapter_for(identifier):
    for adapter in ADAPTERS:
        if adapter.identifier == identifier:
            return adapter
    raise ValueError("Unknown chat client")


class AgentRun:
    """One agent turn as an owned background process. poll() is the only method that hands events to Qt."""
    STDERR_LIMIT = 4096

    def __init__(self, adapter, executable, prompt, session, system, cwd, launcher=None):
        self.adapter = adapter
        self.events = queue.Queue()
        self.finished = False
        self.stopped = False
        self.done_seen = False
        if executable.lower().endswith((".cmd", ".bat")) and any(UNSAFE_FOR_SHIM.search(argument) for argument in adapter.command("x", "", session, system)[1:]):
            raise ValueError("Unsafe argument for a command shim")
        prepare = getattr(adapter, "prepare", None)
        text = prepare(prompt, session, system) if prepare else prompt
        environment = dict(os.environ)
        # A nested Claude Code session refuses to start when it inherits the variable of a parent one.
        environment.pop("CLAUDECODE", None)
        Path(cwd).mkdir(parents=True, exist_ok=True)
        self.executable = executable
        self._launch = lambda: (launcher or start_piped)(adapter.command(executable, text, session, system), str(cwd), environment)
        self._input = text.encode("utf-8")
        self._start()

    def _start(self):
        process = self._launch()
        self.process, self.stderr = process, b""
        self.stdin_thread = threading.Thread(target=self._write, args=(process, self._input), name="MaxUltraChatInput", daemon=True)
        self.stdout_thread = threading.Thread(target=self._read, args=(process,), name="MaxUltraChatOutput", daemon=True)
        self.stderr_thread = threading.Thread(target=self._read_errors, args=(process,), name="MaxUltraChatErrors", daemon=True)
        for thread in (self.stdin_thread, self.stdout_thread, self.stderr_thread):
            thread.start()

    def _write(self, process, data):
        try:
            process.stdin.write(data)
            process.stdin.close()
        except (OSError, ValueError):
            pass

    def _read(self, process):
        try:
            for raw in iter(process.stdout.readline, b""):
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("{"):
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict):
                    for item in self.adapter.parse(event):
                        self.events.put(item)
        except (OSError, ValueError):
            pass
        finally:
            self.events.put({"kind": "_closed"})

    def _read_errors(self, process):
        try:
            for raw in iter(lambda: process.stderr.read(1024), b""):
                self.stderr = (self.stderr + raw)[-self.STDERR_LIMIT:]
        except (OSError, ValueError):
            pass

    def _start_again(self):
        """Start once more for a program that refused a switch; it stopped before the request was sent."""
        retry = getattr(self.adapter, "retry_older", None)
        if self.stopped or self.done_seen or retry is None or not self.process.returncode or not retry(self.executable, self.stderr.decode("utf-8", "replace")):
            return False
        try:
            self._start()
        except (OSError, ValueError):
            return False
        return True

    def poll(self, limit=200):
        """Return the events read so far; called on the Qt main thread only."""
        events = []
        while len(events) < limit:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event["kind"] == "done":
                self.done_seen = True
            if event["kind"] == "_closed":
                self.process.wait()
                self.stderr_thread.join(1)
                for stream in (self.process.stdout, self.process.stderr):
                    try:
                        stream.close()
                    except (OSError, ValueError):
                        pass
                self._close_job()
                if self._start_again():
                    break
                self.finished = True
                if self.stopped:
                    events.append({"kind": "done", "ok": False, "stopped": True, "error": ""})
                elif not self.done_seen and self.process.returncode == 0 and getattr(self.adapter, "done_on_exit", False):
                    events.append({"kind": "done", "ok": True, "error": "", "usage": self.adapter.final_usage()})
                elif not self.done_seen:
                    text = self.stderr.decode("utf-8", "replace").strip()
                    hint = self.adapter.failure_hint(text)
                    message = hint or first_line(text, 400) or "{} exited with code {} before it answered.".format(self.adapter.label, self.process.returncode)
                    events.append({"kind": "done", "ok": False, "error": message})
                break
            if not self.stopped:
                events.append(event)
        return events

    def stop(self):
        if self.finished:
            return
        self.stopped = True
        self._close_job()
        try:
            self.process.kill()
        except OSError:
            pass

    def _close_job(self):
        job = getattr(self.process, "owned_job", None)
        if job is not None:
            # The job holds the agent and the MCP stdio server it started; never the shared daemon.
            job.close()


def start_piped(command, cwd, environment):
    """Start hidden and suspended, assign to a kill-on-close job, then resume: no descendant escapes Stop."""
    from .processes import ProcessJob
    job = ProcessJob()
    process = None
    try:
        process = subprocess.Popen(command, cwd=cwd, env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   creationflags=subprocess.CREATE_NO_WINDOW | 0x4)
        job.assign_and_resume(process)
        process.owned_job = job
        return process
    except Exception:
        if process:
            process.kill()
        job.close()
        raise
