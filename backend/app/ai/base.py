from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Generic, Protocol, TypeVar

from app.ai.schemas import InsightBrief

if TYPE_CHECKING:
    from app.ai.tools import AgentToolbox

T = TypeVar("T")


class AIProviderError(Exception):
    """The provider could not produce a valid result. Nothing partial is saved."""


@dataclass
class ProviderResult(Generic[T]):
    value: T
    model: str | None
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class AgentOutcome:
    summary: str
    model: str | None
    turns: int
    stopped_reason: str
    input_tokens: int = 0
    output_tokens: int = 0


class AIProvider(Protocol):
    name: str  # "claude" | "rules"
    model: str | None

    def generate_insight(self, context: dict) -> ProviderResult[InsightBrief]: ...

    def run_follow_up_agent(self, toolbox: AgentToolbox, max_customers: int) -> AgentOutcome: ...
