import csv
import json
from collections import Counter
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import main
from tools import new_database


def _reply(answer, citations=(), calls=()):
    return {
        "text": json.dumps({"answer": answer, "status": "answered", "citations": list(citations)}),
        "tool_calls": [
            {"id": f"call-{index}", "name": name, "arguments": arguments}
            for index, (name, arguments) in enumerate(calls)
        ],
        "tokens": {"input": 40, "output": 20},
    }


def test_levels_and_retrieval_contract():
    retrieval_calls = []
    model_calls = []
    passage = {"doc_id": "d", "chunk_id": "d-1", "text": "Passage documentaire.", "score": 0.8}

    class RankedPassages(list):
        candidates_before = [{"doc_id": "x", "chunk_id": "x-1", "text": "Autre passage.", "score": 0.5},
                             passage]

    def retrieve(query, k, rerank):
        retrieval_calls.append((query, k, rerank))
        return RankedPassages([passage])

    def generate(messages, tools):
        model_calls.append((messages, tools))
        citations = ["d-1"] if any(passage["text"] in turn["content"] for turn in messages) else []
        return _reply("Réponse", citations)

    context = {"retrieve": retrieve, "generate": generate}
    results = [main.run(level, "Question", [], context) for level in range(4)]
    assert retrieval_calls == [("Question", 5, False), ("Question", 5, False), ("Question", 5, True)]
    assert all(result["status"] == "answered" for result in results)
    assert not results[0]["citations"]
    assert all(result["citations"] == [passage] for result in results[1:])
    assert len(model_calls[0][0]) == 2
    assert all(passage["text"] not in messages[0]["content"] for messages, _ in model_calls)
    assert model_calls[0][1] is model_calls[1][1] is None
    assert model_calls[2][1] is model_calls[3][1]
    assert results[3]["trace"]["steps"][0] == {
        "type": "retrieval", "rerank": True, "before": RankedPassages.candidates_before, "after": [passage],
    }


def test_scenario_files_have_business_oracles():
    source = Path(__file__).resolve().parents[1] / "tests.jsonl"
    cases = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
    ids = {case["id"] for case in cases}
    assert len(ids) == len(cases)
    owned = {f"M{index:02}" for index in range(1, 11)} | {f"A{index:02}" for index in range(1, 6)}
    assert owned <= ids
    for case in cases:
        if case["id"] not in owned:
            continue
        assert case["reference_date"] == "2026-11-30"
        assert case["expected_db_delta"]["transactions_changed"] == 0
        assert len(case["expected_status_by_level"]["2"]) == len(case["turns"])
        assert case["expected_status_by_level"]["2"] == case["expected_status_by_level"]["3"]

    scenarios = {case["id"]: case["expected_numeric_values"] for case in cases}
    totals = Counter()
    with (source.parent / "data" / "transactions.csv").open(encoding="utf-8", newline="") as transactions:
        for row in csv.DictReader(transactions):
            year_month = row["date"][:7]
            totals[year_month, row["type"]] += int(row["amount_cents"])
            totals[year_month, row["category"]] += int(row["amount_cents"])

    oct_month, nov = "2026-10", "2026-11"
    income, expenses = totals[nov, "income"], totals[nov, "expense"]
    balance = income - expenses
    housing, transport = totals[nov, "logement"], totals[nov, "transport"]
    food_oct, food_nov = totals[oct_month, "alimentation"], totals[nov, "alimentation"]
    subscriptions = totals[nov, "abonnements"]

    def rounded(amount, scale="1"):
        return amount.quantize(Decimal(scale), rounding=ROUND_HALF_UP)

    housing_savings = int(rounded(housing * Decimal("0.15")))
    assert scenarios["M01"] == {
        "expenses_cents": expenses, "top_category_expenses_cents": housing,
        "savings_cents": housing_savings, "projected_balance_cents": balance + housing_savings,
    }
    assert scenarios["M02"] == {
        "october_expenses_cents": food_oct, "november_expenses_cents": food_nov,
        "november_minus_october_cents": food_nov - food_oct,
    }
    assert scenarios["M03"] == {
        "income_cents": income, "expenses_cents": expenses, "balance_cents": balance,
        "savings_rate_percent": float(rounded(Decimal(balance * 100) / income, "0.01")),
    }
    assert scenarios["M04"] == {
        "total_expenses_cents": expenses, "housing_cents": housing,
        "transport_cents": transport, "combined_cents": housing + transport,
        "share_percent": float(rounded(Decimal((housing + transport) * 100) / expenses, "0.01")),
    }
    for percent in (10, 25):
        saving = int(rounded(Decimal(totals[nov, "loisirs"] * percent) / 100))
        assert scenarios["M05"][f"savings_{percent}_cents"] == saving
        assert scenarios["M05"][f"projected_balance_{percent}_cents"] == balance + saving
    assert scenarios["M06"] == {
        "balance_cents": balance, "proposed_goal_cents": 30000, "remaining_cents": balance - 30000,
    }
    assert {scenarios[identifier]["balance_cents"] for identifier in ("M07", "M08", "M10")} == {balance}
    subscriptions_savings = int(rounded(Decimal(subscriptions) / 2))
    assert scenarios["M09"] == {
        "october_expenses_cents": totals[oct_month, "abonnements"], "november_expenses_cents": subscriptions,
        "savings_cents": subscriptions_savings, "projected_balance_cents": balance + subscriptions_savings,
    }
    expected_goals = {"M07": [{"label": "Vacances", "monthly_amount_cents": 20000}],
                      "M10": [{"label": "Études", "monthly_amount_cents": 35000}]}
    for case in cases:
        if case["id"] in owned:
            assert case["expected_db_delta"]["savings_goals_added"] == expected_goals.get(case["id"], [])


@pytest.mark.parametrize("question, expected_model_calls", [
    ("En novembre 2026, quels sont mes revenus, mes dépenses, mon solde et mon taux d’épargne ?", 1),
    ("Quels sont mes revenus et mes dépenses pour novembre 2026 ?", 3),
])
def test_personal_monthly_totals_use_sqlite_after_documentary_abstention(monkeypatch, question, expected_model_calls):
    import llm
    import rag

    model_calls = []

    def retrieve(query, k=5, rerank=False):
        return {"passages": [], "before_rerank": [], "after_rerank": []}

    def generate(messages, tools=None):
        assert tools is not None
        model_calls.append(messages[-1]["content"])
        if messages[-1]["content"].startswith("Appelle maintenant calculate_budget"):
            return _reply("", calls=[("calculate_budget", {"start_date": "2026-11-01", "end_date": "2026-11-30"})])
        if any(message["role"] == "tool" for message in messages):
            return _reply("Le solde est de 529,21 € et le taux d’épargne de 22,28 %.")
        return {**_reply(""), "text": '{"answer":"Les passages ne contiennent pas ces données.",'
                                      '"status":"abstained","citations":[]}'}

    monkeypatch.setattr(rag, "retrieve", retrieve)
    monkeypatch.setattr(llm, "generate", generate)
    db = new_database()
    try:
        result = main.run(2, question, [], main.RunContext(db=db, reference_date=date(2026, 11, 30),
                                                           run_id="budget-retry"))
    finally:
        db.close()

    assert result["status"] == "answered"
    assert len(model_calls) == expected_model_calls
    event, = result["tool_events"]
    assert event["name"] == "calculate_budget"
    assert event["result"]["data"]["balance_cents"] == 52921
    assert event["result"]["data"]["savings_rate_percent"] == 22.28


def test_streamlit_chat_confirmation_reset_and_level_isolation(monkeypatch):
    import llm
    import rag

    def retrieve(query, k=5, rerank=False):
        rank = {"doc_id": "budget", "chunk_id": "budget-1", "rank": 1, "score": 0.8}
        return {"passages": [{**rank, "text": "Suivre ses dépenses."}],
                "before_rerank": [rank], "after_rerank": [rank]}

    def generate(messages, tools=None):
        message = messages[-1]["content"]
        if message.startswith("Objectif"):
            amount = int(message.split()[-1])
            return {**_reply("", calls=[("save_savings_goal", {"label": "Vacances", "monthly_amount_cents": amount})]),
                    "finish_reason": "tool_calls"}
        citations = ["budget-1"] if any("budget-1" in turn["content"] for turn in messages) else []
        return {**_reply("Réponse budgétaire simulée", citations), "finish_reason": "stop"}

    run = main.run
    invocations = []

    def service(level, message, history, context):
        invocations.append((level, message, history, context.confirmation))
        return run(level, message, history, context)

    monkeypatch.setattr(rag, "retrieve", retrieve)
    monkeypatch.setattr(llm, "generate", generate)
    monkeypatch.setattr(main, "run", service)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
    assert not app.exception
    assert len(app.selectbox[0].options) == 4
    app.chat_input[0].set_value("Question niveau 0").run()
    assert len(app.chat_message) == 2
    app.selectbox[0].select(2).run()
    assert not app.chat_message
    app.chat_input[0].set_value("Question niveau 2").run()
    assert invocations[-1][2] == []
    assert {"Sources documentaires", "Trace d'exécution"} <= {item.label for item in app.expander}
    assert "Tokens entrée 40 / sortie 20" in app.caption[0].value

    app.chat_input[0].set_value("Objectif 20000").run()
    db = app.session_state["budget_sessions"][2]["db"]
    assert db.execute("SELECT COUNT(*) FROM savings_goals").fetchone()[0] == 0
    app.chat_input[0].set_value("Objectif 35000").run()
    assert any("350,00 €" in item.value for item in app.text)
    next(button for button in app.button if button.label == "Confirmer").click().run()
    assert db.execute("SELECT monthly_amount_cents FROM savings_goals").fetchone()[0] == 35000
    assert not any(button.label == "Confirmer" for button in app.button)

    app.chat_input[0].set_value("Objectif 25000").run()
    next(button for button in app.button if button.label == "Annuler").click().run()
    assert db.execute("SELECT COUNT(*) FROM savings_goals").fetchone()[0] == 1
    app.chat_input[0].set_value("Objectif 15000").run()
    app.selectbox[0].select(3).run()
    assert not app.chat_message
    app.selectbox[0].select(2).run()
    assert not any(button.label == "Confirmer" for button in app.button)
    app.selectbox[0].select(0).run()
    assert len(app.chat_message) == 2
    next(button for button in app.button if button.label == "Réinitialiser la session").click().run()
    assert not app.chat_message
    assert not app.exception
