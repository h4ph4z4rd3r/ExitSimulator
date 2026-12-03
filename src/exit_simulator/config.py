"""Runtime configuration and .env secret loading for the Contract Exit Simulator."""

import os
from pathlib import Path
from pydantic import BaseModel, Field

DEFAULT_ROLE_ALIASES: dict[str, list[str]] = {
    "Process Owner": ["CIF Owner", "CIF Owner Payments", "CIF Owner Paym."],
    "Contract Owner": ["Contract Owner"],
    "Exit Manager": ["Exit Mgr", "Exit Manager"],
    "Legal Counsel": ["Legal", "Legal Counsel"],
    "Security Lead": ["Security Lead", "CISO"],
    "BCM Manager": ["BCM Mgr", "BCM Manager"],
    "CIO": ["CIO", "CIO (Exit Owner)"],
    "Architecture Lead": ["Arch. Lead", "Architecture Lead"],
    "Finance Lead": ["Finance Lead", "Finance"],
}


def load_env_file(env_path: Path | None = None) -> None:
    """Populate os.environ from a .env file without overriding existing variables."""
    target = env_path or (Path.cwd() / ".env")
    if not target.exists():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class SimulatorConfig(BaseModel):
    """Configuration for simulation paths, role mappings, and LLM provider."""

    project_root: Path = Field(default_factory=lambda: Path.cwd())
    scenarios_dir: Path = Field(default_factory=lambda: Path.cwd() / "scenarios")
    runs_dir: Path = Field(default_factory=lambda: Path.cwd() / "runs")
    llm_provider: str = Field(default="mock", description="'mock' or 'openai'")
    llm_model: str = Field(default="gpt-4o-mini")
    openai_base_url: str = Field(default="https://api.openai.com/v1")
    max_turns_per_tick: int = Field(default=12, ge=1)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    role_aliases: dict[str, list[str]] = Field(
        default_factory=lambda: {k: list(v) for k, v in DEFAULT_ROLE_ALIASES.items()}
    )
    role_mapping_overrides: dict[str, str] = Field(
        default_factory=dict,
        description="Explicit mapping from Exit Plan role name -> Scenario role name.",
    )
