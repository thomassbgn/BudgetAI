"""Contrats communs de BudgetAI, partagés par le routeur, l'UI et l'évaluation."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
import json
from sqlite3 import Connection
from typing import Literal, NotRequired, Protocol, TypedDict


REFERENCE_DATE = "2026-11-30"
CONTRACT_VERSION = 1
LLM_MODEL = "qwen3:4b"
LLM_MODEL_DIGEST = "359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7"
OLLAMA_VERSION = "0.40.21"
LLM_BASE_URL = "http://127.0.0.1:11434/v1"
LLM_TEMPERATURE = 0.0
LLM_TIMEOUT_SECONDS = 60.0
MAX_OUTPUT_TOKENS = 1024
MAX_AGENT_TOKENS = 12_000
MAX_AGENT_STEPS = 6
MAX_TOOL_CALLS_PER_STEP = 4
RETRIEVAL_K = 5
RETRIEVAL_CANDIDATES = 12

type Level = Literal[0, 1, 2, 3]
type Status = Literal["answered", "abstained", "clarification", "confirmation_required", "error"]
type ToolName = Literal["get_transactions", "calculate_budget", "simulate_savings", "save_savings_goal"]
type JsonValue = str | int | float | bool | None | list[JsonValue] | dict[str, JsonValue]
type JsonObject = dict[str, JsonValue]


class TokenUsage(TypedDict):
    input: int | None
    output: int | None


class ToolCall(TypedDict):
    id: str
    name: str
    arguments: JsonObject


class ToolFunction(TypedDict):
    name: ToolName
    description: str
    parameters: JsonObject


class ToolSchema(TypedDict):
    type: Literal["function"]
    function: ToolFunction


class SystemMessage(TypedDict):
    role: Literal["system"]
    content: str


class UserMessage(TypedDict):
    role: Literal["user"]
    content: str


class AssistantHistoryMessage(TypedDict):
    role: Literal["assistant"]
    content: str


class AssistantMessage(TypedDict):
    role: Literal["assistant"]
    content: str | None
    tool_calls: NotRequired[list[ToolCall]]


class ToolMessage(TypedDict):
    role: Literal["tool"]
    tool_call_id: str
    content: str


type HistoryMessage = UserMessage | AssistantHistoryMessage
type Message = SystemMessage | UserMessage | AssistantMessage | ToolMessage


class Generation(TypedDict):
    text: str
    tool_calls: list[ToolCall]
    tokens: TokenUsage
    finish_reason: Literal["stop", "tool_calls", "length"]


type LLMErrorCode = Literal["configuration", "timeout", "provider_error", "invalid_response"]


class LLMError(Exception):
    def __init__(self, code: LLMErrorCode, message: str, tokens: TokenUsage | None = None):
        super().__init__(message)
        self.code = code
        self.tokens = tokens


class Generate(Protocol):
    def __call__(self, messages: Sequence[Message], tools: Sequence[ToolSchema] | None = None) -> Generation: ...


class Citation(TypedDict):
    doc_id: str
    chunk_id: str


class RankedChunk(Citation):
    rank: int
    score: float


class Passage(RankedChunk):
    text: str


class Retrieval(TypedDict):
    passages: list[Passage]
    before_rerank: list[RankedChunk]
    after_rerank: list[RankedChunk]


class Retrieve(Protocol):
    def __call__(self, query: str, k: int = RETRIEVAL_K, rerank: bool = False) -> Retrieval: ...


class SavingsGoalArguments(TypedDict):
    label: str
    monthly_amount_cents: int


class PendingAction(TypedDict):
    action_id: str
    level: Literal[2, 3]
    name: Literal["save_savings_goal"]
    arguments: SavingsGoalArguments


class Confirmation(TypedDict):
    action_id: str
    decision: Literal["confirm", "cancel"]


class ConfirmationTrace(TypedDict):
    action_id: str
    outcome: Literal["pending", "confirmed", "cancelled", "rejected", "invalidated"]


@dataclass(frozen=True)
class RunContext:
    db: Connection | None
    reference_date: date
    run_id: str
    scenario_id: str | None = None
    attempt: int = 1
    pending_action: PendingAction | None = None
    confirmation: Confirmation | None = None


@dataclass(frozen=True)
class ToolContext:
    db: Connection
    reference_date: date
    authorized_action: PendingAction | None = None


class ToolSuccess(TypedDict):
    ok: Literal[True]
    data: JsonObject


class ToolError(TypedDict):
    code: Literal["unknown_tool", "invalid_arguments", "confirmation_required", "execution_error"]
    message: str


class ToolFailure(TypedDict):
    ok: Literal[False]
    error: ToolError


type ToolResult = ToolSuccess | ToolFailure


class Execute(Protocol):
    def __call__(self, name: str, args: JsonObject, context: ToolContext) -> ToolResult: ...


class ToolEvent(TypedDict):
    call_id: str | None
    name: str
    arguments: JsonObject
    result: ToolResult


class LLMTraceStep(TypedDict):
    kind: Literal["llm"]
    step: int
    tokens: TokenUsage
    estimated_input_tokens: int
    finish_reason: Literal["stop", "tool_calls", "length"] | None
    error_code: LLMErrorCode | None


class RetrievalTraceStep(TypedDict):
    kind: Literal["retrieval"]
    before_rerank: list[RankedChunk]
    after_rerank: list[RankedChunk]


class ToolTraceStep(TypedDict):
    kind: Literal["tool"]
    step: int | None
    event: ToolEvent


type TraceStep = LLMTraceStep | RetrievalTraceStep | ToolTraceStep


class Trace(TypedDict):
    version: Literal[1]
    run_id: str
    scenario_id: str | None
    level: Level
    attempt: int
    steps: list[TraceStep]
    confirmation: ConfirmationTrace | None
    tokens: TokenUsage
    latency_ms: float
    status: Status
    error_code: str | None


class RunResult(TypedDict):
    answer: str
    status: Status
    citations: list[Citation]
    tool_events: list[ToolEvent]
    pending_action: PendingAction | None
    tokens: TokenUsage
    latency_ms: float
    trace: Trace


class Run(Protocol):
    def __call__(self, level: Level, message: str | None, history: Sequence[HistoryMessage],
                 context: RunContext) -> RunResult: ...


class AgentRun(Protocol):
    def __call__(self, message: str | None, history: Sequence[HistoryMessage], context: RunContext,
                 *, generate: Generate, retrieve: Retrieve, execute: Execute,
                 rerank: bool = False) -> RunResult: ...


def estimate_input_tokens(messages: Sequence[Message], tools: Sequence[ToolSchema] | None = None) -> int:
    payload = json.dumps({"messages": list(messages), "tools": list(tools) if tools else None},
                         ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    byte_count = len(payload.encode("utf-8"))
    return (byte_count + 2) // 3 + 128 + 16 * len(messages)


def run(level: Level, message: str | None, history: Sequence[HistoryMessage], context: RunContext) -> RunResult:
    """Point d'entrée commun. Le contexte de l'interface Nils reste compatible."""
    if not isinstance(context, dict):
        raise NotImplementedError("Branchement du contexte A2 prévu à l'intégration C1.")

    from agent import run as run_agent

    return run_agent(
        level, message, history, context,
        generate=context.get("generate", _generate),
        retrieve=context.get("retrieve", _retrieve),
    )


def _generate(messages, tools=None):
    from llm import generate

    return generate(messages, tools=tools)


def _retrieve(query, k=RETRIEVAL_K, rerank=False):
    from rag import retrieve

    return retrieve(query, k=k, rerank=rerank)
