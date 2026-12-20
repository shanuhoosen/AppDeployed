"""The Ask bot. It answers "how do I...?" from the app's help guide (stored in the app registry) and says when the
guide does not cover the question, so the hub can log it as a bug. It gets no names, records or tools: only the
guide, the screen the person is on, and what they typed."""
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import anthropic

from .config import get_settings

log = logging.getLogger("feedbackhub.assistant")
_slots = threading.BoundedSemaphore(6)   # a slow model must never take every thread the rest of the API needs

SCHEMA = {
    "type": "object",
    "properties": {
        "answered": {"type": "boolean"},
        "answer": {"type": "string"},
    },
    "required": ["answered", "answer"],
    "additionalProperties": False,
}


class AssistantUnavailable(Exception):
    pass


@dataclass
class Reply:
    answered: bool
    answer: str
    model: str
    input_tokens: int
    output_tokens: int


def system_prompt(app_name: str, guide: str) -> str:
    return (
        f"You are the help assistant inside {app_name}, a Changecubed app. Answer questions about how to use "
        f"{app_name}, using only the guide below. Keep answers short and practical: numbered steps where it helps, "
        "and the names of the screens and buttons as the guide gives them.\n\n"
        "You cannot see the person's records and you cannot change anything for them. If the guide does not cover "
        "the question, or the person reports that something is broken, set answered to false and say briefly, in "
        "answer, that you could not find this in the guide and that the question has been passed to the team. "
        "Never invent screens, features or steps that the guide does not describe. If the question is not about "
        f"using {app_name}, set answered to true and say politely that you can only help with {app_name}.\n\n"
        f"<guide>\n{guide.strip() or '(No guide has been written for this app yet.)'}\n</guide>"
    )


@lru_cache
def _client() -> anthropic.Anthropic:
    # shorter than the proxy's 30-second limit, so people see our message and not a broken page
    return anthropic.Anthropic(api_key=get_settings().assistant_api_key, timeout=25.0, max_retries=0)


CLI_TIMEOUT_SECONDS = 25        # same reason as the API client's timeout
_cli_slots = threading.BoundedSemaphore(2)   # each CLI answer is a process; keep a burst from flooding the VM
CLI_JSON_RULE = (
    "\n\nReply with ONLY a JSON object, no other text and no code fence, in exactly this form: "
    '{"answered": true or false, "answer": "your answer"}'
)


def _cli_mode() -> bool:
    return get_settings().assistant_engine.strip().lower() == "cli"


def cli_path() -> str | None:
    """The claude binary for the CLI engine, or None when this machine has none."""
    configured = get_settings().assistant_cli.strip()
    if configured:
        p = Path(configured).expanduser()
        return str(p) if p.is_file() and os.access(p, os.X_OK) else None
    home = Path("~/.local/bin/claude").expanduser()
    if home.is_file() and os.access(home, os.X_OK):
        return str(home)
    return shutil.which("claude")


def enabled() -> bool:
    if _cli_mode():
        return cli_path() is not None
    return bool(get_settings().assistant_api_key)


def _conversation(messages: list[dict]) -> str:
    """The chat so far as one prompt: the CLI takes a single message, not a list of turns."""
    if len(messages) == 1:
        return str(messages[0]["content"])
    lines = []
    for m in messages:
        who = "Person" if m["role"] == "user" else "You (earlier)"
        lines.append(f"{who}: {m['content']}")
    return "The conversation so far; answer the person's last message.\n\n" + "\n\n".join(lines)


def _parse(text: str) -> dict:
    text = text.strip()
    try:
        return json.loads(text)
    except ValueError:
        found = re.search(r"\{.*\}", text, re.S)     # tolerate a stray sentence or fence around the object
        if not found:
            raise
        return json.loads(found.group(0))


def _ask_cli(app_name: str, guide: str, model: str, messages: list[dict]) -> Reply:
    cli = cli_path()
    if not cli:
        raise AssistantUnavailable("no cli")
    if not _cli_slots.acquire(blocking=False):
        raise AssistantUnavailable("busy")
    # The CLI must use its own sign-in (the subscription), never an API key that happens to be in the environment.
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    try:
        with tempfile.TemporaryDirectory(prefix="hub_ask_") as tmp:
            sys_file = Path(tmp) / "system.txt"
            sys_file.write_text(system_prompt(app_name, guide) + CLI_JSON_RULE, encoding="utf-8")
            # --tools "": a plain answer, nothing on this machine can be read or run. --setting-sources "" and
            # --strict-mcp-config: none of the machine's own Claude Code settings, memory, hooks or connectors apply.
            cmd = [cli, "-p", "--output-format", "json", "--model", model, "--system-prompt-file", str(sys_file),
                   "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
                   "--effort", "low"]
            done = subprocess.run(cmd, input=_conversation(messages).encode("utf-8"), capture_output=True,
                                  timeout=CLI_TIMEOUT_SECONDS, cwd=tmp, env=env)
    except subprocess.TimeoutExpired:
        log.warning("Assistant unavailable: CLI timed out")
        raise AssistantUnavailable("timeout")
    except OSError as e:
        log.error("Assistant needs attention: CLI could not start (%s)", type(e).__name__)
        raise AssistantUnavailable("cli")
    finally:
        _cli_slots.release()
    try:
        result = json.loads(done.stdout.decode("utf-8", errors="replace"))
    except ValueError:
        result = {}
    if done.returncode != 0 or not result or result.get("is_error"):
        why = str(result.get("result") or done.stderr.decode("utf-8", errors="replace"))[:200]
        log.error("Assistant needs attention: CLI call failed (exit %s): %s", done.returncode, why)
        raise AssistantUnavailable("cli")
    u = result.get("usage") or {}
    tokens_in = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + \
        (u.get("cache_creation_input_tokens") or 0)
    tokens_out = u.get("output_tokens") or 0
    used = f"cli:{model}"         # marks subscription work in the token log
    try:
        data = _parse(str(result.get("result") or ""))
        return Reply(bool(data["answered"]), str(data["answer"]).strip(), used, tokens_in, tokens_out)
    except (ValueError, KeyError, TypeError):
        log.warning("Assistant CLI reply was not valid JSON")
        return Reply(False, "I couldn't answer that properly, so I've passed it to the team.", used, tokens_in,
                     tokens_out)


def ask(app_name: str, guide: str, model: str, messages: list[dict]) -> Reply:
    if not enabled():
        raise AssistantUnavailable("not configured")
    if _cli_mode():
        return _ask_cli(app_name, guide, model, messages)
    if not _slots.acquire(blocking=False):
        raise AssistantUnavailable("busy")
    try:
        r = _client().beta.messages.create(
            model=model, max_tokens=4000,
            system=[{"type": "text", "text": system_prompt(app_name, guide), "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError, anthropic.BadRequestError,
            anthropic.NotFoundError) as e:
        log.error("Assistant needs attention: %s", type(e).__name__)   # bad key, no credit, or wrong model name
        raise AssistantUnavailable(type(e).__name__)
    except anthropic.APIError as e:
        log.warning("Assistant unavailable: %s", type(e).__name__)
        raise AssistantUnavailable(type(e).__name__)
    finally:
        _slots.release()
    u = r.usage
    tokens_in = (u.input_tokens or 0) + (getattr(u, "cache_read_input_tokens", 0) or 0) + \
        (getattr(u, "cache_creation_input_tokens", 0) or 0)
    if r.stop_reason == "refusal":
        return Reply(False, "I can't help with that one, so I've passed it to the team.", r.model, tokens_in, u.output_tokens)
    text = next((b.text for b in r.content if b.type == "text"), "")
    try:
        data = json.loads(text)
        return Reply(bool(data["answered"]), str(data["answer"]).strip(), r.model, tokens_in, u.output_tokens)
    except (ValueError, KeyError, TypeError):
        log.warning("Assistant reply was not valid JSON (stop=%s)", r.stop_reason)
        return Reply(False, "I couldn't answer that properly, so I've passed it to the team.", r.model, tokens_in,
                     u.output_tokens)
