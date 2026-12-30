# Chat agent adapters and the owned background run, with synthetic agents only: no AI client, Max or scene.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

import base64
import json
import os
import pathlib
import shutil
import subprocess
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "python"))
from max_ultra import agents
from max_ultra.agents import AgentRun, ClaudeCode, Codex, OpenCode, SYSTEM_PROMPT, start_piped

FAKE_AGENT = r'''
import json, sys, time
mode = sys.argv[1]
prompt = sys.stdin.buffer.read().decode("utf-8")
sys.stdout = open(sys.stdout.fileno(), "w", encoding="utf-8", closefd=False)
def say(event):
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()
if mode == "answer":
    say({"type": "system", "subtype": "init", "session_id": "synthetic-1", "model": "synthetic", "mcp_servers": [{"name": "max-ultra-mcp", "status": "connected"}]})
    say({"type": "stream_event", "event": {"type": "message_start", "message": {"id": "m1"}}, "session_id": "synthetic-1"})
    say({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Echo: " + prompt.strip()}}, "session_id": "synthetic-1"})
    say({"type": "assistant", "message": {"id": "m1", "content": [{"type": "text", "text": "Echo: " + prompt.strip()}]}, "session_id": "synthetic-1"})
    say({"type": "result", "subtype": "success", "is_error": False, "result": "done", "session_id": "synthetic-1"})
elif mode == "login":
    sys.stderr.write("Not logged in. Please run /login\n")
    sys.exit(1)
elif mode == "codex":
    # Codex 0.167 stops on the switches that came with 0.180, before it reads the request.
    for switch in ("--web-search", "--effort", "--approvals-reviewer"):
        if switch in sys.argv:
            sys.stderr.write("error: unexpected argument '" + switch + "' found\n\n  tip: to pass '" + switch + "' as a value, use '-- " + switch + "'\n")
            sys.exit(2)
    say({"type": "thread.started", "thread_id": "old-1"})
    say({"type": "item.completed", "item": {"id": "i", "type": "agent_message", "text": "Echo: " + prompt.strip()}})
    say({"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}})
elif mode == "refuses":
    sys.stderr.write("error: unexpected argument '--web-search' found\n")
    sys.exit(2)
elif mode == "hang":
    say({"type": "system", "subtype": "init", "session_id": "synthetic-2", "mcp_servers": []})
    time.sleep(60)
'''


def drain(run, seconds=20):
    events, deadline = [], time.monotonic() + seconds
    while not run.finished and time.monotonic() < deadline:
        events += run.poll()
        time.sleep(0.02)
    return events


class AdapterTests(unittest.TestCase):
    def test_pictures_in_tool_results(self):
        data = base64.b64encode(b"picture").decode("ascii")
        claude = agents.ClaudeCode()
        done = claude.parse({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a", "content": [
            {"type": "text", "text": "ok"}, {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}]}]}})
        self.assertEqual(done[0]["images"], [(b"picture", ".png")])
        codex = agents.Codex().parse({"type": "item.completed", "item": {"id": "b", "type": "mcp_tool_call", "tool": "max_capture_viewport", "status": "completed",
            "result": {"content": [{"type": "image", "data": data, "mimeType": "image/jpeg"}]}}})
        self.assertEqual(codex[1]["images"], [(b"picture", ".jpg")])
        opencode = agents.OpenCode().parse({"type": "tool_use", "part": {"callID": "c", "tool": "max_capture_viewport", "state": {"status": "completed",
            "attachments": [{"type": "file", "mime": "image/png", "url": "data:image/png;base64," + data}]}}})
        self.assertEqual(opencode[-1]["images"], [(b"picture", ".png")])
        for bad in (None, "text", [{"type": "image", "data": "%%%", "mimeType": "image/png"}], [{"type": "image", "data": data, "mimeType": "image/svg+xml"}],
                    [{"type": "file", "mime": "image/png", "url": "https://example.com/a.png"}]):
            self.assertEqual(agents.result_images(bad), [])
        self.assertEqual(len(agents.result_images([{"type": "image", "data": data, "mimeType": "image/png"}] * 9)), agents.PICTURE_LIMIT)

    def test_claude_stream_text_tools_and_result(self):
        adapter = ClaudeCode()
        lines = [
            {"type": "system", "subtype": "init", "session_id": "s1", "model": "m", "mcp_servers": [{"name": "max-ultra-mcp", "status": "connected"}]},
            {"type": "stream_event", "event": {"type": "message_start", "message": {"id": "a"}}},
            {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "**Hi**"}}},
            {"type": "assistant", "message": {"id": "a", "content": [{"type": "text", "text": "**Hi**"}]}},
            {"type": "assistant", "message": {"id": "b", "content": [{"type": "tool_use", "id": "t0", "name": "ToolSearch", "input": {"query": "select:x"}},
                                                                     {"type": "tool_use", "id": "t1", "name": "mcp__max-ultra-mcp__max_run_script", "input": {"activity": "Create wall openings", "script": "x"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"},
                                                     {"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": [{"type": "text", "text": "Script failed\nline 2"}]}]}},
            {"type": "result", "subtype": "success", "is_error": False, "result": "**Hi**", "total_cost_usd": 0.0421,
             "usage": {"input_tokens": 12, "cache_creation_input_tokens": 300, "cache_read_input_tokens": 15000, "output_tokens": 420}},
        ]
        events = [event for line in lines for event in adapter.parse(line)]
        kinds = [event["kind"] for event in events]
        self.assertEqual(adapter.session, "s1")
        # Text streamed as deltas is not repeated from the final assistant message.
        self.assertEqual([event["text"] for event in events if event["kind"] == "text"], ["**Hi**"])
        tools = [event for event in events if event["kind"] == "tool"]
        self.assertEqual([(tool["name"], tool["detail"]) for tool in tools], [("max_run_script", "Create wall openings")])
        done = [event for event in events if event["kind"] == "tool_done"]
        self.assertEqual(len(done), 1)
        self.assertFalse(done[0]["ok"])
        self.assertEqual(done[0]["detail"], "Script failed line 2")
        self.assertEqual(kinds[-1], "done")
        self.assertTrue(events[-1]["ok"])
        self.assertEqual(events[-1]["usage"], {"input": 312, "cached": 15000, "output": 420, "cost": 0.0421, "approximate": False})

    def test_claude_reports_missing_server_and_login(self):
        adapter = ClaudeCode()
        events = adapter.parse({"type": "system", "subtype": "init", "session_id": "s", "mcp_servers": [{"name": "max-ultra-mcp", "status": "failed"}]})
        self.assertIn("failed", events[-1]["text"])
        events = adapter.parse({"type": "system", "subtype": "init", "session_id": "s", "mcp_servers": []})
        self.assertIn("AI Client Setup", events[-1]["text"])
        done = adapter.parse({"type": "result", "subtype": "success", "is_error": True, "result": "Invalid API key - Please run /login"})[0]
        self.assertFalse(done["ok"])
        self.assertIn("not signed in", done["error"])

    def test_claude_command_resumes_and_allows_only_our_tools(self):
        command = ClaudeCode().command("claude.exe", "ignored", "abc", "system")
        self.assertEqual(command[command.index("--allowedTools") + 1], "mcp__max-ultra-mcp")
        self.assertEqual(command[command.index("--permission-mode") + 1], "auto")
        self.assertEqual(command[-2:], ["--resume", "abc"])
        self.assertNotIn("ignored", command)
        self.assertNotIn("--resume", ClaudeCode().command("claude.exe", "", "", "system"))

    def test_codex_events(self):
        adapter = Codex()
        lines = [{"type": "thread.started", "thread_id": "th"}, {"type": "turn.started"},
                 {"type": "item.started", "item": {"id": "i1", "type": "mcp_tool_call", "server": "max-ultra-mcp", "tool": "max_create_box", "arguments": {"name": "Table"}}},
                 {"type": "item.completed", "item": {"id": "i1", "type": "mcp_tool_call", "tool": "max_create_box", "status": "completed"}},
                 {"type": "item.completed", "item": {"id": "i2", "type": "agent_message", "text": "Created."}},
                 {"type": "turn.completed", "usage": {"input_tokens": 9000, "cached_input_tokens": 8000, "output_tokens": 150}}]
        events = [event for line in lines for event in adapter.parse(line)]
        self.assertEqual(adapter.session, "th")
        self.assertEqual([event["kind"] for event in events], ["session", "thinking", "tool", "tool", "tool_done", "text", "done"])
        self.assertEqual(events[2]["detail"], "Table")
        self.assertEqual(events[-1]["usage"]["input"], 1000)
        self.assertEqual(events[-1]["usage"]["cached"], 8000)
        priced = Codex()
        priced.model = "gpt-5.6-luna"
        usage = priced.parse({"type": "turn.completed", "usage": {"input_tokens": 1000000, "cached_input_tokens": 0, "output_tokens": 1000000}})[0]["usage"]
        self.assertAlmostEqual(usage["cost"], 1.40)
        self.assertTrue(usage["approximate"])
        unknown = Codex()
        unknown.model = "unknown-model"
        self.assertIsNone(unknown.parse({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 1}})[0]["usage"]["cost"])
        resumed = Codex().command("codex.exe", "", "th", "s")
        self.assertEqual(resumed[1:3], ["exec", "resume"])
        self.assertEqual(resumed[-2:], ["th", "-"])
        self.assertEqual(resumed[resumed.index("--approvals-reviewer") + 1], "auto-review")
        self.assertEqual(resumed[resumed.index("--web-search") + 1], "live")
        first = Codex().command("codex.exe", "", "", "s")
        self.assertIn("--approve-for-me", first)
        self.assertNotIn("resume", first)
        self.assertEqual(first[-1], "-")
        steps = [event for line in (
            {"type": "item.started", "item": {"id": "w", "type": "web_search", "query": "", "action": {"type": "other"}}},
            {"type": "item.completed", "item": {"id": "w", "type": "web_search", "query": "https://www.ikea.com/chair", "action": {"type": "open_page", "url": "https://www.ikea.com/chair"}}},
            {"type": "item.started", "item": {"id": "j", "type": "mcp_tool_call", "server": "code_mode", "tool": "js"}}) for event in Codex().parse(line)]
        self.assertEqual([(event["kind"], event.get("name"), event.get("detail")) for event in steps],
                         [("tool", "web search", ""), ("tool", "open page", "ikea.com/chair"), ("tool_done", None, "")])
        self.assertTrue(adapter.prepare("hi", "", "context").startswith("context"))
        self.assertEqual(adapter.prepare("hi", "th", "context"), "hi")
        failed = Codex().parse({"type": "turn.failed", "error": {"message": "401 Unauthorized"}})[0]
        self.assertIn("not signed in", failed["error"])

    def test_model_and_effort_reach_the_command(self):
        claude = ClaudeCode()
        claude.model, claude.effort = "opus", "high"
        command = claude.command("claude", "", "", "s")
        self.assertEqual(command[command.index("--model") + 1], "opus")
        self.assertEqual(command[command.index("--effort") + 1], "high")
        self.assertNotIn("--model", ClaudeCode().command("claude", "", "", "s"))
        codex = Codex()
        codex.model, codex.effort = "listed", "xhigh"
        command = codex.command("codex", "", "th", "s")
        self.assertEqual(command[command.index("-m") + 1], "listed")
        self.assertEqual(command[command.index("--effort") + 1], "xhigh")
        self.assertEqual([value for value, _ in OpenCode.models()], [""])
        self.assertEqual(OpenCode.efforts(""), [])

    def test_claude_models_name_their_versions(self):
        self.assertEqual(agents.model_label("claude-opus-5-6"), "Opus 5.6")
        self.assertEqual(agents.model_label("gpt-6-luna"), "gpt-6-luna")
        labels = dict(ClaudeCode.models())
        self.assertEqual(labels["fable"], "Fable 5.2")
        self.assertEqual(labels[""], "Auto")
        labels = dict(ClaudeCode.models({"opus": "claude-opus-6-0", "": "claude-sonnet-5-6"}))
        self.assertEqual(labels["opus"], "Opus 6.0")
        self.assertEqual(labels[""], "Auto (Sonnet 5.6)")

    def test_opencode_reports_usage_and_local_saving_on_exit(self):
        adapter = OpenCode()
        adapter.parse({"type": "step_finish", "sessionID": "o1", "part": {"tokens": {"input": 1000, "output": 300, "reasoning": 200, "cache": {"read": 4000, "write": 0}}, "cost": 0}})
        usage = adapter.final_usage()
        self.assertEqual((usage["input"], usage["cached"], usage["output"]), (1000, 4000, 500))
        self.assertIsNone(usage["cost"])
        self.assertGreater(usage["saved"], 0)
        paid = OpenCode()
        paid.parse({"type": "step_finish", "part": {"tokens": {"input": 10, "output": 5}, "cost": 0.25}})
        self.assertEqual(paid.final_usage()["cost"], 0.25)
        self.assertNotIn("saved", paid.final_usage())

    def test_codex_images_and_model(self):
        folder = Path(tempfile.mkdtemp())
        try:
            picture = folder / "photo.png"
            picture.write_bytes(b"png")
            document = folder / "plan.pdf"
            document.write_bytes(b"pdf")
            prompt = "Model it\n\n" + agents.ATTACHMENT_HEADER + "\n- " + str(picture) + "\n- " + str(document)
            command = Codex().command("codex.exe", prompt, "", "s")
            self.assertIn("--image=" + str(picture), command)
            self.assertFalse(any(str(document) in argument for argument in command))
            home = folder / "codex"
            home.mkdir()
            (home / "config.toml").write_text('model = "app-only-model"\n[profiles.x]\nmodel = "other"\n', encoding="utf-8")
            (home / "models_cache.json").write_text(json.dumps({"models": [{"slug": "hidden", "visibility": "hide"}, {"slug": "listed", "visibility": "list", "supported_reasoning_levels": [{"effort": "low"}, {"effort": "high"}]}]}), encoding="utf-8")
            previous = os.environ.get("CODEX_HOME")
            os.environ["CODEX_HOME"] = str(home)
            try:
                self.assertEqual(agents.codex_model(), "listed")
                self.assertEqual([value for value, _ in Codex.models()], ["", "listed"])
                self.assertEqual(Codex.default_model(), "")
                self.assertEqual(Codex.efforts(""), ["", "low", "high"])
                self.assertEqual(Codex.default_effort(""), "high")
                (home / "config.toml").write_text('model = "listed"\n', encoding="utf-8")
                self.assertEqual(agents.codex_model(), "")
            finally:
                if previous is None:
                    os.environ.pop("CODEX_HOME", None)
                else:
                    os.environ["CODEX_HOME"] = previous
        finally:
            shutil.rmtree(str(folder), ignore_errors=True)

    def test_saved_sessions_are_found_in_the_agents_own_folders(self):
        folder = Path(tempfile.mkdtemp())
        saved = {name: os.environ.get(name) for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME")}
        try:
            os.environ["CLAUDE_CONFIG_DIR"] = str(folder / "claude")
            os.environ["CODEX_HOME"] = str(folder / "codex")
            self.assertIsNone(ClaudeCode.session_exists("0f6e2c1a-1111-2222-3333-444455556666"))
            self.assertIsNone(Codex.session_exists("0f6e2c1a-1111-2222-3333-444455556666"))
            (folder / "claude" / "projects" / "C--work").mkdir(parents=True)
            (folder / "claude" / "projects" / "C--work" / "0f6e2c1a-1111-2222-3333-444455556666.jsonl").write_text("{}", encoding="utf-8")
            day = folder / "codex" / "sessions" / "2026" / "12" / "24"
            day.mkdir(parents=True)
            (day / "rollout-2026-12-24T10-00-00-0f6e2c1a-1111-2222-3333-444455556666.jsonl").write_text("{}", encoding="utf-8")
            self.assertTrue(ClaudeCode.session_exists("0f6e2c1a-1111-2222-3333-444455556666"))
            self.assertTrue(Codex.session_exists("0f6e2c1a-1111-2222-3333-444455556666"))
            self.assertFalse(ClaudeCode.session_exists("99999999-1111-2222-3333-444455556666"))
            self.assertFalse(Codex.session_exists("99999999-1111-2222-3333-444455556666"))
            self.assertFalse(ClaudeCode.session_exists("../escape"))
            self.assertIsNone(OpenCode.session_exists("ses_abc123456"))
            self.assertTrue(ClaudeCode.resume_failed("No conversation found with session ID: abc"))
            self.assertFalse(ClaudeCode.resume_failed("Rate limit reached"))
        finally:
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
            shutil.rmtree(str(folder), ignore_errors=True)

    def test_opencode_model_list_is_parsed_with_local_models_first(self):
        output = ("\x1b[2mopencode\x1b[0m\nanthropic/claude-sonnet-5-6\nopenai/gpt-6.1-sol\nollama/qwen3:8b\nlmstudio/google/gemma-4-12b\n"
                  "openai/gpt-6.1-sol\nevil/x\"&calc\nnot a model line\n")
        models = agents.parse_opencode_models(output)
        self.assertEqual(models, ["ollama/qwen3:8b", "lmstudio/google/gemma-4-12b", "anthropic/claude-sonnet-5-6", "openai/gpt-6.1-sol"])
        self.assertEqual(agents.opencode_model_label("ollama/qwen3:8b"), "qwen3:8b (Ollama, local)")
        self.assertEqual(agents.opencode_model_label("lmstudio/google/gemma-4-12b"), "google/gemma-4-12b (LM Studio, local)")
        self.assertEqual(agents.opencode_model_label("openai/gpt-6.1-sol"), "gpt-6.1-sol (openai)")

    def standin(self, body):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(folder), True)
        script = folder / "opencode.cmd"
        script.write_text("@echo off\r\n" + body + "\r\n", encoding="utf-8")
        return str(script)

    def test_opencode_models_come_from_a_hidden_standalone_listing(self):
        commands = []
        real = agents.start_piped
        launcher = lambda command, cwd, environment: commands.append(command) or real(command, cwd, environment)
        listing = agents.ModelListing()
        executable = self.standin("echo openai/gpt-6.1-sol\r\necho ollama/qwen3:8b")
        self.assertTrue(listing.start(executable, launcher))
        listing.thread.join(30)
        self.assertEqual(commands, [[executable, "models", "--standalone"]])
        self.assertEqual(listing.snapshot(), ("ready", ["ollama/qwen3:8b", "openai/gpt-6.1-sol"], ""))
        original = agents.OPENCODE_MODELS
        agents.OPENCODE_MODELS = listing
        try:
            self.assertEqual(OpenCode.models(), [("", "Auto"), ("ollama/qwen3:8b", "qwen3:8b (Ollama, local)"), ("openai/gpt-6.1-sol", "gpt-6.1-sol (openai)")])
        finally:
            agents.OPENCODE_MODELS = original

    def test_opencode_listing_failures_keep_the_default(self):
        empty = agents.ModelListing()
        empty.start(self.standin("echo Error: no providers 1>&2"))
        empty.thread.join(30)
        state, models, error = empty.snapshot()
        self.assertEqual((state, models), ("failed", []))
        self.assertIn("no providers", error)
        slow = agents.ModelListing()
        started = time.monotonic()
        slow.start(self.standin("ping -n 20 127.0.0.1 >nul\r\necho openai/late"), timeout=1)
        slow.thread.join(30)
        state, models, error = slow.snapshot()
        self.assertEqual((state, models), ("failed", []))
        self.assertIn("within 1 seconds", error)
        self.assertLess(time.monotonic() - started, 15)
        missing = agents.ModelListing()
        original = agents.find_executable
        agents.find_executable = lambda adapter: None
        try:
            missing.start()
            missing.thread.join(10)
        finally:
            agents.find_executable = original
        self.assertEqual(missing.snapshot(), ("failed", [], "OpenCode was not found on this computer."))

    def test_opencode_model_reaches_the_command_and_unsafe_names_are_refused(self):
        adapter = OpenCode()
        adapter.model = "lmstudio/google/gemma-4-12b"
        self.assertEqual(adapter.command("opencode.exe", "", "", "s"), ["opencode.exe", "run", "--format", "json", "--model", "lmstudio/google/gemma-4-12b"])
        self.assertEqual(adapter.command("opencode.exe", "", "ses_1", "s"), ["opencode.exe", "run", "--format", "json", "--session", "ses_1", "--model", "lmstudio/google/gemma-4-12b"])
        adapter.model = ""
        self.assertNotIn("--model", adapter.command("opencode.exe", "", "ses_1", "s"))
        adapter.model = 'openai/x"&calc'
        launched = []
        with self.assertRaises(ValueError):
            AgentRun(adapter, "C:\\tools\\opencode.cmd", "hi", "", "system", tempfile.gettempdir(), launcher=lambda *args: launched.append(args))
        self.assertEqual(launched, [])

    def test_opencode_events(self):
        adapter = OpenCode()
        lines = [{"type": "step_start", "sessionID": "ses_1", "part": {}},
                 {"type": "tool_use", "sessionID": "ses_1", "part": {"callID": "c1", "tool": "max-ultra-mcp_max_scene_summary", "state": {"status": "completed", "input": {}}}},
                 {"type": "text", "sessionID": "ses_1", "part": {"type": "text", "text": "Scene has 3 objects."}}]
        events = [event for line in lines for event in adapter.parse(line)]
        self.assertEqual(adapter.session, "ses_1")
        self.assertEqual([event["kind"] for event in events], ["session", "thinking", "tool", "tool_done", "text"])
        self.assertEqual(events[2]["name"], "max_scene_summary")
        self.assertEqual(OpenCode().command("opencode.exe", "", "ses_1", "s")[-2:], ["--session", "ses_1"])

    def test_system_prompt_is_safe_for_command_shims(self):
        system = SYSTEM_PROMPT.format(year=2027, pid=1234)
        self.assertIsNone(agents.UNSAFE_FOR_SHIM.search(system))
        self.assertIn("1234", system)

    def test_tool_detail_is_short_and_single_line(self):
        self.assertEqual(agents.tool_detail({"activity": "  Assign\n tree   materials "}), "Assign tree materials")
        self.assertTrue(agents.tool_detail({"name": "x" * 200}).endswith("..."))
        self.assertEqual(agents.tool_detail('{"name": "Box"}'), "Box")
        self.assertEqual(agents.tool_detail("not json"), "")
        self.assertEqual(agents.tool_detail({"url": "https://www.example.com/chair"}), "example.com/chair")
        self.assertEqual(agents.tool_detail({"file_path": "C:\\Users\\someone\\Desktop\\chair.pdf"}), "chair.pdf")


class RunTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.script = pathlib.Path(self.folder.name) / "fake_agent.py"
        self.script.write_text(FAKE_AGENT, encoding="utf-8")

    def tearDown(self):
        self.folder.cleanup()

    def start(self, mode, prompt="Hello Max"):
        launcher = lambda command, cwd, environment: start_piped([sys.executable, str(self.script), mode], cwd, environment)
        return AgentRun(ClaudeCode(), "claude.exe", prompt, "", "system", pathlib.Path(self.folder.name) / "chat", launcher=launcher)

    def test_answer_streams_through_the_queue(self):
        run = self.start("answer", "Gr\u00f6\u00dfe \u2013 caf\u00e9 \u2713")
        events = drain(run)
        self.assertTrue(run.finished)
        texts = [event["text"] for event in events if event["kind"] == "text"]
        self.assertEqual(texts, ["Echo: Gr\u00f6\u00dfe \u2013 caf\u00e9 \u2713"])
        self.assertEqual(events[-1]["kind"], "done")
        self.assertTrue(events[-1]["ok"])
        self.assertEqual(run.adapter.session, "synthetic-1")

    def test_exit_without_result_reports_stderr_hint(self):
        events = drain(self.start("login"))
        self.assertEqual(events[-1]["kind"], "done")
        self.assertFalse(events[-1]["ok"])
        self.assertIn("not signed in", events[-1]["error"])

    def test_sign_in_starts_by_full_path(self):
        # A harmless stand-in for the agent in a folder with a space, started the way the sign-in is, but without a window.
        folder = pathlib.Path(self.folder.name) / "My Tools & More"
        folder.mkdir()
        shim, seen = folder / "claude.cmd", folder / "seen.txt"
        shim.write_text('@echo %1 %2> "%~dp0seen.txt"\r\n', encoding="ascii")
        started = []

        def launcher(command, cwd, env, creationflags):
            started.append(command)
            self.assertNotIn("CLAUDECODE", env)
            self.assertEqual(creationflags, subprocess.CREATE_NEW_CONSOLE)
            return subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(agents.start_sign_in(ClaudeCode, str(shim), launcher).wait(20), 0)
        self.assertEqual(seen.read_text().split(), ["auth", "login"])
        self.assertEqual(agents.start_sign_in(Codex, str(shim), launcher).wait(20), 0)
        self.assertEqual(seen.read_text().split(), ["login"])

    def test_older_codex_gets_config_values(self):
        saved, Codex.older = Codex.older, set()
        started = []

        def turn(mode, session):
            def launcher(command, cwd, environment):
                started.append(command)
                return start_piped([sys.executable, str(self.script), mode] + command[1:], cwd, environment)
            codex = Codex()
            codex.effort = "high"
            return drain(AgentRun(codex, "codex.exe", "Hello", session, "system", pathlib.Path(self.folder.name) / "chat", launcher=launcher))
        try:
            events = turn("codex", "")
            self.assertEqual(len(started), 2)
            self.assertTrue(events[-1]["ok"])
            self.assertEqual([event["kind"] for event in events], ["session", "text", "done"])
            self.assertIn("Hello", events[1]["text"])
            self.assertIn("web_search=live", started[1])
            self.assertIn("model_reasoning_effort=high", started[1])
            self.assertIn("--approve-for-me", started[1])
            # The next message goes straight to the form this program understands.
            self.assertTrue(turn("codex", "old-1")[-1]["ok"])
            self.assertEqual(len(started), 3)
            self.assertIn("approvals_reviewer=auto_review", started[2])
            # A program that refuses both forms is started twice, never in a loop, and its own message is shown.
            Codex.older, started[:] = set(), []
            events = turn("refuses", "")
            self.assertEqual(len(started), 2)
            self.assertIn("unexpected argument", events[-1]["error"])
        finally:
            Codex.older = saved

    def test_codex_from_npm_is_found_next_to_the_desktop_app(self):
        root = os.path.join(self.folder.name, "Codex User")
        environment = {"USERPROFILE": root, "LOCALAPPDATA": os.path.join(root, "Local"), "APPDATA": os.path.join(root, "Roaming"), "ProgramW6432": os.path.join(root, "Program Files")}
        os.makedirs(os.path.join(root, "Program Files", "WindowsApps", "OpenAI.Codex_26.1.0.0_x64__a"))
        saved = {key: os.environ.get(key) for key in environment}
        which, agents.shutil.which = agents.shutil.which, lambda name: None
        os.environ.update(environment)
        try:
            self.assertEqual(list(agents.candidates(Codex))[-1], os.path.join(root, "Roaming", "npm", "codex.cmd"))
        finally:
            agents.shutil.which = which
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_stop_kills_the_owned_process(self):
        run = self.start("hang")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not any(event["kind"] == "session" for event in run.poll()):
            time.sleep(0.02)
        run.stop()
        events = drain(run)
        self.assertTrue(run.finished)
        self.assertTrue(events[-1].get("stopped"))
        self.assertIsNotNone(run.process.poll())

    def test_opencode_is_found_where_it_installs(self):
        root = os.path.join(self.folder.name, "Locate User")
        local, appdata, programs = os.path.join(root, "Local"), os.path.join(root, "Roaming"), os.path.join(root, "Program Files")

        def put(*parts):
            path = os.path.join(*parts)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "wb").close()
            return path

        environment = {"USERPROFILE": root, "LOCALAPPDATA": local, "APPDATA": appdata, "ProgramFiles": programs, "PATH": ""}
        saved = {key: os.environ.get(key) for key in environment}
        which, agents.shutil.which = agents.shutil.which, lambda name: None
        os.environ.update(environment)
        try:
            self.assertIsNone(agents.find_executable(OpenCode))
            # Neither the desktop program nor its updater is the command-line OpenCode.
            put(local, "Programs", "ai.opencode.desktop", "opencode-desktop.exe")
            put(local, "Programs", "ai.opencode.desktop", "OpenCode.exe")
            put(local, "@opencodedesktop-updater", "opencode-cli.exe")
            self.assertIsNone(agents.find_executable(OpenCode))
            system_wide = put(programs, "OpenCode", "resources", "opencode-cli.exe")
            self.assertEqual(agents.find_executable(OpenCode), system_wide)
            sidecar = put(local, "Programs", "ai.opencode.desktop", "opencode-cli.exe")
            self.assertEqual(agents.find_executable(OpenCode), sidecar)
            installed = put(appdata, "npm", "opencode.cmd")
            self.assertEqual(agents.find_executable(OpenCode), installed)
        finally:
            agents.shutil.which = which
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_unsafe_shim_arguments_are_refused(self):
        with self.assertRaises(ValueError):
            AgentRun(ClaudeCode(), "claude.cmd", "hi", "", 'say "hi" & exit', self.folder.name, launcher=lambda *args: None)


if __name__ == "__main__":
    unittest.main(verbosity=1)
