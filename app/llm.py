"""
Thin LLM client wrapper.

A single call_llm() function that takes message history and returns a
reply.

call_llm() accepts an optional system prompt override so the same
wrapper serves both plain chat (app/main system prompt) and memory
extraction (app/memory_extraction's own system prompt) without
duplicating provider logic.

Two providers are supported:
- "groq"      - free, no billing setup, OpenAI-compatible API. Default,
                good for getting the MVP running without billing setup.
- "anthropic" - requires a funded console.anthropic.com account.
                Switch to this later by setting LLM_PROVIDER=anthropic.
"""
import json
import logging
import re
import time

from app.config import settings

logger = logging.getLogger("memora.llm")

# Tried in order when a model is busy, gone or gives no answer. Current list: https://console.groq.com/docs/models
GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
NOT_FOR_CHAT = re.compile("whisper|guard|orpheus|tts|allam|compound", re.IGNORECASE)
MIN_REPLY_TOKENS = 800
MAX_WAIT = 20  # seconds to wait for a busy model before giving up


class LLMError(RuntimeError):
    """Raised when no model gave an answer."""


class LLMBusyError(LLMError):
    """Every model has reached its usage limit."""


def _clean_llm_response(text: str) -> str:
    """Strips reasoning tags such as <think>...</think>."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def _tool_call_as_text(name: str, arguments) -> str:
    """Some models answer with a tool call instead of text. Turns it into the JSON that was asked for."""
    if isinstance(arguments, str):
        arguments = json.loads(arguments)
    if "action" in arguments or name.split(".")[-1].lower() in ("json", "action", "reply", "response"):
        return json.dumps(arguments)
    return json.dumps({"action": name.split(".")[-1], "args": arguments})


def _rejected_tool_call(exc: Exception) -> str:
    """Groq refuses a tool call nobody offered, but sends it back in the error."""
    for missing in ("", "}", "}}"):  # models sometimes forget the last brackets
        try:
            call = json.loads(exc.body["error"]["failed_generation"] + missing)
            return _tool_call_as_text(call["name"], call["arguments"])
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return ""


def _reply_tokens(messages: list[dict], wanted: int) -> int:
    """Groq counts the reply's maximum length towards the limit per minute, so a long request gets a shorter reply."""
    used = sum(len(m["content"]) for m in messages) // 3
    return max(MIN_REPLY_TOKENS, min(wanted, settings.groq_tokens_per_minute - used))


def _call_groq(history: list[dict], model: str | None, system: str, max_tokens: int, effort: str | None,
               tool: dict | None) -> str:
    from groq import APIStatusError, Groq, GroqError

    if not settings.groq_api_key.strip():
        raise LLMError("GROQ_API_KEY is not configured. Get a free key at https://console.groq.com/keys")

    # No automatic retries: moving to the next model is faster than waiting for a busy one.
    client = Groq(api_key=settings.groq_api_key.strip(), max_retries=0, timeout=60)
    messages = [{"role": "system", "content": system}] + history
    max_tokens = _reply_tokens(messages, max_tokens)
    problems: dict[str, str] = {}
    waits: dict[str, float] = {}

    def ask(name: str) -> str:
        options = {"extra_body": {"reasoning_effort": effort}} if effort and "gpt-oss" in name else {}
        if tool:
            options["tools"] = [{"type": "function", "function": tool}]
        try:
            choice = client.chat.completions.create(model=name, messages=messages, max_tokens=max_tokens, **options).choices[0]
            text = _clean_llm_response(choice.message.content or "")
            if choice.message.tool_calls:
                call = choice.message.tool_calls[0].function
                text = _tool_call_as_text(call.name, call.arguments)
            if not text:
                problems[name] = f"empty reply, finish reason {choice.finish_reason}"
        except APIStatusError as exc:
            text = _rejected_tool_call(exc)
            problems[name] = str(exc)
            if exc.status_code == 429:
                try:
                    waits[name] = float(exc.response.headers.get("retry-after", ""))
                except ValueError:
                    waits[name] = MAX_WAIT
        except (GroqError, ValueError, TypeError) as exc:
            text, problems[name] = "", f"{type(exc).__name__}: {exc}"
        if not text:
            logger.warning("Groq model %s gave no answer: %s", name, problems[name])
        return text

    names = list(dict.fromkeys([model or settings.groq_model, *GROQ_MODELS]))
    for name in names:
        if text := ask(name):
            return text

    if waits:
        soonest = min(waits, key=waits.get)
        if waits[soonest] <= MAX_WAIT:
            time.sleep(waits[soonest])
            if text := ask(soonest):
                return text
        raise LLMBusyError("Every model has reached its usage limit")

    # Groq retires models often. Use whatever it offers now.
    try:
        offered = [m.id for m in client.models.list().data if m.id not in problems and not NOT_FOR_CHAT.search(m.id)]
    except GroqError:
        offered = []
    for name in offered[:3]:
        if text := ask(name):
            return text
    raise LLMError(f"No Groq model answered: {problems}")


def _call_anthropic(history: list[dict], model: str | None, system: str, max_tokens: int) -> str:
    import anthropic

    if not settings.anthropic_api_key:
        raise LLMError(
            "ANTHROPIC_API_KEY is not configured. Create one at "
            "https://console.anthropic.com/settings/keys (requires billing)"
        )

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    try:
        response = client.messages.create(
            model=model or settings.memora_model,
            max_tokens=max_tokens,
            system=system,
            messages=history,
        )
    except anthropic.APIError as exc:
        logger.exception("Anthropic API call failed")
        raise LLMError(str(exc)) from exc

    text_blocks = [block.text for block in response.content if block.type == "text"]
    if not text_blocks:
        raise LLMError("LLM returned no text content")
    return "".join(text_blocks)


def call_llm(
    history: list[dict], model: str | None = None, system: str = "", max_tokens: int = 1024, effort: str | None = None,
    tool: dict | None = None,
) -> str:
    """
    history: list of {"role": "user"|"assistant", "content": str}, oldest first.
    system: the system prompt.
            Memory extraction passes its own extraction-specific prompt.
    effort: how long the model may think first, "low", "medium" or "high". Groq only.
    tool: a function the model may call instead of answering. The call is returned as JSON text. Groq only.
    Returns the assistant's reply text.
    Raises LLMError on failure - callers turn this into an HTTP 502 (chat)
    or log-and-skip (extraction - see app/memory_extraction.py).
    """
    if settings.llm_provider == "groq":
        return _call_groq(history, model, system, max_tokens, effort, tool)
    elif settings.llm_provider == "anthropic":
        return _call_anthropic(history, model, system, max_tokens)
    else:
        raise LLMError(f"Unknown LLM_PROVIDER: {settings.llm_provider!r} (use 'groq' or 'anthropic')")
