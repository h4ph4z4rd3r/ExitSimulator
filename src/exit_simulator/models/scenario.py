"""Pydantic models for scenario definitions."""

from datetime import datetime
from pydantic import BaseModel, Field


class InitialState(BaseModel):
    """Initial operational state at scenario kickoff."""

    timestamp: datetime
    cif_status: str = Field(..., description="Initial CIF status, e.g. NORMAL or DEGRADED.")


class SceneSetting(BaseModel):
    """High-level framing for the simulation scenario."""

    description: str
    severity: str
    initial_state: InitialState


class EventTick(BaseModel):
    """A discrete time-stepped event in the scenario timeline."""

    tick: int = Field(..., ge=1)
    label: str
    timestamp: datetime
    public_info: str
    orchestrator_only_info: str = ""
    inject_suggestions: list[str] = Field(default_factory=list)
    scripted_actions: list[str] = Field(default_factory=list)


class ResponsibleRole(BaseModel):
    """Neutral operational role whose behavior is derived from the exit plan (optionally enriched)."""

    role: str
    description: str
    profile: str | None = None
    objectives: list[str] = Field(default_factory=list)
    instructions: str = ""


class SupportingRole(BaseModel):
    """Stakeholder/specialist role with profile, objectives, and instructions."""

    role: str
    profile: str
    objectives: list[str] = Field(default_factory=list)
    instructions: str = ""


class Scenario(BaseModel):
    """Complete prepared simulation scenario."""

    id: str
    title: str
    setting_the_scene: SceneSetting
    event_timeline: list[EventTick] = Field(default_factory=list)
    responsible_roles: list[ResponsibleRole] = Field(default_factory=list)
    supporting_roles: list[SupportingRole] = Field(default_factory=list)
    role_mappings: dict[str, str] = Field(
        default_factory=dict,
        description="Optional mapping from Exit Plan role names to scenario role names.",
    )
    unity_scene: str | None = Field(
        default=None,
        description="Optional Unity 3D scene name to load for this scenario.",
    )

    def all_role_names(self) -> list[str]:
        """Return ordered list of all responsible and supporting role names."""
        return [r.role for r in self.responsible_roles] + [r.role for r in self.supporting_roles]

    def get_tick(self, tick_number: int) -> EventTick | None:
        """Look up an EventTick by its tick number."""
        for item in self.event_timeline:
            if item.tick == tick_number:
                return item
        return None
