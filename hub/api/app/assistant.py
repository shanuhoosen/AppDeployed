"""The Ask bot. It answers "how do I...?" from the app's help guide (stored in the app registry) and says when the
guide does not cover the question, so the hub can log it as a bug. It gets no names, records or tools: only the
guide, the screen the person is on, and what they typed."""
import json
import logging
import threading
from dataclasses import dataclass
from functools import lru_cache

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


def enabled() -> bool:
    return bool(get_settings().assistant_api_key)


def ask(app_name: str, guide: str, model: str, messages: list[dict]) -> Reply:
    if not enabled():
        raise AssistantUnavailable("not configured")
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
