from contextlib import closing
from datetime import date
import json
import sqlite3

import httpx
from openai import OpenAI
import pytest

import llm
import main


def setup_provider(monkeypatch, response):
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        return response(request) if callable(response) else httpx.Response(200, json=response)

    client = OpenAI(base_url="http://127.0.0.1:11434/v1", api_key="fixture-key", max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(llm, "_client", lambda *args: client)
    monkeypatch.setattr(llm, "_settings", lambda: (main.LLM_BASE_URL, main.LLM_MODEL, "fixture-key"))
    return requests


def completion(message, finish="stop", usage=None):
    return {"id": "fixture", "object": "chat.completion", "created": 0, "model": "fixture",
            "choices": [{"index": 0, "finish_reason": finish, "message": {"role": "assistant", **message}}],
            "usage": usage}


def test_llm_tool_call_round_trip_and_unknown_usage(monkeypatch):
    requests = setup_provider(monkeypatch, completion({"content": "<think>private</think>", "tool_calls": [
        {"id": "call-2", "type": "function", "function": {"name": "calculate_budget", "arguments": '{"month":11}'}},
    ]}, "tool_calls"))
    messages = [
        {"role": "assistant", "content": None,
         "tool_calls": [{"id": "call-1", "name": "calculate_budget", "arguments": {"month": 10}}]},
        {"role": "tool", "tool_call_id": "call-1", "content": '{"ok":true}'},
    ]
    tools = [{"type": "function", "function": {"name": "calculate_budget", "description": "Lire", "parameters": {}}}]

    result = llm.generate(messages, tools)

    assert result == {"text": "", "tokens": {"input": None, "output": None}, "finish_reason": "tool_calls",
                      "tool_calls": [{"id": "call-2", "name": "calculate_budget", "arguments": {"month": 11}}]}
    assert requests[0]["tools"] == tools
    assert json.loads(requests[0]["messages"][0]["tool_calls"][0]["function"]["arguments"]) == {"month": 10}
    assert requests[0]["messages"][1]["tool_call_id"] == "call-1"
    assert requests[0]["max_tokens"] == main.MAX_OUTPUT_TOKENS


@pytest.mark.parametrize("message,finish", [
    ({"content": "texte</think>"}, "stop"),
    ({"content": "<think>texte incomplet"}, "length"),
    ({"content": "", "tool_calls": [{"id": "1", "type": "function",
      "function": {"name": "calculate_budget", "arguments": "[]"}}]}, "tool_calls"),
])
def test_llm_explicit_invalid_reply(monkeypatch, message, finish):
    setup_provider(monkeypatch, completion(message, finish, {"prompt_tokens": 9, "completion_tokens": 5}))
    with pytest.raises(main.LLMError) as caught:
        llm.generate([{"role": "user", "content": "Budget"}])
    assert caught.value.code == "invalid_response"
    assert caught.value.tokens == {"input": 9, "output": 5}


def test_llm_timeout_hides_provider_details(monkeypatch):
    def timeout(request):
        raise httpx.ReadTimeout("sensitive-provider-detail", request=request)

    setup_provider(monkeypatch, timeout)
    with pytest.raises(main.LLMError) as caught:
        llm.generate([{"role": "user", "content": "Budget"}])
    assert caught.value.code == "timeout"
    assert "sensitive-provider-detail" not in str(caught.value)


def test_truncated_tool_arguments_are_not_exposed_as_executable(monkeypatch):
    setup_provider(monkeypatch, completion({"content": "", "tool_calls": [
        {"id": "call-1", "type": "function", "function": {"name": "calculate_budget", "arguments": '{"start'}},
    ]}, "length", {"prompt_tokens": 30, "completion_tokens": 1024}))
    generation = llm.generate([{"role": "user", "content": "Calcule mon budget."}])
    assert generation["finish_reason"] == "length"
    assert generation["tool_calls"] == []
    assert generation["tokens"]["output"] == 1024


def test_run_level_zero_does_not_read_db_or_send_documents(monkeypatch):
    body = json.dumps({"answer": "Liste tes revenus et dépenses.", "status": "answered", "citations": []})
    requests = setup_provider(monkeypatch, completion({"content": "<think>private</think>" + body}, usage={
        "prompt_tokens": 75, "completion_tokens": 25,
    }))
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE fixture_secret (text)")
        db.execute("INSERT INTO fixture_secret VALUES ('unpublished-transaction')")
        db.commit()
        statements = []
        db.set_trace_callback(statements.append)
        context = main.RunContext(db, date(2026, 11, 30), "private-run", "hidden-oracle")
        result = main.run(0, "Comment bâtir un budget ?", [], context)

    assert result["status"] == "answered"
    assert result["citations"] == result["tool_events"] == []
    assert not statements
    assert "tools" not in requests[0]
    assert [message["role"] for message in requests[0]["messages"]] == ["system", "user"]
    payload = json.dumps(requests[0])
    assert all(value not in payload for value in ("unpublished-transaction", "hidden-oracle", "private-run"))
    assert result["trace"]["tokens"] == {"input": 75, "output": 25}
    assert [step["kind"] for step in result["trace"]["steps"]] == ["llm"]
    assert "private</think>" not in json.dumps(result)


def test_run_propagates_unknown_usage_on_llm_failure(monkeypatch, contract_context):
    def fail(messages):
        raise main.LLMError("timeout", "Délai dépassé")

    monkeypatch.setattr(llm, "generate", fail)
    result = main.run(0, "Préparer un budget", [], contract_context)
    assert result["status"] == "error"
    assert result["tokens"] == {"input": None, "output": None}
    assert result["trace"]["steps"][0]["error_code"] == "timeout"


def test_agent_context_replays_a_structured_tool_call_through_the_shared_router(monkeypatch, mock_retrieve):
    import rag
    from tools import new_database

    calls = []
    arguments = {"start_date": "2026-11-01", "end_date": "2026-11-30"}

    def generate(messages, tools):
        assert tools
        calls.append(messages)
        if len(calls) == 1:
            return {"text": "", "tokens": {"input": 100, "output": 20}, "finish_reason": "tool_calls",
                    "tool_calls": [{"id": "budget", "name": "calculate_budget", "arguments": arguments}]}
        assistant = next(message for message in messages if message["role"] == "assistant")
        assert assistant["tool_calls"] == [{"id": "budget", "name": "calculate_budget", "arguments": arguments}]
        tool = next(message for message in messages if message["role"] == "tool")
        assert tool["tool_call_id"] == "budget"
        assert json.loads(tool["content"])["result"]["balance_eur"] == "529,21 €"
        return {"text": '{"answer":"Solde de 529,21 €.","status":"answered","citations":[]}',
                "tokens": {"input": 100, "output": 20}, "finish_reason": "stop", "tool_calls": []}

    monkeypatch.setattr(rag, "retrieve", mock_retrieve)
    monkeypatch.setattr(llm, "generate", generate)
    with closing(new_database()) as db:
        result = main.run(2, "Quel était mon solde en novembre 2026 ?", [],
                          {"db": db, "reference_date": main.REFERENCE_DATE})
    assert len(calls) == 2
    assert result["status"] == "answered"
    assert [event["name"] for event in result["tool_events"]] == ["calculate_budget"]
