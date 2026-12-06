from dataclasses import replace
from inspect import signature
import json
from pathlib import Path

import pytest

from main import (
    CONTRACT_VERSION,
    Execute,
    Generate,
    Generation,
    JsonObject,
    LLMError,
    LLMTraceStep,
    MAX_AGENT_STEPS,
    MAX_AGENT_TOKENS,
    MAX_OUTPUT_TOKENS,
    MAX_TOOL_CALLS_PER_STEP,
    Message,
    PendingAction,
    RankedChunk,
    Retrieve,
    Run,
    RunResult,
    ToolContext,
    ToolSchema,
    Trace,
    estimate_input_tokens,
    run,
)


@pytest.fixture
def budget_tool() -> ToolSchema:
    return {"type": "function", "function": {"name": "calculate_budget", "description": "Lire le budget.",
            "parameters": {"type": "object", "properties": {"start_date": {"type": "string"},
                           "end_date": {"type": "string"}}, "required": ["start_date", "end_date"],
                           "additionalProperties": False}}}


def test_call_signatures_match(scripted_generate, mock_retrieve, scripted_execute, scripted_run):
    for implemented, protocol in (
        (run, Run),
        (scripted_run(), Run),
        (scripted_generate(), Generate),
        (mock_retrieve, Retrieve),
        (scripted_execute(), Execute),
    ):
        expected = list(signature(protocol.__call__).parameters.values())[1:]
        assert list(signature(implemented).parameters.values()) == expected
        assert signature(implemented).return_annotation == signature(protocol.__call__).return_annotation


def test_llm_text_only_and_timeout(scripted_generate):
    reply: Generation = {"text": "Une charge fixe est récurrente.", "tool_calls": [],
                         "tokens": {"input": 21, "output": None}, "finish_reason": "stop"}
    generate: Generate = scripted_generate(reply, LLMError("timeout", "Délai du modèle dépassé."))
    messages: list[Message] = [{"role": "user", "content": "Qu’est-ce qu’une charge fixe ?"}]

    assert generate(messages) == reply
    with pytest.raises(LLMError) as error:
        generate(messages)
    assert error.value.code == "timeout"
    assert error.value.tokens is None


def test_json_tool_result_can_be_passed_back_to_llm(contract_context, budget_tool, scripted_generate, scripted_execute):
    assert contract_context.db is not None
    arguments: JsonObject = {"start_date": "2026-11-01", "end_date": "2026-11-30"}
    generate: Generate = scripted_generate(
        {"text": "", "tool_calls": [{"id": "call-1", "name": "calculate_budget", "arguments": arguments}],
         "tokens": {"input": 203, "output": 420}, "finish_reason": "tool_calls"},
        {"text": "Le solde est de 123,45 €.", "tool_calls": [],
         "tokens": {"input": 270, "output": 307}, "finish_reason": "stop"},
    )
    execute: Execute = scripted_execute({"ok": True, "data": {
        "income_cents": 100000, "expense_cents": 87655, "balance_cents": 12345,
        "expenses_by_category_cents": {"logement": 87655}, "max_expense_categories": ["logement"],
    }}, {"ok": False, "error": {"code": "invalid_arguments", "message": "Période invalide."}})
    context = ToolContext(contract_context.db, contract_context.reference_date)
    messages: list[Message] = [{"role": "user", "content": "Calcule mon budget de novembre."}]

    generation = generate(messages, [budget_tool])
    call = generation["tool_calls"][0]
    result = execute(call["name"], call["arguments"], context)
    messages.extend([
        {"role": "assistant", "content": None, "tool_calls": [call]},
        {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)},
    ])

    assert generation["finish_reason"] == "tool_calls"
    assert result["ok"] and result["data"]["balance_cents"] == 12345
    assert generate(messages, [budget_tool])["text"] == "Le solde est de 123,45 €."
    failure = execute("calculate_budget", {"start_date": "invalide"}, context)
    assert not failure["ok"] and failure["error"]["code"] == "invalid_arguments"


def test_rag_mock_keeps_dense_candidates_and_shows_reranking(mock_retrieve):
    dense = mock_retrieve("Qu’est-ce qu’une charge fixe ?", k=1)
    reranked = mock_retrieve("Qu’est-ce qu’une charge fixe ?", k=1, rerank=True)

    assert dense["before_rerank"] == dense["after_rerank"] == reranked["before_rerank"]
    assert len(dense["passages"]) == len(reranked["passages"]) == 1
    assert dense["passages"][0]["chunk_id"] == "fixture-1"
    assert reranked["passages"][0]["chunk_id"] == "fixture-2"
    assert [chunk["rank"] for chunk in reranked["after_rerank"]] == [1, 2]
    assert reranked["passages"][0]["text"]


@pytest.mark.parametrize("decision, outcome", [("confirm", "confirmed"), ("cancel", "cancelled")])
def test_ui_can_use_same_mock_run_for_pending_and_decision(
    decision, outcome, contract_context, scripted_run, fixture_result,
):
    action: PendingAction = {"action_id": "fixture-action", "level": 2, "name": "save_savings_goal",
                             "arguments": {"label": "Vacances", "monthly_amount_cents": 30000}}
    request = "Prépare un objectif Vacances de 300 € par mois."
    decision_context = replace(contract_context, run_id="fixture-decision", pending_action=action,
                               confirmation={"action_id": action["action_id"], "decision": decision})
    steps = []
    if decision == "confirm":
        steps.append({"kind": "tool", "step": None, "event": {
            "call_id": None, "name": action["name"], "arguments": dict(action["arguments"]),
            "result": {"ok": True, "data": {"id": 1, **action["arguments"]}},
        }})
    run_mock: Run = scripted_run(
        fixture_result(2, contract_context, "Confirmez l’objectif.", "confirmation_required", pending_action=action,
                       confirmation={"action_id": action["action_id"], "outcome": "pending"}),
        fixture_result(2, decision_context, "Décision traitée.", steps=steps,
                       confirmation={"action_id": action["action_id"], "outcome": outcome}),
    )

    pending = run_mock(2, request, [], contract_context)
    completed = run_mock(2, None, [{"role": "user", "content": request}], decision_context)

    assert pending["pending_action"] == action and not pending["tool_events"]
    assert completed["pending_action"] is None
    assert len(completed["tool_events"]) == int(decision == "confirm")
    assert completed["trace"]["confirmation"] == {"action_id": action["action_id"], "outcome": outcome}


def test_trace_jsonl_preserves_unknown_usage_and_contract_shape(contract_context, mock_retrieve, fixture_result, tmp_path):
    ranking = mock_retrieve("Qu’est-ce qu’une charge fixe ?")
    llm_step: LLMTraceStep = {"kind": "llm", "step": 1, "tokens": {"input": 75, "output": None},
                             "estimated_input_tokens": 190, "finish_reason": "stop", "error_code": None}
    result = fixture_result(1, contract_context, "Une charge fixe est récurrente.", steps=[
        {"kind": "retrieval", "before_rerank": ranking["before_rerank"], "after_rerank": ranking["after_rerank"]},
        llm_step,
    ], tokens=llm_step["tokens"])
    path = tmp_path / "traces.jsonl"
    path.write_text(json.dumps(result["trace"], ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    record, = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines())

    assert set(result) == RunResult.__required_keys__
    assert set(record) == Trace.__required_keys__
    assert record["version"] == CONTRACT_VERSION == 1
    for field in ("tokens", "latency_ms", "status"):
        assert record[field] == result[field]
    assert record["steps"][1]["tokens"]["output"] is None
    assert set(record["steps"][0]["before_rerank"][0]) == RankedChunk.__required_keys__


def test_documented_trace_is_valid_jsonl():
    contract = Path(__file__).resolve().parents[1] / "CONTRACTS.md"
    sample = contract.read_text(encoding="utf-8").split("```jsonl\n", 1)[1].split("```", 1)[0]
    record, = (json.loads(line) for line in sample.splitlines())

    assert set(record) == Trace.__required_keys__
    assert record["version"] == CONTRACT_VERSION


def test_estimation_includes_messages_and_tool_schema(budget_tool):
    messages: list[Message] = [{"role": "user", "content": "Dépenses de novembre ?"}]
    assert estimate_input_tokens([]) < estimate_input_tokens(messages)
    assert estimate_input_tokens(messages) < estimate_input_tokens(messages, [budget_tool])
    assert estimate_input_tokens(messages, [budget_tool]) + MAX_OUTPUT_TOKENS < MAX_AGENT_TOKENS
    assert (MAX_AGENT_STEPS, MAX_TOOL_CALLS_PER_STEP, MAX_OUTPUT_TOKENS, MAX_AGENT_TOKENS) == (6, 4, 1024, 12000)
