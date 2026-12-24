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
