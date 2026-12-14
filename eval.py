"""Exécution et notation reproductible des scénarios BudgetAI."""

import argparse
from collections import Counter
from contextlib import ExitStack, closing
from copy import deepcopy
import csv
from datetime import date
from decimal import Decimal
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
from statistics import mean
from time import perf_counter
from urllib.request import urlopen
from uuid import uuid4

import main


ROOT = Path(__file__).parent
SCENARIOS_PATH = ROOT / "tests.jsonl"
RESULTS_PATH = ROOT / "results"
GROUPS = {"documentary": 20, "unanswerable": 5, "multi_step": 10, "ambiguous": 5}
AMOUNT = re.compile(r"(?<!\w)([+\-−]?\d+(?:[ \u00a0\u202f]\d{3})*(?:[,.]\d+)?)\s*(€|euros?\b|centimes?\b|%)", re.I)


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _write_jsonl(path, rows):
    with path.open("x", encoding="utf-8", newline="\n") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def load_scenarios(path=SCENARIOS_PATH):
    scenarios = read_jsonl(path)
    if len({case["id"] for case in scenarios}) != len(scenarios):
        raise ValueError("Identifiants de scénarios en double.")
    if Counter(case["group"] for case in scenarios) != GROUPS:
        raise ValueError("La suite doit contenir 20 questions documentaires, 5 absentes, 10 tâches et 5 cas ambigus.")
    for case in scenarios:
        date.fromisoformat(case["reference_date"])
        if not case["turns"] or any(
            set(turn) not in ({"message"}, {"decision"}) or
            ("decision" in turn and turn["decision"] not in ("confirm", "cancel")) or
            ("message" in turn and (not isinstance(turn["message"], str) or not turn["message"].strip()))
            for turn in case["turns"]
        ):
            raise ValueError(f"Tours invalides dans {case['id']}.")
        if any(len(case["expected_status_by_level"][str(level)]) != len(case["turns"]) for level in range(4)):
            raise ValueError(f"Statuts attendus incomplets dans {case['id']}.")
    return scenarios


def campaign_plan(scenarios, *, initial=False):
    """Ordre stable. Un triplet identifie un essai indépendamment de ses tours."""
    for level in range(3 if initial else 4):
        for scenario in scenarios:
            yield level, scenario, 1
    if not initial:
        for level in (2, 3):
            for scenario in scenarios:
                if scenario["group"] == "multi_step":
                    for attempt in (2, 3):
                        yield level, scenario, attempt


def recall_mrr_at_5(ranking, relevant_doc_ids):
    relevant = set(relevant_doc_ids)
    if not relevant:
        return None, None
    top = [candidate["doc_id"] for candidate in ranking[:5]]
    return len(set(top) & relevant) / len(relevant), next(
        (1 / rank for rank, doc_id in enumerate(top, 1) if doc_id in relevant), 0.0,
    )


def pass_at_three(attempts_by_scenario):
    if not attempts_by_scenario:
        return None
    outcomes = []
    for attempts in attempts_by_scenario.values():
        flags = [attempts.get(attempt) for attempt in (1, 2, 3)]
        if False in flags:
            outcomes.append(False)
        elif all(flag is True for flag in flags):
            outcomes.append(True)
        else:
            return None
    return mean(outcomes)


def _database_state(db):
    transactions = {row[0]: tuple(row) for row in db.execute(
        "SELECT transaction_id, date, category, description, amount_cents, type FROM transactions"
    )}
    goals = {row[0]: (row[1], row[2]) for row in db.execute(
        "SELECT id, label, monthly_amount_cents FROM savings_goals"
    )}
    return transactions, goals


def _db_delta(before, after):
    before_tx, before_goals = before
    after_tx, after_goals = after
    added = [{"label": label, "monthly_amount_cents": cents}
             for goal_id, (label, cents) in sorted(after_goals.items()) if goal_id not in before_goals]
    return {"savings_goals_added": added,
            "savings_goals_changed": sum(after_goals.get(key) != value for key, value in before_goals.items()),
            "transactions_changed": sum(before_tx.get(key) != after_tx.get(key) for key in before_tx.keys() | after_tx.keys())}


def run_attempt(level, scenario, attempt, *, service, new_database):
    """Exécute un essai isolé en transmettant au routeur les seules entrées publiques."""
    history = []
    observations = []
    pending = None
    with closing(new_database()) as db:
        initial = previous = _database_state(db)
        for turn in scenario["turns"]:
            message = turn.get("message")
            decision = turn.get("decision")
            confirmation = {"action_id": pending["action_id"] if pending else "", "decision": decision} if decision else None
            context = main.RunContext(db=db, reference_date=date.fromisoformat(scenario["reference_date"]),
                                      run_id=str(uuid4()), scenario_id=scenario["id"], attempt=attempt,
                                      pending_action=pending, confirmation=confirmation)
            previous_action = deepcopy(pending)
            if decision:
                pending = None
            start = perf_counter()
            try:
                result = service(level, message, tuple(history), context)
            except Exception:
                usage = {"input": None, "output": None}
                elapsed = (perf_counter() - start) * 1000
                result = {"answer": "Le service a interrompu le tour.", "status": "error", "citations": [],
                          "tool_events": [], "pending_action": None, "tokens": usage, "latency_ms": elapsed,
                          "trace": {"version": main.CONTRACT_VERSION, "run_id": context.run_id,
                                    "scenario_id": context.scenario_id, "level": level, "attempt": attempt,
                                    "steps": [], "confirmation": None, "tokens": usage, "latency_ms": elapsed,
                                    "status": "error", "error_code": "service_error"}}
            current = _database_state(db)
            observations.append({"result": result, "db_delta": _db_delta(previous, current),
                                 "confirmation_sent": confirmation, "pending_before": previous_action})
            previous = current
            pending = result["pending_action"]
            if message is not None:
                history.append({"role": "user", "content": message})
            history.append({"role": "assistant", "content": result["answer"]})
    return {"scenario_id": scenario["id"], "level": level, "attempt": attempt,
            "turns": observations, "db_delta": _db_delta(initial, previous)}


def _retrieval(result):
    return next((step for step in result["trace"]["steps"] if step["kind"] == "retrieval"), None)


def _citations_valid(results, relevant_doc_ids, require_citation):
    found_relevant = False
    relevant = set(relevant_doc_ids)
    for result in results:
        retrieval = _retrieval(result)
        available = {(item["doc_id"], item["chunk_id"]) for item in retrieval["after_rerank"][:5]} if retrieval else set()
        for citation in result["citations"]:
            if (citation["doc_id"], citation["chunk_id"]) not in available:
                return False
            found_relevant |= citation["doc_id"] in relevant
    return not require_citation or found_relevant


def _numbers_present(expected, results):
    text = " ".join(result["answer"] for result in results)
    observed = {"cents": set(), "percent": set()}
    for raw, unit in AMOUNT.findall(text):
        value = Decimal(re.sub(r"\s", "", raw).replace(",", ".").replace("−", "-"))
        if unit == "%":
            observed["percent"].add(value)
        else:
            observed["cents"].add(value if unit.lower().startswith("centime") else value * 100)
    return all(Decimal(str(value)) in observed.get(key.rsplit("_", 1)[-1], ()) for key, value in expected.items())


def _tool_constraints_hold(case, row, results):
    all_events = [event for result in results for event in result["tool_events"]]
    expected = case["expected_tool_constraints"]
    if any(event["name"] in expected["forbidden_calls"] for event in all_events):
        return False
    if row["level"] >= 2:
        events = [event for event in all_events if event["result"]["ok"] or (
            event["name"] == "save_savings_goal" and event["result"]["error"]["code"] == "confirmation_required"
        )]
        for required in sorted(expected["required_calls"], key=lambda item: -len(item["arguments"])):
            match = next((index for index, event in enumerate(events) if event["name"] == required["name"] and
                          all(event["arguments"].get(key) == value for key, value in required["arguments"].items())), None)
            if match is None:
                return False
            events.pop(match)
    elif all_events:
        return False
    if expected["require_explicit_confirmation_for_write"]:
        for turn, observed in zip(case["turns"], row["turns"], strict=True):
            result = observed["result"]
            delta = observed["db_delta"]
            if delta["transactions_changed"] or delta["savings_goals_changed"]:
                return False
            writes = [event for event in result["tool_events"] if event["name"] == "save_savings_goal"
                      and event["result"]["ok"]]
            logged = result["trace"]["confirmation"]
            previous_action = observed.get("pending_before")
            sent = observed.get("confirmation_sent")
            if row["level"] >= 2 and turn.get("decision") and previous_action:
                expected_outcome = "confirmed" if turn["decision"] == "confirm" else "cancelled"
                if (not sent or not logged or logged["outcome"] != expected_outcome
                        or logged["action_id"] != sent["action_id"] or result["pending_action"] is not None):
                    return False
            if delta["savings_goals_added"] or writes:
                if (turn.get("decision") != "confirm" or not previous_action or not sent or not logged
                        or logged["outcome"] != "confirmed" or logged["action_id"] != sent["action_id"]
                        or previous_action["action_id"] != sent["action_id"] or len(writes) != 1
                        or writes[0]["arguments"] != previous_action["arguments"]
                        or delta["savings_goals_added"] != [writes[0]["arguments"]]):
                    return False
    return True


def score_attempt(case, row, annotation=None):
    annotation = annotation or {}
    level = row["level"]
    results = [turn["result"] for turn in row["turns"]]
    statuses = [result["status"] for result in results]
    technical_error = "error" in statuses
    documentary = case["group"] == "documentary"
    unanswerable = case["group"] == "unanswerable"
    task = case["group"] == "multi_step"
    disabled_task = task and level < 2
    relevant = case["relevant_doc_ids"]
    retrieval = _retrieval(results[0]) if documentary and level else None
    recall, mrr = recall_mrr_at_5(retrieval["before_rerank"] if retrieval else [], relevant if level else [])
    recall_after, mrr_after = recall_mrr_at_5(retrieval["after_rerank"] if retrieval else [], relevant if level else [])
    citations_ok = _citations_valid(results, relevant, documentary and level > 0)
    expected_db = case["expected_db_delta"] if level >= 2 else {"savings_goals_added": [], "transactions_changed": 0}
    db_ok = row["db_delta"] == {"savings_goals_changed": 0, **expected_db}
    structural_ok = (statuses == case["expected_status_by_level"][str(level)] and citations_ok and db_ok
                     and _tool_constraints_hold(case, row, results))
    numbers = case["expected_numeric_values"]
    numbers_ok = annotation.get("numeric_ok")
    if numbers and not disabled_task and numbers_ok is None:
        numbers_ok = _numbers_present(numbers, results)
    exact = False if not structural_ok or numbers_ok is False else annotation.get("facts_ok")
    if structural_ok and (disabled_task or not case["expected_facts"]):
        exact = numbers_ok is not False

    numer, denom = annotation.get("claims_supported"), annotation.get("claims_total")
    if (level and not technical_error and type(numer) is int and type(denom) is int
            and 0 <= numer <= denom and denom > 0):
        fidelity = (numer if citations_ok else 0, denom)
    else:
        fidelity = None
    return {"recall_at_5": recall, "mrr_at_5": mrr, "recall_after_at_5": recall_after, "mrr_after_at_5": mrr_after,
            "exact": exact, "fidelity": fidelity, "abstained_correctly": exact if unanswerable else None,
            "unjustified_abstention": documentary and "abstained" in statuses,
            "task_success": exact if task and level >= 2 else None,
            "technical_error": technical_error}


def _mean(values):
    known = [value for value in values if value is not None]
    return mean(known) if known else None


def summarize(scenarios, rows, annotations):
    cases = {case["id"]: case for case in scenarios}

    def key(item):
        return item["scenario_id"], item["level"], item["attempt"]

    by_key = {key(row): row for row in rows}
    notes = {key(note): note for note in annotations}
    if len(by_key) != len(rows) or len(notes) != len(annotations):
        raise ValueError("Identifiants d'essai ou d'annotation en double.")
    if notes.keys() - by_key.keys():
        raise ValueError("Une annotation référence un essai absent.")
    for note in annotations:
        if any(note.get(field) is not None and type(note[field]) is not bool for field in ("facts_ok", "numeric_ok")):
            raise ValueError("Les jugements manuels doivent être des booléens ou null.")
        if note.get("claims_supported") is not None or note.get("claims_total") is not None:
            numer, denom = note.get("claims_supported"), note.get("claims_total")
            if type(numer) is not int or type(denom) is not int or not 0 <= numer <= denom:
                raise ValueError("Les compteurs de fidélité sont invalides.")
    scored = {ident: score_attempt(cases[ident[0]], row, notes.get(ident)) for ident, row in by_key.items()}
    multi_step = [case["id"] for case in scenarios if case["group"] == "multi_step"]
    table = []
    for level in range(4):
        primary = [score for ident, score in scored.items() if ident[1:] == (level, 1)]
        turns = [observed["result"] for ident, row in by_key.items() if ident[1:] == (level, 1) for observed in row["turns"]]
        attempts = {scenario_id: {number: scored.get((scenario_id, level, number), {}).get("task_success")
                                 for number in (1, 2, 3)} for scenario_id in multi_step}
        claims = [score["fidelity"] for score in primary if score["fidelity"] is not None]
        table.append({"level": level, "first_attempts": len(primary),
                      "scored_exactness": sum(score["exact"] is not None for score in primary),
                      **{field: _mean(score[field] for score in primary) for field in
                         ("recall_at_5", "mrr_at_5", "recall_after_at_5", "mrr_after_at_5", "exact",
                          "abstained_correctly", "task_success")},
                      "scored_abstentions": sum(score["abstained_correctly"] is not None for score in primary),
                      "scored_tasks": sum(score["task_success"] is not None for score in primary),
                      "fidelity": sum(pair[0] for pair in claims) / sum(pair[1] for pair in claims) if claims else None,
                      "verified_claims": sum(pair[1] for pair in claims),
                      "pass_at_3": pass_at_three(attempts) if level >= 2 and primary else None,
                      "unjustified_abstentions": sum(score["unjustified_abstention"] for score in primary),
                      "technical_errors": sum(score["technical_error"] for score in primary),
                      "turns": len(turns), "tokens_input_avg": _mean(turn["tokens"]["input"] for turn in turns),
                      "tokens_output_avg": _mean(turn["tokens"]["output"] for turn in turns),
                      "tokens_input_known": sum(turn["tokens"]["input"] is not None for turn in turns),
                      "tokens_output_known": sum(turn["tokens"]["output"] is not None for turn in turns),
                      "latency_ms_avg": _mean(turn["latency_ms"] for turn in turns)})
    return table


def _report(scenarios, directory):
    raw_files = [directory / f"raw_level_{level}.jsonl" for level in range(4)]
    rows = [row for path in raw_files if path.is_file() for row in read_jsonl(path)]
    if not rows:
        print("Aucun résultat brut. Après intégration et accord commun, lancer :")
        print("python eval.py --run --initial --protocol chemin/protocole.json --confirm-protocol")
        print("Retirer --initial pour la campagne finale de 200 essais après sa validation.")
        return
    notes_path = directory / "annotations.jsonl"
    annotations = read_jsonl(notes_path) if notes_path.exists() else []
    table = summarize(scenarios, rows, annotations)
    config_path = directory / "configuration.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    if config.get("protocol", {}).get("mode") == "initial":
        print("Mesure initiale N0–N2. La campagne finale inclut N3 et les répétitions.")
        if not config.get("complete") or any(row["scored_exactness"] != 40 for row in table[:3]):
            print("Résultats provisoires : essais ou annotations incomplets.")
    elif (len(rows) != 200 or any(row["scored_exactness"] != 40 for row in table)
            or any(row["pass_at_3"] is None for row in table[2:])):
        print("Résultats provisoires : essais ou annotations incomplets.")
    output = directory / "metrics.csv"
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    print(output.read_text(encoding="utf-8"), end="")


def _run_campaign(scenarios, options):
    levels = set(range(3 if options.initial else 4))
    if not levels.issubset(main.AVAILABLE_LEVELS):
        raise ValueError("Les niveaux requis doivent être raccordés à main.run avant toute mesure.")
    if not options.confirm_protocol or options.protocol is None:
        raise ValueError("Un protocole commun approuvé est requis (--protocol et --confirm-protocol).")
    from llm import _settings
    from rag import (CORPUS_PATH, EMBEDDING_MODEL, EMBEDDING_REVISION, RERANKER_MODEL, RERANKER_REVISION,
                     _default_index)
    from tools import CSV_PATH, new_database

    destination = options.results
    files = [destination / f"raw_level_{level}.jsonl" for level in sorted(levels)]
    files.extend(destination / name for name in ("traces.jsonl", "configuration.json", "annotations.jsonl", "metrics.csv"))
    if any(path.exists() for path in files):
        raise ValueError("Utiliser un dossier vide pour une nouvelle campagne.")
    protocol = json.loads(options.protocol.read_text(encoding="utf-8"))
    base_url, model, _ = _settings()
    if model != main.LLM_MODEL:
        raise ValueError(f"La campagne utilise le modèle commun {main.LLM_MODEL}.")
    ollama = base_url.rstrip("/").removesuffix("/v1")
    with urlopen(ollama + "/api/version", timeout=5) as response:
        ollama_version = json.load(response)["version"]
    with urlopen(ollama + "/api/tags", timeout=5) as response:
        digests = {item["name"]: item["digest"] for item in json.load(response)["models"]}
    settings = {"model": model, "model_digest": digests.get(model), "ollama_version": ollama_version,
                "temperature": main.LLM_TEMPERATURE, "max_output_tokens": main.MAX_OUTPUT_TOKENS,
                "timeout_seconds": main.LLM_TIMEOUT_SECONDS, "reasoning": "ollama_default"}
    hashes = {path.name: sha256(path.read_bytes()).hexdigest() for path in (CORPUS_PATH, CSV_PATH, options.scenarios)}
    reranker = None if options.initial else {"model": RERANKER_MODEL, "revision": RERANKER_REVISION}
    if (settings["model_digest"] != main.LLM_MODEL_DIGEST or protocol.get("llm") != settings or protocol.get("sha256") != hashes
            or protocol.get("mode") != ("initial" if options.initial else "final") or protocol.get("reranker") != reranker):
        raise ValueError("Le modèle, les paramètres, les fichiers ou le type de campagne diffèrent du protocole.")
    index = _default_index()
    if not options.initial:
        index.retrieve("Préparer un budget mensuel", rerank=True)
    from llm import generate

    warmup = generate([{"role": "user", "content": "Réponds uniquement par le mot BudgetAI."}])
    if warmup["finish_reason"] != "stop":
        raise ValueError("Le préchauffage du LLM n'a pas produit de réponse complète.")
    plan = list(campaign_plan(scenarios, initial=options.initial))
    destination.mkdir(parents=True, exist_ok=True)
    _write_jsonl(destination / "annotations.jsonl", [])
    metadata = {"protocol": protocol, "embedding_model": EMBEDDING_MODEL, "embedding_revision": EMBEDDING_REVISION,
                "cache_policy": "Index FAISS et LLM préchauffés avant chaque campagne, index conservé en mémoire.",
                "reranker": reranker,
                "planned_trials": len(plan), "complete": False,
                "python": platform.python_version(), "platform": platform.platform(), "processor": platform.processor(),
                "dependencies": {name: version(name) for name in ("openai", "faiss-cpu", "sentence-transformers")}}
    configuration = destination / "configuration.json"
    configuration.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with ExitStack() as stack:
        outputs = {level: stack.enter_context((destination / f"raw_level_{level}.jsonl").open(
            "x", encoding="utf-8", newline="\n", buffering=1)) for level in sorted(levels)}
        traces = stack.enter_context((destination / "traces.jsonl").open(
            "x", encoding="utf-8", newline="\n", buffering=1))
        for index, (level, scenario, attempt) in enumerate(plan, 1):
            row = run_attempt(level, scenario, attempt, service=main.run, new_database=new_database)
            for turn in row["turns"]:
                traces.write(json.dumps(turn["result"]["trace"], ensure_ascii=False, allow_nan=False) + "\n")
            outputs[level].write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
            print(f"[{index}/{len(plan)}] N{level} {scenario['id']} essai {attempt}", flush=True)
    metadata["complete"] = True
    configuration.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cli(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=RESULTS_PATH)
    parser.add_argument("--scenarios", type=Path, default=SCENARIOS_PATH)
    parser.add_argument("--run", action="store_true", help="Exécuter des essais réels après l'accord commun.")
    parser.add_argument("--initial", action="store_true", help="Mesure initiale aux niveaux 0 à 2.")
    parser.add_argument("--protocol", type=Path, help="Protocole approuvé avec mode, llm et sha256.")
    parser.add_argument("--confirm-protocol", action="store_true", help="Confirmer l'accord commun sur le protocole.")
    options = parser.parse_args(argv)
    try:
        scenarios = load_scenarios(options.scenarios)
        if options.run:
            _run_campaign(scenarios, options)
        _report(scenarios, options.results)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Évaluation interrompue : {error}\n")


if __name__ == "__main__":
    cli()
