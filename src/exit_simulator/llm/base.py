"""Base protocol and message types for LLM providers."""

from typing import Protocol, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)


class LLMMessage(BaseModel):
    """Single prompt message passed to an LLM provider."""

    role: str
    content: str


class AgentTurnOutput(BaseModel):
    """Structured response returned by an AI role agent during a tick."""

    message: str
    addressed_to: list[str] = Field(default_factory=lambda: ["ALL"])
    referenced_sections: list[str] = Field(default_factory=list)
    proposed_decision: str | None = None
    done_for_tick: bool = True


class LLMProvider(Protocol):
    """Protocol that all LLM backend adapters must implement."""

    def generate_text(
        self,
        system_prompt: str,
        messages: list[LLMMessage],
        temperature: float = 0.2,
    ) -> str:
        """Generate free-form text from a system prompt and conversation messages."""
        ...

    def generate_structured(
        self,
        system_prompt: str,
        messages: list[LLMMessage],
        response_model: type[T],
        temperature: float = 0.2,
    ) -> T:
        """Generate a validated Pydantic model instance."""
        ...
