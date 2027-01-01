"""The Groq client: fallbacks, tool calls in place of text, and usage limits."""
import json

import groq
import httpx
import pytest

from app import llm
from app.config import settings
from app.services.agent import _requested_action

ACTION = {"action": "find_jobs", "args": {"keywords": ["AI engineer"], "level": "fresher"}}


def reply(content=None, tool=None):
    message = {"role": "assistant", "content": content}
    if tool:
        message["tool_calls"] = [{"id": "1", "type": "function", "function": {"name": tool[0], "arguments": json.dumps(tool[1])}}]
    return 200, {"id": "1", "object": "chat.completion", "created": 1, "model": "m",
                 "choices": [{"index": 0, "finish_reason": "stop", "message": message}]}


def rejected(name, arguments):
    return 400, {"error": {"code": "tool_use_failed", "message": "Tool choice is none, but model called a tool",
                           "failed_generation": json.dumps({"name": name, "arguments": arguments})}}


GONE = (404, {"error": {"code": "model_not_found", "message": "gone"}})


@pytest.fixture
def ask(monkeypatch):
    """Returns a function that answers requests with the given replies and returns (text, models asked, request bodies)."""
    monkeypatch.setattr(settings, "groq_api_key", "test")
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    original = groq.Groq

    def run(*replies, offered=(), headers=None, **options):
        bodies, queue = [], list(replies)

        def serve(request):
            if request.url.path.endswith("/models"):
                return httpx.Response(200, json={"object": "list", "data": [
                    {"id": i, "object": "model", "created": 1, "owned_by": "x"} for i in offered]})
            bodies.append(json.loads(request.content))
            status, body = queue.pop(0)
            return httpx.Response(status, json=body, headers=headers or {})
        monkeypatch.setattr(groq, "Groq", lambda **kw: original(**kw, http_client=httpx.Client(transport=httpx.MockTransport(serve))))
        text = llm.call_llm([{"role": "user", "content": options.pop("content", "hi")}], **options)
        return text, [b["model"] for b in bodies], bodies
    return run


@pytest.mark.parametrize("answer", [
    rejected("malloc.action", ACTION), rejected("find_jobs", ACTION["args"]),
    reply(tool=("find_jobs", ACTION["args"])), reply("", tool=("action", ACTION))])
def test_an_action_sent_as_a_tool_call_is_still_used(ask, answer):
    text, models, _ = ask(answer)
    assert _requested_action(text) == ACTION and len(models) == 1


@pytest.mark.parametrize("lost", [1, 2])
def test_a_rejected_action_missing_its_last_brackets_is_still_used(ask, lost):
    status, body = rejected("action", ACTION)
    body["error"]["failed_generation"] = body["error"]["failed_generation"][:-lost]
    text, models, _ = ask((status, body))
    assert _requested_action(text) == ACTION and len(models) == 1


def test_a_tool_is_offered_only_when_given(ask):
    _, _, [body] = ask(reply("ok"), tool={"name": "action", "parameters": {}})
    assert body["tools"] == [{"type": "function", "function": {"name": "action", "parameters": {}}}]
    assert "tools" not in ask(reply("ok"))[2][0]


def test_an_empty_or_missing_model_falls_back_to_the_next(ask):
    assert ask(reply(""), GONE, reply("<think>x</think>Hello"))[:2] == ("Hello", llm.GROQ_MODELS)


def test_models_groq_offers_now_are_used_when_the_known_ones_are_gone(ask):
    text, models, _ = ask(GONE, GONE, GONE, reply("Hello"), offered=["allam-2-7b", "whisper-large-v3", "new/model"])
    assert text == "Hello" and models[-1] == "new/model" and "allam-2-7b" not in models


def test_a_short_limit_is_waited_out_and_a_long_one_is_reported(ask):
    busy = (429, {"error": {"message": "limit"}})
    assert ask(busy, busy, busy, reply("Hello"), headers={"retry-after": "3"})[0] == "Hello"
    with pytest.raises(llm.LLMBusyError):
        ask(busy, busy, busy, headers={"retry-after": "3600"})


def test_long_requests_ask_for_a_shorter_reply_and_effort_goes_to_models_that_know_it(ask):
    _, _, [body] = ask(reply("ok"), content="x" * 12_000, max_tokens=6000, effort="low")
    assert body["max_tokens"] == settings.groq_tokens_per_minute - 4000 and body["reasoning_effort"] == "low"
    _, _, bodies = ask(GONE, GONE, reply("ok"), effort="low")
    assert "reasoning_effort" not in bodies[2]
