"""Runtime configuration for the Contract Exit Simulator."""

from pathlib import Path
from pydantic import BaseModel, Field


class SimulatorConfig(BaseModel):
    """Configuration for simulation paths, orchestration bounds, and LLM provider."""

    project_root: Path = Field(default_factory=lambda: Path.cwd())
    scenarios_dir: Path = Field(default_factory=lambda: Path.cwd() / "scenarios")
    runs_dir: Path = Field(default_factory=lambda: Path.cwd() / "runs")
    llm_provider: str = "mock"
    llm_model: str = "mock-deterministic-v1"
    max_turns_per_tick: int = Field(default=12, ge=1)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
