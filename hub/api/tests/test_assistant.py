from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app import assistant


def fake_response(text, stop="end_turn"):
    usage = SimpleNamespace(input_tokens=100, cache_read_input_tokens=900, cache_creation_input_tokens=0, output_tokens=40)
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], usage=usage, stop_reason=stop,
                           model="claude-opus-5-5")


@pytest.fixture
def client():
    c = MagicMock()
    with patch.object(assistant, "enabled", return_value=True), patch.object(assistant, "_client", return_value=c):
        yield c


def test_answer_parsed_and_tokens_counted(client):
    client.beta.messages.create.return_value = fake_response('{"answered": true, "answer": "Press Approve."}')
    r = assistant.ask("Partner Network", "guide text", "claude-opus-5-5", [{"role": "user", "content": "q"}])
    assert (r.answered, r.answer, r.input_tokens, r.output_tokens) == (True, "Press Approve.", 1000, 40)
    kwargs = client.beta.messages.create.call_args.kwargs
    assert kwargs["output_config"]["format"]["schema"] == assistant.SCHEMA
    assert kwargs["fallbacks"] == "default" and "guide text" in kwargs["system"][0]["text"]


def test_refusal_and_bad_json_become_unanswered(client):
    client.beta.messages.create.return_value = fake_response("", stop="refusal")
    assert assistant.ask("A", "", "m", [{"role": "user", "content": "q"}]).answered is False
    client.beta.messages.create.return_value = fake_response("not json")
    assert assistant.ask("A", "", "m", [{"role": "user", "content": "q"}]).answered is False


def test_not_configured():
    with patch.object(assistant, "enabled", return_value=False), pytest.raises(assistant.AssistantUnavailable):
        assistant.ask("A", "", "m", [])


# CLI engine: answers through a signed-in Claude Code CLI instead of an API key

@pytest.fixture
def cli_mode(monkeypatch):
    from app.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "assistant_engine", "cli")
    monkeypatch.setattr(s, "assistant_api_key", "")
    monkeypatch.setattr(assistant, "cli_path", lambda: "/usr/local/bin/claude")
    return s


def cli_done(result, code=0, is_error=False):
    out = {"type": "result", "is_error": is_error, "result": result,
           "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "output_tokens": 7}}
    return SimpleNamespace(returncode=code, stdout=__import__("json").dumps(out).encode(), stderr=b"")


def test_cli_mode_is_enabled_without_an_api_key(cli_mode):
    assert assistant.enabled() is True


def test_cli_mode_is_off_when_no_cli_is_installed(cli_mode, monkeypatch):
    monkeypatch.setattr(assistant, "cli_path", lambda: None)
    assert assistant.enabled() is False


def test_cli_answer_is_parsed_and_runs_without_tools_or_api_key(cli_mode, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-leak")
    with patch.object(assistant.subprocess, "run",
                      return_value=cli_done('{"answered": true, "answer": "Press Release."}')) as run:
        r = assistant.ask("Site Builder", "guide", "claude-opus-5-5", [{"role": "user", "content": "How do I release?"}])
    assert (r.answered, r.answer, r.model, r.input_tokens, r.output_tokens) == \
        (True, "Press Release.", "cli:claude-opus-5-5", 15, 7)
    cmd = run.call_args.args[0]
    assert cmd[cmd.index("--tools") + 1] == ""
    assert cmd[cmd.index("--model") + 1] == "claude-opus-5-5"
    assert "ANTHROPIC_API_KEY" not in run.call_args.kwargs["env"]
    assert run.call_args.kwargs["input"] == b"How do I release?"


def test_cli_answer_with_extra_text_around_the_json(cli_mode):
    with patch.object(assistant.subprocess, "run",
                      return_value=cli_done('Here you go:\n{"answered": false, "answer": "Not in the guide."}')):
        r = assistant.ask("A", "", "m", [{"role": "user", "content": "q"}])
    assert (r.answered, r.answer) == (False, "Not in the guide.")


def test_cli_failure_or_timeout_makes_the_assistant_unavailable(cli_mode):
    with patch.object(assistant.subprocess, "run", return_value=cli_done("Not logged in", code=1, is_error=True)), \
            pytest.raises(assistant.AssistantUnavailable):
        assistant.ask("A", "", "m", [{"role": "user", "content": "q"}])
    with patch.object(assistant.subprocess, "run", side_effect=assistant.subprocess.TimeoutExpired("claude", 25)), \
            pytest.raises(assistant.AssistantUnavailable):
        assistant.ask("A", "", "m", [{"role": "user", "content": "q"}])


def test_cli_follow_up_sends_the_conversation(cli_mode):
    msgs = [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}, {"role": "user", "content": "q2"}]
    with patch.object(assistant.subprocess, "run", return_value=cli_done('{"answered": true, "answer": "x"}')) as run:
        assistant.ask("A", "", "m", msgs)
    sent = run.call_args.kwargs["input"].decode()
    assert "Person: q1" in sent and "You (earlier): a1" in sent and sent.rstrip().endswith("Person: q2")
