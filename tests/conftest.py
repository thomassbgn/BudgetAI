from collections.abc import Iterator, Sequence
from contextlib import closing
from datetime import date
import sqlite3

import pytest

from main import (
    ConfirmationTrace,
    Execute,
    Generate,
    Generation,
    HistoryMessage,
    JsonObject,
    Level,
    LLMError,
    Message,
    Passage,
    PendingAction,
    RankedChunk,
    RETRIEVAL_K,
    Retrieval,
    Retrieve,
    Run,
    RunContext,
    RunResult,
    Status,
    TokenUsage,
    ToolContext,
    ToolResult,
    ToolSchema,
    TraceStep,
)


@pytest.fixture
def contract_context() -> Iterator[RunContext]:
    with closing(sqlite3.connect(":memory:")) as db:
        yield RunContext(db=db, reference_date=date(2026, 11, 30), run_id="fixture-run", scenario_id="D01")


@pytest.fixture
def scripted_generate():
    def script(*responses: Generation | LLMError) -> Generate:
        replies = iter(responses)

        def generate(messages: Sequence[Message], tools: Sequence[ToolSchema] | None = None) -> Generation:
            reply = next(replies)
            if isinstance(reply, LLMError):
                raise reply
            return reply

        return generate

    return script


@pytest.fixture
def mock_retrieve() -> Retrieve:
    def retrieve(query: str, k: int = RETRIEVAL_K, rerank: bool = False) -> Retrieval:
        first: RankedChunk = {"doc_id": "fixture-doc", "chunk_id": "fixture-1", "rank": 1, "score": 0.91}
        second: RankedChunk = {"doc_id": "fixture-doc", "chunk_id": "fixture-2", "rank": 2, "score": 0.75}
        before = [first, second]
        after: list[RankedChunk] = [{**second, "rank": 1, "score": 0.98},
                                    {**first, "rank": 2, "score": 0.85}] if rerank else before
        texts = {"fixture-1": "Une charge fixe est récurrente.", "fixture-2": "Le loyer est une charge fixe."}
        passages: list[Passage] = [
            {"doc_id": chunk["doc_id"], "chunk_id": chunk["chunk_id"], "rank": chunk["rank"],
             "score": chunk["score"], "text": texts[chunk["chunk_id"]]}
            for chunk in after[:k]
        ]
        return {"passages": passages, "before_rerank": before, "after_rerank": after}

    return retrieve


@pytest.fixture
def scripted_execute():
    def script(*responses: ToolResult) -> Execute:
        replies = iter(responses)

        def execute(name: str, args: JsonObject, context: ToolContext) -> ToolResult:
            return next(replies)

        return execute

    return script


@pytest.fixture
def fixture_result():
    def make(level: Level, context: RunContext, answer: str, status: Status = "answered", *,
             steps: Sequence[TraceStep] = (), tokens: TokenUsage | None = None,
             pending_action: PendingAction | None = None,
             confirmation: ConfirmationTrace | None = None) -> RunResult:
        usage: TokenUsage = {"input": 0, "output": 0} if tokens is None else tokens
        return {
            "answer": answer,
            "status": status,
            "citations": [],
            "tool_events": [step["event"] for step in steps if step["kind"] == "tool"],
            "pending_action": pending_action,
            "tokens": usage,
            "latency_ms": 1.0,
            "trace": {
                "version": 1, "run_id": context.run_id, "scenario_id": context.scenario_id,
                "level": level, "attempt": context.attempt, "steps": list(steps), "confirmation": confirmation,
                "tokens": usage, "latency_ms": 1.0, "status": status, "error_code": None,
            },
        }

    return make


@pytest.fixture
def scripted_run():
    def script(*responses: RunResult) -> Run:
        replies = iter(responses)

        def run(level: Level, message: str | None, history: Sequence[HistoryMessage],
                context: RunContext) -> RunResult:
            return next(replies)

        return run

    return script
