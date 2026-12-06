import csv
from uuid import uuid4

import pytest

from tools import CSV_PATH, TOOL_SCHEMAS, execute, new_database

NOVEMBER = {"start_date": "2026-11-01", "end_date": "2026-11-30"}


@pytest.fixture
def db():
    connection = new_database()
    yield connection
    connection.close()


def test_csv_and_monthly_budget(db):
    with CSV_PATH.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == len({row["transaction_id"] for row in rows}) == 100
    assert db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 100
    assert len(TOOL_SCHEMAS) == 4
    # Totaux contrôlés à partir du CSV, avant le calcul des outils.
    months = {
        "09": (30, 225000, 180679, 44321, 33),
        "10": (31, 225000, 198424, 26576, 33),
        "11": (30, 237500, 184579, 52921, 34),
    }
    for month, (end, income, expenses, balance, count) in months.items():
        period = {"start_date": f"2026-{month}-01", "end_date": f"2026-{month}-{end}"}
        result = execute("calculate_budget", period, {"db": db})["result"]
        monthly = [r for r in rows if r["date"][5:7] == month]
        assert sum(int(r["amount_cents"]) for r in monthly if r["type"] == "income") == income
        assert sum(int(r["amount_cents"]) for r in monthly if r["type"] == "expense") == expenses
        assert (result["income_cents"], result["expenses_cents"], result["balance_cents"]) == (
            income, expenses, balance,
        )
        assert sum(result["expenses_by_category_cents"].values()) == expenses
        assert (result["transaction_count"], result["top_category"]) == (count, "logement")


def test_filters_and_inclusive_bounds(db):
    result = execute("get_transactions", NOVEMBER | {"category": "revenus", "type": "income"}, {"db": db})
    assert [row["date"] for row in result["result"]["transactions"]] == ["2026-11-01", "2026-11-19"]
    last = execute("get_transactions", {"start_date": "2026-11-29", "end_date": "2026-11-29"}, {"db": db})
    assert [row["transaction_id"] for row in last["result"]["transactions"]] == ["T100"]
    food = execute("calculate_budget", NOVEMBER | {"category": "alimentation"}, {"db": db})
    assert food["result"]["expenses_cents"] == 41363
    assert food["result"]["income_cents"] == 0
    assert food["result"]["savings_rate_percent"] is None
    november = execute("calculate_budget", NOVEMBER, {"db": db})["result"]
    assert november["savings_rate_percent"] == 22.28
    assert november["expense_pair_share_percent"]["logement+transport"] == 54.54


def test_simulations_are_read_only_and_round_half_up(db):
    original_changes = db.total_changes
    for percent, savings, projected in [(0, 0, 52921), (10, 1751, 54672), (25, 4377, 57298),
                                         (100, 17507, 70428)]:
        args = NOVEMBER | {"category": "loisirs", "reduction_percent": percent}
        result = execute("simulate_savings", args, {"db": db})["result"]
        assert (result["savings_cents"], result["projected_balance_cents"]) == (savings, projected)
    args = NOVEMBER | {"category": "logement", "reduction_percent": 0.5}
    assert execute("simulate_savings", args, {"db": db})["result"]["savings_cents"] == 429
    assert db.total_changes == original_changes


def test_empty_period_and_ties(db):
    empty = {"start_date": "2026-12-01", "end_date": "2026-12-31"}
    assert execute("get_transactions", empty, {"db": db})["result"] == {"transactions": []}
    result = execute("calculate_budget", empty, {"db": db})["result"]
    assert (result["balance_cents"], result["top_category"], result["top_categories"]) == (0, None, [])
    for category in ("transport", "sante"):
        db.execute("INSERT INTO transactions VALUES (?, ?, ?, ?, ?, ?)",
                   (category, "2026-12-01", category, "Test", 100, "expense"))
    result = execute("calculate_budget", empty, {"db": db})["result"]
    assert (result["top_category"], result["top_categories"]) == ("sante", ["sante", "transport"])


@pytest.mark.parametrize(("name", "args"), [
    ("unknown", {}),
    ("get_transactions", {}),
    ("get_transactions", NOVEMBER | {"type": "credit"}),
    ("get_transactions", NOVEMBER | {"start_date": "2026-11-31"}),
    ("get_transactions", NOVEMBER | {"end_date": "2026-1-30"}),
    ("get_transactions", NOVEMBER | {"start_date": "2026-12-01"}),
    ("calculate_budget", NOVEMBER | {"category": "' OR 1=1 --"}),
    ("calculate_budget", NOVEMBER | {"category": None}),
    ("calculate_budget", NOVEMBER | {"unexpected": True}),
    ("simulate_savings", NOVEMBER | {"category": "loisirs", "reduction_percent": 101}),
    ("simulate_savings", NOVEMBER | {"category": "loisirs", "reduction_percent": True}),
    ("simulate_savings", NOVEMBER | {"category": "loisirs", "reduction_percent": float("nan")}),
    ("save_savings_goal", {"label": "Vacances", "monthly_amount_cents": -1}),
    ("save_savings_goal", {"label": "Vacances", "monthly_amount_cents": 2**63}),
    ("save_savings_goal", {"label": "Vacances", "monthly_amount_cents": 10.0}),
    ("save_savings_goal", {"label": "  ", "monthly_amount_cents": 100}),
])
def test_invalid_arguments(db, name, args):
    assert execute(name, args, {"db": db})["error"]["code"] == "invalid_arguments"


def test_save_requires_exact_confirmation_and_is_idempotent(db):
    name = "save_savings_goal"
    args = {"label": "Objectif d'été", "monthly_amount_cents": 30000}
    assert execute(name, args, {"db": db})["error"]["code"] == "confirmation_required"
    action = {"id": str(uuid4()), "name": name, "args": args}
    context = {"db": db, "confirmed_action": action}
    assert execute(name, args | {"monthly_amount_cents": 35000}, context)["error"]["code"] == "confirmation_required"
    assert db.execute("SELECT COUNT(*) FROM savings_goals").fetchone()[0] == 0
    assert execute(name, args, context)["ok"]
    assert execute(name, args, context)["error"]["code"] == "already_processed"
    assert db.execute("SELECT COUNT(*) FROM savings_goals").fetchone()[0] == 1


def test_database_errors_are_structured(db, tmp_path):
    assert execute("calculate_budget", NOVEMBER, {})["error"]["code"] == "database_unavailable"
    db.close()
    assert execute("calculate_budget", NOVEMBER, {"db": db})["error"]["code"] == "database_error"
    first = new_database(tmp_path / "test.sqlite")
    try:
        first.execute("DELETE FROM transactions")
        first.commit()
        second = new_database()
        try:
            assert second.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 100
        finally:
            second.close()
    finally:
        first.close()
