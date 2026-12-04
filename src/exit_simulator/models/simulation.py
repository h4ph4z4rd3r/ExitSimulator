"""Pydantic models for simulation runtime state and structured logs."""

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4
from pydantic import BaseModel, Field


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class RoleAssignment(BaseModel):
    """Maps a scenario/exit-plan role to a human participant or AI agent with optional enrichment."""

    role_name: str
    category: Literal["responsible", "supporting", "exit_plan"]
    controller: Literal["human", "agent"]
    mapped_plan_roles: list[str] = Field(default_factory=list)
    character_profile: str | None = None
    enrichment_objectives: list[str] = Field(default_factory=list)
    enrichment_instructions: str = ""


class InteractionMessage(BaseModel):
    """A single communication or action taken by a role or orchestrator."""

    event_id: str = Field(default_factory=lambda: f"evt-{uuid4().hex[:10]}")
    tick: int
    turn: int
    sim_timestamp: datetime
    wall_timestamp: datetime = Field(default_factory=utc_now)
    sender: str
    recipients: list[str] = Field(default_factory=lambda: ["ALL"])
    content: str
    referenced_plan_sections: list[str] = Field(default_factory=list)
    emotion: str | None = None
    gesture: str | None = None
    scripted_action: str | None = None


class Finding(BaseModel):
    """An observation, gap, bottleneck, or notable strength captured during play."""

    finding_id: str = Field(default_factory=lambda: f"fnd-{uuid4().hex[:8]}")
    tick: int
    category: str
    severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    summary: str
    evidence_event_ids: list[str] = Field(default_factory=list)
    plan_section_ref: str | None = None


class AssumptionCheck(BaseModel):
    """Tracks an assumption surfaced or tested during the simulation."""

    assumption_id: str | None = None
    tick: int
    statement: str
    status: Literal["ASSUMED", "VALIDATED", "CHALLENGED", "VIOLATED"] = "ASSUMED"
    notes: str = ""
    evidence_event_ids: list[str] = Field(default_factory=list)


class OutcomeRecord(BaseModel):
    """Records concrete decisions, escalations, and CIF status at the close of a tick."""

    tick: int
    decision: str
    decided_by: str
    cif_status_after: str
    escalations: list[str] = Field(default_factory=list)
    notes: str = ""


class LogEvent(BaseModel):
    """Envelope written to the append-only simulation_log.jsonl stream."""

    wall_timestamp: datetime = Field(default_factory=utc_now)
    event_type: Literal["interaction", "inject", "finding", "assumption", "outcome", "system"]
    tick: int
    payload: dict[str, Any]


class SimulationState(BaseModel):
    """Serializable snapshot of the simulation progress."""

    run_id: str
    scenario_id: str
    status: Literal["INITIALIZED", "RUNNING", "PAUSED", "COMPLETED"] = "INITIALIZED"
    current_tick: int = 0
    cif_status: str = "NORMAL"
    role_assignments: list[RoleAssignment] = Field(default_factory=list)
    injected_events: list[str] = Field(default_factory=list)
