"""Point d'entrée partagé entre l'interface et l'évaluation."""

import agent

REFERENCE_DATE = "2026-11-30"


def _generate(messages, tools=None):
    from llm import generate

    return generate(messages, tools=tools)


def _retrieve(query, k=5, rerank=False):
    from rag import retrieve

    return retrieve(query, k=k, rerank=rerank)


def run(level, message, history, context):
    """Exécute un tour avec les adaptateurs réels ou injectés dans le contexte."""
    return agent.run(
        level, message, history, context,
        generate=context.get("generate", _generate),
        retrieve=context.get("retrieve", _retrieve),
    )
