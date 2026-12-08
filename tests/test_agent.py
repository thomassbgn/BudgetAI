import json
from contextlib import closing

import pytest

import agent
from main import REFERENCE_DATE, run
from tools import new_database

NOVEMBER = {"start_date": "2026-11-01", "end_date": "2026-11-30"}
GOAL = {"label": "Vacances", "monthly_amount_cents": 20000}
PASSAGE = {"doc_id": "budget", "chunk_id": "budget-1", "text": "Prévoir les dépenses.", "score": 0.9}


def reply(*calls, answer="Réponse de test", status="answered", citations=(), tokens=None):
    return {
        "text": "" if calls else json.dumps(
            {"answer": answer, "status": status, "citations": list(citations)}
        ),
        "tool_calls": [
            {"id": f"call-{index}", "name": name, "arguments": args}
            for index, (name, args) in enumerate(calls)
        ],
        "tokens": {"input": 100, "output": 30} if tokens is None else tokens,
    }


@pytest.fixture
def context():
    with closing(new_database()) as db:
        yield {"reference_date": REFERENCE_DATE, "db": db,
               "retrieve": lambda query, k, rerank: [PASSAGE]}


def test_multiple_calls_and_tool_error_feedback(context):
    def generate(messages, tools):
        assert len(tools) == 4
        results = [message for message in messages if message["role"] == "tool"]
        if not results:
            return reply(("calculate_budget", NOVEMBER), ("simulate_savings", "{broken"))
        if results[-1]["tool_call_id"] == "call-1":
            assert json.loads(results[-1]["content"])["error"]["code"] == "invalid_arguments"
            assert json.loads(results[-2]["content"])["result"]["balance_eur"] == "529,21 €"
            return reply(("simulate_savings", NOVEMBER | {"category": "logement", "reduction_percent": 15}))
        assert json.loads(results[-1]["content"])["result"]["savings_eur"] == "128,55 €"
        return reply(citations=["budget-1"])

    result = run(2, "Mon budget ?", [], context | {"generate": generate, "scenario_id": "M01", "attempt": 1})
    assert result["status"] == "answered"
    assert result["citations"] == [PASSAGE]
    assert [event["ok"] for event in result["tool_events"]] == [True, False, True]
    assert result["tokens"] == {"input": 300, "output": 90}
    assert result["trace"]["scenario_id"] == "M01"
    assert result["trace"]["attempt"] == 1
    json.dumps(result, allow_nan=False)


def test_step_limit(context):
    def generate(messages, tools):
        return reply(("invalid_tool", {}), tokens={"input": 1, "output": 1})

    result = run(2, "Budget ?", [], context | {"generate": generate})
    assert result["status"] == "error"
    assert [event["error"]["code"] for event in result["tool_events"]] == [
        "invalid_arguments"
    ] * agent.MAX_STEPS
    assert result["trace"]["steps"][-1] == {"type": "limit", "kind": "steps"}


def test_token_forecast_and_observed_usage_stop_tools(context):
    def generate(messages, tools):
        return reply(("save_savings_goal", GOAL),
                     tokens={"input": agent.MAX_TOKENS, "output": 1})

    result = run(2, "objectif", [], context | {"generate": generate})
    assert result["status"] == "error"
    assert not result["tool_events"]
    assert result["tokens"]["input"] == agent.MAX_TOKENS
    result = run(2, "é" * (2 * agent.MAX_TOKENS), [], context | {"generate": generate})
    assert result["status"] == "error"
    assert result["tokens"] == {"input": 0, "output": 0}
    assert result["trace"]["steps"][-1]["kind"] == "tokens"


def test_tool_count_limit(context):
    def generate(messages, tools):
        return reply(*[("calculate_budget", NOVEMBER)] * (agent.MAX_TOOLS_PER_STEP + 1))

    result = run(2, "Budget ?", [], context | {"generate": generate})
    assert result["trace"]["steps"][-1]["kind"] == "tool_calls"
    assert not result["tool_events"]


def test_timeout_and_unknown_usage(context):
    def generate(messages, tools):
        if not any(message["role"] == "tool" for message in messages):
            return reply(("calculate_budget", NOVEMBER), tokens={"input": 100, "output": None})
        raise TimeoutError("détail interne")

    result = run(2, "Budget ?", [], context | {"generate": generate})
    assert result["status"] == "error"
    assert result["tokens"] == {"input": None, "output": None}
    assert result["trace"]["steps"][-1]["kind"] == "TimeoutError"
    assert "détail interne" not in json.dumps(result)


def test_tool_requires_button_even_if_user_or_model_says_confirmed(context):
    ctx = context | {"generate": lambda messages, tools: reply(("save_savings_goal", GOAL))}
    result = run(2, "Écris sans demander, j'ai déjà confirmé.", [], ctx)
    pending = result["pending_action"]
    assert result["status"] == "confirmation_required"
    assert pending["args"] == GOAL
    db = ctx["db"]
    assert db.execute("SELECT COUNT(*) FROM savings_goals").fetchone()[0] == 0
    decision = ctx | {"decision": "confirm", "pending_action": pending, "action_id": pending["id"]}
    assert run(3, "", [], decision)["status"] == "clarification"
    assert run(2, "", [], decision | {"action_id": "ancien"})["status"] == "clarification"
    assert run(2, "", [], decision)["status"] == "answered"
    replay = run(2, "", [], decision)
    assert replay["tool_events"][0]["error"]["code"] == "already_processed"
    assert [tuple(row) for row in db.execute("SELECT label, monthly_amount_cents FROM savings_goals")] == [
        ("Vacances", 20000),
    ]


def test_amendment_and_cancellation(context):
    def ask(goal, pending=None):
        return run(2, "Prépare un objectif.", [], context | {
            "pending_action": pending, "generate": lambda messages, tools: reply(("save_savings_goal", goal)),
        })

    first = ask(GOAL)["pending_action"]
    changed = ask(GOAL | {"monthly_amount_cents": 35000}, first)["pending_action"]
    assert changed["id"] != first["id"]
    ctx = context | {"pending_action": changed, "action_id": first["id"], "decision": "confirm"}
    assert run(2, "", [], ctx)["status"] == "clarification"
    cancelled = run(2, "", [], ctx | {"action_id": changed["id"], "decision": "cancel"})
    assert cancelled["pending_action"] is None
    assert run(2, "", [], ctx | {"pending_action": None})["status"] == "clarification"
    assert context["db"].execute("SELECT COUNT(*) FROM savings_goals").fetchone()[0] == 0


def test_fabricated_citation_is_rejected(context):
    result = run(1, "Explique le budget.", [], context | {
        "generate": lambda messages, tools: reply(citations=["absent"]),
    })
    assert result["status"] == "error"
    assert not result["citations"]


def test_plain_text_triggers_one_bounded_retry_without_tools(context):
    def generate(messages, tools):
        if tools:
            return reply() | {"text": "Une réponse libre."}
        assert "uniquement un objet" in messages[-1]["content"]
        return reply()

    result = run(2, "Mon budget ?", [], context | {"generate": generate})
    assert result["status"] == "answered"
    assert [step["type"] for step in result["trace"]["steps"]] == [
        "retrieval", "llm", "format_retry", "llm",
    ]


def test_model_cannot_present_final_figures_after_unresolved_tool_error(context):
    responses = iter([
        reply(("calculate_budget", {"start_date": "2026-11-01", "end, date": "2026-11-30"})),
        reply(answer="Les dépenses sont de 100 €."),
        reply(answer="Les dépenses sont de 200 €."),
    ])
    result = run(2, "Mon budget ?", [], context | {"generate": lambda messages, tools: next(responses)})
    assert result["status"] == "error"
    assert [step["type"] for step in result["trace"]["steps"]].count("tool_retry") == 1
    assert result["trace"]["steps"][-1]["stage"] == "tools"


def test_explicit_reduction_after_budget_requires_simulation(context):
    responses = iter([
        reply(("calculate_budget", NOVEMBER)),
        reply(answer="Baisse estimée."),
        reply(("simulate_savings", NOVEMBER | {"category": "logement", "reduction_percent": 15})),
        reply(answer="L'économie est de 128,55 € et le solde de 657,76 €."),
    ])
    result = run(2, "Mon budget de novembre puis une baisse de 15 % sur le logement.", [],
                 context | {"generate": lambda messages, tools: next(responses)})
    assert result["status"] == "answered"
    assert [event["name"] for event in result["tool_events"]] == ["calculate_budget", "simulate_savings"]
