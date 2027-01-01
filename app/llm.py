"""
Thin LLM client wrapper.

A single call_llm() function that takes message history and returns a
reply. No tools, no agent graph yet - those come in a later stage.
Keeping this isolated is what lets a future LangGraph agent swap in
without touching the rest of the app.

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
import logging

from app.config import settings

logger = logging.getLogger("memora.llm")

CHAT_SYSTEM_PROMPT = (
    "You are malloc(), a helpful personal career assistant. "
    "Facts the user shared in earlier chats are listed below when there are any. "
    "Use them when they help, and do not claim to remember anything that is not listed. "
    "Match the length of your reply to the message. When the user only shares a fact, acknowledge it in one or two "
    "sentences. Otherwise stay under 200 words unless they ask for detail. Use tables only for comparisons."
)


class LLMError(RuntimeError):
    """Raised when the LLM call fails after retries are exhausted."""


def _clean_llm_response(text: str) -> str:
    """Strips reasoning/thinking tags (e.g. <think>...</think>) from output."""
    import re
    if "<think>" in text:
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    return text.strip()


def _call_groq(history: list[dict], model: str | None, system: str, max_tokens: int) -> str:
    import os
    from groq import Groq, GroqError, RateLimitError, NotFoundError, BadRequestError

    api_key = (settings.groq_api_key or os.environ.get("GROQ_API_KEY", "")).strip()

    if not api_key:
        raise LLMError(
            "GROQ_API_KEY is not configured. Get a free key at "
            "https://console.groq.com/keys and configure it in Render Environment Variables or Settings."
        )

    client = Groq(api_key=api_key)
    messages = [{"role": "system", "content": system}] + history

    # Candidate models to try in order on failure / rate limits / 404s
    primary = model or settings.groq_model or "groq/compound-mini"
    candidate_models = [primary]
    for fallback in [
        "groq/compound-mini",
        "groq/compound",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "llama-3.3-70b-versatile",
        "qwen/qwen3.6-27b",
        "llama-3.1-8b-instant",
        "gemma2-9b-it",
        "mixtral-8x7b-32768",
    ]:
        if fallback not in candidate_models:
            candidate_models.append(fallback)

    last_error = None
    tried_models: set[str] = set()

    def _execute_candidates(models_to_try: list[str]) -> str | None:
        nonlocal last_error
        for cand_model in models_to_try:
            if cand_model in tried_models:
                continue
            tried_models.add(cand_model)
            try:
                response = client.chat.completions.create(
                    model=cand_model,
                    messages=messages,
                    max_tokens=max_tokens,
                )
                content = response.choices[0].message.content
                if content:
                    return _clean_llm_response(content)
            except (RateLimitError, NotFoundError, BadRequestError) as exc:
                logger.warning("Groq API error on model %s: %s. Trying next candidate model...", cand_model, exc)
                last_error = exc
                continue
            except GroqError as exc:
                err_str = str(exc).lower()
                if any(x in err_str for x in ["404", "not_found", "rate limit", "does not exist", "decommissioned", "400"]):
                    logger.warning("Groq API error on model %s (%s). Trying next candidate model...", cand_model, exc)
                    last_error = exc
                    continue
                logger.exception("Groq API call failed on model %s: %s", cand_model, exc)
                last_error = exc
                continue
            except Exception as exc:
                logger.warning("Unexpected error on Groq model %s: %s", cand_model, exc)
                last_error = exc
                continue
        return None

    result = _execute_candidates(candidate_models)
    if result is not None:
        return result

    # Dynamic fallback: query available models from Groq API catalog
    try:
        remote_models = client.models.list()
        dynamic_candidates = []
        for m in remote_models.data:
            m_id = m.id
            if m_id not in tried_models and not any(skip in m_id.lower() for skip in ["whisper", "guard", "orpheus", "safeguard"]):
                dynamic_candidates.append(m_id)
        if dynamic_candidates:
            logger.info("Attempting dynamically discovered Groq models: %s", dynamic_candidates)
            dyn_result = _execute_candidates(dynamic_candidates)
            if dyn_result is not None:
                return dyn_result
    except Exception as fetch_exc:
        logger.warning("Failed to dynamically fetch Groq models list: %s", fetch_exc)

    if last_error:
        raise LLMError(f"All Groq models failed: {last_error}") from last_error
    raise LLMError("LLM returned no text content")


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
    history: list[dict], model: str | None = None, system: str | None = None, max_tokens: int = 1024
) -> str:
    """
    history: list of {"role": "user"|"assistant", "content": str}, oldest first.
    system: optional system prompt override (defaults to the chat persona).
            Memory extraction passes its own extraction-specific prompt.
    Returns the assistant's reply text.
    Raises LLMError on failure - callers turn this into an HTTP 502 (chat)
    or log-and-skip (extraction - see app/memory_extraction.py).
    """
    system = system or CHAT_SYSTEM_PROMPT

    if settings.llm_provider == "groq":
        return _call_groq(history, model, system, max_tokens)
    elif settings.llm_provider == "anthropic":
        return _call_anthropic(history, model, system, max_tokens)
    else:
        raise LLMError(f"Unknown LLM_PROVIDER: {settings.llm_provider!r} (use 'groq' or 'anthropic')")
