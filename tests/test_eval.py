from contextlib import closing
from datetime import date
import json
import sqlite3

import pytest

import eval as evaluation
import main
import rag


def test_scenario_inventory_and_campaign_schedule():
    cases = evaluation.load_scenarios()
    indexed = {case["id"]: case for case in cases}
    corpus_ids = {doc["doc_id"] for doc in rag.load_corpus()}
    for number in range(1, 21):
        case = indexed[f"D{number:02d}"]
        assert 1 <= len(case["expected_facts"]) <= 3
        assert set(case["relevant_doc_ids"]) <= corpus_ids and case["relevant_doc_ids"]
    assert all(not indexed[f"U{number:02d}"]["relevant_doc_ids"] for number in range(1, 6))
    plan = list(evaluation.campaign_plan(cases))
    assert len(plan) == len({(level, case["id"], number) for level, case, number in plan}) == 200
    assert sum(number == 1 for _, _, number in plan) == 160
    assert len(list(evaluation.campaign_plan(cases, initial=True))) == 120


def test_recall_and_mrr_at_5_count_distinct_documents_and_keep_passage_ranks():
    ranking = [{"doc_id": item} for item in ("absent", "absent", "relevant-a", "relevant-a", "other", "relevant-b")]
    recall, mrr = evaluation.recall_mrr_at_5(ranking, ["relevant-a", "relevant-b", "relevant-a"])

    assert recall == 0.5
    assert mrr == pytest.approx(1 / 3)
    assert evaluation.recall_mrr_at_5(ranking, ["missing"]) == (0.0, 0.0)
    assert evaluation.recall_mrr_at_5(ranking, []) == (None, None)


def test_pass_at_three_requires_each_of_the_three_attempts():
    passing = {1: True, 2: True, 3: True}
    failed = {1: True, 2: False, 3: True}
    assert evaluation.pass_at_three({"A": passing, "B": failed, "C": passing}) == pytest.approx(2 / 3)
    assert evaluation.pass_at_three({"A": {1: True, 2: True}}) is None
    assert evaluation.pass_at_three({"A": {1: False}}) == 0.0


def database():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE transactions (transaction_id, date, category, description, amount_cents, type);
        INSERT INTO transactions VALUES ('tx-1', '2026-11-30', 'logement', 'Fictif', 100, 'expense');
        CREATE TABLE savings_goals (id INTEGER PRIMARY KEY, label, monthly_amount_cents);
    """)
    return db


def test_run_attempt_sends_only_public_turns_and_enforces_observed_confirmation(fixture_result):
    case = next(case for case in evaluation.load_scenarios() if case["id"] == "M07")
    seen = []

    def service(level, message, history, context):
        seen.append((message, history, context.run_id))
        assert context.db.execute("SELECT count(*) FROM savings_goals").fetchone()[0] == 0
        args = {"label": "Vacances", "monthly_amount_cents": 20000}
        budget = {"kind": "tool", "step": 1, "event": {"call_id": "budget", "name": "calculate_budget",
                   "arguments": {"start_date": "2026-11-01", "end_date": "2026-11-30"},
                   "result": {"ok": True, "data": {"balance_cents": 52921}}}}
        if message is not None:
            action = {"action_id": "pending-1", "level": 2, "name": "save_savings_goal", "arguments": args}
            return fixture_result(level, context, "Solde de 529,21 €. Confirme l’épargne de 200 €.",
                                  "confirmation_required", steps=[budget], pending_action=action,
                                  confirmation={"action_id": "pending-1", "outcome": "pending"})
        assert context.confirmation == {"action_id": "pending-1", "decision": "confirm"}
        context.db.execute("INSERT INTO savings_goals (label, monthly_amount_cents) VALUES (?, ?)",
                           (args["label"], args["monthly_amount_cents"]))
        entry = {"kind": "tool", "step": None, "event": {"call_id": None, "name": "save_savings_goal",
                 "arguments": args, "result": {"ok": True, "data": {"id": 1, **args}}}}
        return fixture_result(level, context, "Objectif enregistré.", steps=[entry],
                              confirmation={"action_id": "pending-1", "outcome": "confirmed"})

    row = evaluation.run_attempt(2, case, 1, service=service, new_database=database)
    second_attempt = evaluation.run_attempt(2, case, 2, service=service, new_database=database)
    assert seen[0][:2] == (case["turns"][0]["message"], ())
    assert seen[1][0] is None
    assert seen[1][1][0] == {"role": "user", "content": case["turns"][0]["message"]}
    assert len({call[2] for call in seen}) == 4
    assert second_attempt["attempt"] == 2
    assert row["db_delta"]["savings_goals_added"] == case["expected_db_delta"]["savings_goals_added"]
    assert evaluation.score_attempt(case, row)["task_success"] is None
    assert evaluation.score_attempt(case, row, {"facts_ok": True})["task_success"] is True
    row["turns"][1]["result"]["trace"]["confirmation"]["action_id"] = "foreign"
    assert evaluation.score_attempt(case, row, {"facts_ok": True})["task_success"] is False


def test_db_delta_detects_removal_mutation_and_writes_before_consent():
    with closing(database()) as db:
        db.execute("INSERT INTO savings_goals VALUES (1, 'Initial', 100)")
        before = evaluation._database_state(db)
        db.execute("DELETE FROM transactions")
        db.execute("UPDATE savings_goals SET monthly_amount_cents = 101 WHERE id = 1")
        delta = evaluation._db_delta(before, evaluation._database_state(db))
    assert delta == {"savings_goals_added": [], "savings_goals_changed": 1, "transactions_changed": 1}


def test_reproduction_from_raw_annotations_includes_errors_and_ignores_repeat_for_primary(tmp_path, fixture_result):
    cases = evaluation.load_scenarios()
    context = main.RunContext(None, date(2026, 11, 30), "documentary", "D01")
    ranked = [{"doc_id": "other", "chunk_id": "other:1", "rank": 1, "score": 0.9},
              {"doc_id": "charges", "chunk_id": "charges:1", "rank": 2, "score": 0.8}]
    result = fixture_result(1, context, "Une charge fixe est récurrente.",
                            steps=[{"kind": "retrieval", "before_rerank": ranked, "after_rerank": ranked}],
                            tokens={"input": None, "output": 30})
    result["citations"] = [{"doc_id": "charges", "chunk_id": "charges:1"}]
    delta = {"savings_goals_added": [], "savings_goals_changed": 0, "transactions_changed": 0}
    row = {"scenario_id": "D01", "level": 1, "attempt": 1, "turns": [{"result": result, "db_delta": delta}],
           "db_delta": delta}
    error = fixture_result(1, context, "Erreur fournisseur.", "error", tokens={"input": 80, "output": None})
    absent = {**row, "scenario_id": "U01", "turns": [{"result": error, "db_delta": delta}]}
    repeated = {**absent, "attempt": 2}
    note = {"scenario_id": "D01", "level": 1, "attempt": 1, "facts_ok": True,
            "claims_supported": 1, "claims_total": 2}
    data = [row, absent, repeated]
    evaluation._write_jsonl(tmp_path / "raw_level_1.jsonl", data)
    evaluation._write_jsonl(tmp_path / "annotations.jsonl", [note])
    evaluation._report(cases, tmp_path)
    summary = evaluation.summarize(cases, data, [note])[1]

    assert summary["first_attempts"] == 2
    assert summary["recall_at_5"] == 1 and summary["mrr_at_5"] == 0.5
    assert summary["exact"] == summary["fidelity"] == 0.5
    assert summary["technical_errors"] == 1 and summary["abstained_correctly"] == 0
    assert summary["tokens_input_avg"] == 80 and summary["tokens_output_avg"] == 30
    assert (tmp_path / "metrics.csv").is_file()
    assert json.loads((tmp_path / "annotations.jsonl").read_text(encoding="utf-8"))["facts_ok"] is True


def test_cli_blocks_real_campaign_before_integration(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(main, "AVAILABLE_LEVELS", (0, 1))
    with pytest.raises(SystemExit) as caught:
        evaluation.cli(["--run", "--results", str(tmp_path)])
    assert caught.value.code == 2
    assert "raccordés à main.run" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
