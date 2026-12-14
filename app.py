"""Interface Streamlit de BudgetAI."""

from datetime import date
from pathlib import Path
from uuid import uuid4

import streamlit as st

import main
from tools import format_euros, new_database

LEVELS = (
    "0 · Modèle seul", "1 · Recherche documentaire",
    "2 · Agent et outils", "3 · Agent et reclassement",
)
STATUS = {
    "answered": "Réponse", "abstained": "Abstention", "clarification": "Précision demandée",
    "confirmation_required": "Confirmation requise", "error": "Erreur",
}
EXAMPLES = (
    "Comment répartir un budget mensuel ?",
    "Quelle est la différence entre une charge fixe et une dépense variable ?",
    "En novembre 2026, quels sont mes revenus, mes dépenses, mon solde et mon taux d’épargne ?",
    "En novembre 2026, quels sont mes revenus, mes dépenses, mon solde et mon taux d’épargne ?",
)
STYLESHEET = Path(__file__).with_name("app.css")
HERO = """
<div class="budget-backdrop" aria-hidden="true">
  <span class="budget-watermark budget-watermark-coin">€</span>
  <span class="budget-watermark budget-watermark-percent">%</span>
  <span class="budget-watermark budget-watermark-bars"><i></i><i></i><i></i></span>
</div>
<header class="budget-hero">
  <div class="budget-hero-copy">
    <span class="budget-data-label">Données fictives</span>
    <h1><span class="budget-wordmark">Budget</span><span class="budget-wordmark-accent">AI</span></h1>
    <p>Ton assistant pour comprendre ton budget.</p>
  </div>
  <div class="budget-hero-art" aria-hidden="true">
    <div class="budget-hero-ring"></div>
    <div class="budget-hero-bars"><i></i><i></i><i></i><i></i></div>
    <div class="budget-hero-coin">€</div>
  </div>
</header>
"""


def _show_result(result):
    st.markdown(result["answer"])
    tokens = result["tokens"]
    incoming = "indisponibles" if tokens["input"] is None else tokens["input"]
    outgoing = "indisponibles" if tokens["output"] is None else tokens["output"]
    st.caption(f"{STATUS[result['status']]} · Tokens entrée {incoming} / sortie {outgoing}"
               f" · {result['latency_ms']:.0f} ms")
    if result["citations"]:
        with st.expander("Sources documentaires"):
            for citation in result["citations"]:
                st.text(f"{citation['doc_id']} · {citation['chunk_id']}")
                if citation.get("text"):
                    st.text(citation["text"])
    with st.expander("Trace d'exécution"):
        st.json(result["trace"])


def _submit(state, level, service, *, message=None, decision=None):
    pending = state.pop("pending_action", None)
    if level >= 2 and "db" not in state:
        state["db"] = new_database(check_same_thread=False)
    confirmation = {"decision": decision, "action_id": pending["action_id"]} if decision and pending else None
    context = main.RunContext(db=state.get("db"), reference_date=date.fromisoformat(main.REFERENCE_DATE),
                              run_id=str(uuid4()), pending_action=pending, confirmation=confirmation)
    history = [{key: turn[key] for key in ("role", "content")} for turn in state["history"]]
    with st.spinner("BudgetAI traite la demande…"):
        result = service(level, message, history, context)
    if message:
        state["history"].append({"role": "user", "content": message})
    state["history"].append({"role": "assistant", "content": result["answer"], "result": result})
    state["pending_action"] = result["pending_action"]


def render(service=None):
    service = main.run if service is None else service
    st.set_page_config(page_title="BudgetAI", page_icon="💶")
    st.markdown(f"<style>{STYLESHEET.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
    st.markdown(HERO, unsafe_allow_html=True)
    with st.container(key="budget_controls", border=True):
        selector, actions = st.columns([3, 2], vertical_alignment="bottom")
        level = selector.selectbox("Niveau", range(len(LEVELS)), format_func=LEVELS.__getitem__)
        reset = actions.button("Réinitialiser la session", icon=":material/restart_alt:")
    sessions = st.session_state.setdefault("budget_sessions", {})
    previous_level = st.session_state.get("budget_level")
    if previous_level is not None and previous_level != level:
        sessions[previous_level].pop("pending_action", None)
    st.session_state["budget_level"] = level
    if reset:
        for state in sessions.values():
            if "db" in state:
                state["db"].close()
        sessions.clear()
    state = sessions.setdefault(level, {"history": []})
    if not state["history"]:
        st.markdown(
            '<section class="budget-empty"><div class="budget-empty-icon" aria-hidden="true">€</div>'
            '<div><h2>Première question</h2><p>Par exemple</p>'
            f'<blockquote>{EXAMPLES[level]}</blockquote></div></section>',
            unsafe_allow_html=True,
        )
    for turn in state["history"]:
        avatar = ":material/person:" if turn["role"] == "user" else ":material/euro:"
        with st.chat_message(turn["role"], avatar=avatar):
            if turn["role"] == "user":
                st.markdown(turn["content"])
            else:
                _show_result(turn["result"])
    pending = state.get("pending_action")
    if pending:
        args = pending["arguments"]
        with st.container(key="budget_confirmation", border=True):
            st.markdown("**Objectif à confirmer**")
            st.text(f"{args['label']} · {format_euros(args['monthly_amount_cents'])} par mois")
            confirm, cancel = st.columns(2)
            if confirm.button("Confirmer", key=f"confirm_{pending['action_id']}", type="primary"):
                _submit(state, level, service, decision="confirm")
                st.rerun()
            if cancel.button("Annuler", key=f"cancel_{pending['action_id']}"):
                _submit(state, level, service, decision="cancel")
                st.rerun()
    if message := st.chat_input("Pose une question sur ton budget"):
        _submit(state, level, service, message=message)
        st.rerun()


if __name__ == "__main__":
    render()
