"""Transactions fictives et outils budgétaires."""

import csv
import re
import sqlite3
from datetime import date
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from uuid import UUID

CSV_PATH = Path(__file__).with_name("data") / "transactions.csv"
CATEGORIES = (
    "abonnements", "alimentation", "autres", "logement", "loisirs",
    "revenus", "sante", "transport",
)
TYPES = ("income", "expense")
MAX_CENTS = 2**63 - 1

PERIOD = {
    "start_date": {"type": "string", "format": "date", "description": "Début inclus, AAAA-MM-JJ."},
    "end_date": {"type": "string", "format": "date", "description": "Fin incluse, AAAA-MM-JJ."},
}
CATEGORY = {"type": "string", "enum": list(CATEGORIES)}


def _schema(name, description, properties, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object", "properties": properties, "required": required,
                "additionalProperties": False,
            },
        },
    }


TOOL_SCHEMAS = [
    _schema("get_transactions", "Liste les transactions filtrées sans écriture.",
            PERIOD | {"category": CATEGORY, "type": {"type": "string", "enum": list(TYPES)}},
            list(PERIOD)),
    _schema("calculate_budget", "Calcule le budget et la ventilation en centimes, sans écriture.",
            PERIOD | {"category": CATEGORY}, list(PERIOD)),
    _schema("simulate_savings", "Simule une baisse des dépenses et le solde de la période, sans écriture.",
            PERIOD | {"category": CATEGORY, "reduction_percent": {
                "type": "number", "minimum": 0, "maximum": 100,
                "description": "Pourcentage de réduction de la catégorie.",
            }}, [*PERIOD, "category", "reduction_percent"]),
    _schema("save_savings_goal", "Enregistre un objectif d'épargne après confirmation explicite.",
            {"label": {"type": "string", "minLength": 1, "maxLength": 120},
             "monthly_amount_cents": {
                 "type": "integer", "minimum": 1, "maximum": MAX_CENTS,
                 "description": "Montant mensuel en centimes.",
             }}, ["label", "monthly_amount_cents"]),
]
PARAMETERS = {
    schema["function"]["name"]: schema["function"]["parameters"] for schema in TOOL_SCHEMAS
}


def format_euros(amount_cents):
    euros, cents = divmod(abs(amount_cents), 100)
    sign = "-" if amount_cents < 0 else ""
    whole = f"{euros:,}".replace(",", " ")
    return f"{sign}{whole},{cents:02d} €"


def new_database(path=":memory:", *, csv_path=CSV_PATH, check_same_thread=True):
    """Crée les tables et importe le CSV dans une transaction."""
    db = sqlite3.connect(path, check_same_thread=check_same_thread)
    db.row_factory = sqlite3.Row
    try:
        with Path(csv_path).open(encoding="utf-8", newline="") as source, db:
            db.execute("BEGIN")
            db.execute("""
                CREATE TABLE transactions (
                    transaction_id TEXT PRIMARY KEY NOT NULL,
                    date TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
                    type TEXT NOT NULL CHECK(type IN ('income', 'expense'))
                )
            """)
            db.execute("""
                CREATE TABLE savings_goals (
                    id TEXT PRIMARY KEY NOT NULL,
                    label TEXT NOT NULL,
                    monthly_amount_cents INTEGER NOT NULL CHECK(monthly_amount_cents > 0)
                )
            """)
            db.executemany("INSERT INTO transactions VALUES (?, ?, ?, ?, ?, ?)",
                           (_transaction(row) for row in csv.DictReader(source)))
    except Exception:
        db.close()
        raise
    return db


def _transaction(row):
    day, category, kind = row["date"], row["category"], row["type"]
    _date(day)
    amount = int(row["amount_cents"])
    if category not in CATEGORIES or kind not in TYPES or not 1 <= amount <= MAX_CENTS:
        raise ValueError(f"Transaction invalide : {row['transaction_id']}")
    return row["transaction_id"], day, category, row["description"], amount, kind


def _date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Format de date attendu : AAAA-MM-JJ.")
    return date.fromisoformat(value)


def validate_arguments(name, args):
    """Valide les arguments avant une lecture ou une demande de confirmation."""
    if not isinstance(name, str) or name not in PARAMETERS:
        raise ValueError("Outil inconnu.")
    schema = PARAMETERS[name]
    if not isinstance(args, dict) or not all(isinstance(key, str) for key in args):
        raise ValueError("Les arguments doivent être un objet JSON.")
    missing = set(schema["required"]) - args.keys()
    extra = args.keys() - schema["properties"].keys()
    if missing or extra:
        expected = ", ".join(schema["properties"])
        raise ValueError(f"Champs incorrects. Requis : {', '.join(schema['required'])}. Autorisés : {expected}.")
    if name == "save_savings_goal":
        label = args["label"]
        amount = args["monthly_amount_cents"]
        if not isinstance(label, str) or not label.strip() or len(label) > 120:
            raise ValueError("Le libellé doit contenir 1 à 120 caractères.")
        if type(amount) is not int or not 1 <= amount <= MAX_CENTS:
            raise ValueError("Le montant doit être un entier positif en centimes.")
        return dict(args)
    if _date(args["start_date"]) > _date(args["end_date"]):
        raise ValueError("La date de début doit précéder ou égaler la date de fin.")
    if "category" in args and args["category"] not in CATEGORIES:
        raise ValueError("Catégorie inconnue.")
    if "type" in args and args["type"] not in TYPES:
        raise ValueError("Type de transaction inconnu.")
    if name == "simulate_savings":
        percent = args["reduction_percent"]
        if type(percent) not in (int, float) or not 0 <= percent <= 100:
            raise ValueError("La réduction doit être comprise entre 0 et 100 %.")
    return dict(args)


def _transactions(db, args):
    return db.execute("""
        SELECT transaction_id, date, category, description, amount_cents, type
        FROM transactions
        WHERE date BETWEEN ? AND ?
          AND category = COALESCE(?, category)
          AND type = COALESCE(?, type)
        ORDER BY date, transaction_id
    """, (args["start_date"], args["end_date"], args.get("category"), args.get("type")))


def _budget(rows):
    income = 0
    expenses_by_category = {}
    count = 0
    for row in rows:
        count += 1
        if row["type"] == "income":
            income += row["amount_cents"]
        else:
            category = row["category"]
            expenses_by_category[category] = expenses_by_category.get(category, 0) + row["amount_cents"]
    expenses = sum(expenses_by_category.values())
    balance = income - expenses
    biggest = max(expenses_by_category.values(), default=0)
    tied = sorted(category for category, amount in expenses_by_category.items() if amount == biggest)
    pair_shares = {
        f"{first}+{second}": _percent(expenses_by_category[first] + expenses_by_category[second], expenses)
        for first, second in combinations(sorted(expenses_by_category), 2)
    }
    return {
        "income_cents": income, "expenses_cents": expenses, "balance_cents": balance,
        "savings_rate_percent": _percent(balance, income),
        "expense_pair_share_percent": pair_shares,
        "expenses_by_category_cents": expenses_by_category, "top_category": next(iter(tied), None),
        "top_categories": tied, "transaction_count": count,
    }


def _percent(part, total):
    if not total:
        return None
    rate = int(abs(Fraction(part * 10_000, total)) + Fraction(1, 2)) / 100
    return -rate if part < 0 else rate


def _error(code, message):
    return {"ok": False, "error": {"code": code, "message": message}}


def _save_goal(db, args, context):
    action = context.get("confirmed_action")
    if (not isinstance(action, dict) or action.get("name") != "save_savings_goal"
            or action.get("args") != args):
        return _error("confirmation_required", "Confirmer exactement cet objectif avant de l'enregistrer.")
    action_id = action.get("id")
    try:
        if str(UUID(action_id)) != action_id:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        return _error("invalid_confirmation", "Identifiant de confirmation invalide.")
    with db:
        saved = db.execute("""
            INSERT INTO savings_goals (id, label, monthly_amount_cents) VALUES (?, ?, ?)
            ON CONFLICT(id) DO NOTHING
        """, (action_id, args["label"], args["monthly_amount_cents"]))
        if saved.rowcount == 0:
            return _error("already_processed", "Cette confirmation a déjà été utilisée.")
    return {"ok": True, "result": {"id": action_id, **args}}


def execute(name, args, context):
    """Retourne un résultat JSON ou une erreur structurée."""
    try:
        args = validate_arguments(name, args)
    except ValueError as exc:
        return _error("invalid_arguments", str(exc))
    try:
        db = context.get("db")
        if db is None:
            return _error("database_unavailable", "Base de transactions indisponible.")
        if name == "save_savings_goal":
            return _save_goal(db, args, context)
        if name == "get_transactions":
            result = {"transactions": [dict(row) for row in _transactions(db, args)]}
        elif name == "calculate_budget":
            result = _budget(_transactions(db, args))
        else:
            period = {key: args[key] for key in PERIOD}
            result = _budget(_transactions(db, period))
            category_expenses = result["expenses_by_category_cents"].get(args["category"], 0)
            reduction = category_expenses * Fraction(str(args["reduction_percent"])) / 100
            savings = int(reduction + Fraction(1, 2))
            result |= {
                "category_expenses_cents": category_expenses,
                "savings_cents": savings, "projected_balance_cents": result["balance_cents"] + savings,
            }
    except sqlite3.Error:
        return _error("database_error", "Impossible d'exécuter l'opération SQLite.")
    return {"ok": True, "result": result}
