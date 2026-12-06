"""Client Ollama compatible avec les appels d'outils du contrat A2."""

from collections.abc import Sequence
from functools import lru_cache
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from dotenv import load_dotenv
from openai import APIError, APITimeoutError, OpenAI

from main import (
    Generation, LLMError, LLM_BASE_URL, LLM_MODEL, LLM_TEMPERATURE,
    LLM_TIMEOUT_SECONDS, MAX_OUTPUT_TOKENS, Message, TokenUsage, ToolCall, ToolSchema,
)


THINK_BLOCK = re.compile(r"<think\b[^>]*>[^<]*(?:<(?!/?think\b)[^<]*)*</think\s*>", re.IGNORECASE)
THINK_MARKER = re.compile(r"</?think\b", re.IGNORECASE)


@lru_cache(maxsize=1)
def _client(base_url: str, api_key: str) -> OpenAI:
    return OpenAI(base_url=base_url, api_key=api_key, timeout=LLM_TIMEOUT_SECONDS, max_retries=0)


def _settings() -> tuple[str, str, str]:
    load_dotenv(Path(__file__).with_name(".env"), override=False)
    base_url = os.getenv("LLM_BASE_URL", "").strip() or LLM_BASE_URL
    model = os.getenv("LLM_MODEL", "").strip() or LLM_MODEL
    api_key = os.getenv("LLM_API_KEY", "").strip()
    try:
        endpoint = urlsplit(base_url)
        if endpoint.scheme not in {"http", "https"} or not endpoint.hostname:
            raise ValueError
    except ValueError:
        raise LLMError("configuration", "L’URL du fournisseur LLM est invalide.") from None
    if not api_key:
        if endpoint.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise LLMError("configuration", "La clé du fournisseur LLM est manquante.")
        api_key = "ollama"
    return base_url, model, api_key


def _provider_message(message: Message) -> dict:
    if message["role"] != "assistant" or not message.get("tool_calls"):
        return dict(message)
    calls = [{"id": call["id"], "type": "function", "function": {
        "name": call["name"],
        "arguments": json.dumps(call["arguments"], ensure_ascii=False, allow_nan=False),
    }} for call in message["tool_calls"]]
    return {"role": "assistant", "content": message["content"], "tool_calls": calls}


def _token_count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _generation(response) -> Generation:
    usage: TokenUsage = {
        "input": _token_count(getattr(response.usage, "prompt_tokens", None)),
        "output": _token_count(getattr(response.usage, "completion_tokens", None)),
    }
    try:
        choice, = response.choices
        reason = choice.finish_reason
        if reason not in {"stop", "tool_calls", "length"}:
            raise ValueError
        text = THINK_BLOCK.sub("", choice.message.content or "").strip()
        if THINK_MARKER.search(text):
            raise ValueError
        calls: list[ToolCall] = []
        if reason != "length":
            for call in choice.message.tool_calls or []:
                arguments = json.loads(call.function.arguments)
                if (call.type != "function" or not isinstance(arguments, dict)
                        or not call.id or not call.function.name):
                    raise ValueError
                json.dumps(arguments, allow_nan=False)
                calls.append({"id": call.id, "name": call.function.name, "arguments": arguments})
            if (reason == "tool_calls") != bool(calls) or len({call["id"] for call in calls}) != len(calls):
                raise ValueError
            if reason == "stop" and not text:
                raise ValueError
    except (AttributeError, TypeError, ValueError):
        raise LLMError("invalid_response", "La réponse du modèle est inexploitable.", usage) from None
    return {"text": text, "tool_calls": calls, "tokens": usage, "finish_reason": reason}


def generate(messages: Sequence[Message], tools: Sequence[ToolSchema] | None = None) -> Generation:
    base_url, model, api_key = _settings()
    options = {"tools": list(tools)} if tools else {}
    try:
        provider_messages = [_provider_message(message) for message in messages]
    except (KeyError, TypeError, ValueError):
        raise LLMError("configuration", "Les messages transmis au modèle sont invalides.") from None
    try:
        response = _client(base_url, api_key).chat.completions.create(
            model=model, messages=provider_messages, temperature=LLM_TEMPERATURE,
            max_tokens=MAX_OUTPUT_TOKENS, **options,
        )
    except APITimeoutError:
        raise LLMError("timeout", "Le délai du modèle a été dépassé.") from None
    except APIError:
        raise LLMError("provider_error", "Le fournisseur LLM est indisponible.") from None
    return _generation(response)
