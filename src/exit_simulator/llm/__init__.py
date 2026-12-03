"""LLM provider abstractions, deterministic mock, and OpenAI ChatGPT backend."""

import os

from exit_simulator.config import SimulatorConfig, load_env_file
from exit_simulator.llm.base import AgentTurnOutput, LLMMessage, LLMProvider
from exit_simulator.llm.mock import MockLLMProvider
from exit_simulator.llm.openai_provider import OpenAILLMProvider


def create_llm_provider(config: SimulatorConfig | None = None, provider_name: str | None = None) -> LLMProvider:
    """Factory returning the configured LLMProvider ('mock' or 'openai')."""
    load_env_file()
    cfg = config or SimulatorConfig()
    selected = (provider_name or os.environ.get("EXIT_SIM_LLM_PROVIDER") or cfg.llm_provider).lower()
    if selected == "openai":
        return OpenAILLMProvider(model=cfg.llm_model, base_url=cfg.openai_base_url)
    if selected == "mock":
        return MockLLMProvider()
    raise ValueError(f"Unsupported LLM provider '{selected}'. Expected 'mock' or 'openai'.")


__all__ = [
    "AgentTurnOutput",
    "LLMMessage",
    "LLMProvider",
    "MockLLMProvider",
    "OpenAILLMProvider",
    "create_llm_provider",
]
