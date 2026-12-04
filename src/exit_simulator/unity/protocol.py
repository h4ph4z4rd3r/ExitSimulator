"""Pydantic protocol schemas for Python <-> Unity bidirectional WebSocket/HTTP communication."""

from typing import Any
from uuid import uuid4
from pydantic import BaseModel, Field


class BridgeEnvelope(BaseModel):
    """Top-level JSON message envelope exchanged over WebSocket."""

    protocol_version: str = "1.0"
    message_id: str = Field(default_factory=lambda: f"msg-{uuid4().hex[:10]}")
    type: str
    run_id: str = ""
    tick: int = 0
    payload: dict[str, Any] = Field(default_factory=dict)


class SceneRoleSlot(BaseModel):
    """Role avatar slot configuration sent on scene.load."""

    role_name: str
    category: str
    controller: str
    character_profile: str = ""


class SceneLoadPayload(BaseModel):
    """Payload instructing Unity which 3D scene and role avatars to initialize."""

    scene_name: str = "WarRoom"
    scenario_id: str
    scenario_title: str
    cif_status: str = "NORMAL"
    roles: list[SceneRoleSlot] = Field(default_factory=list)


class ScriptedActionPayload(BaseModel):
    """Payload triggering a scripted scene choreography/effect inside Unity."""

    action_id: str
    source: str = "orchestrator"
    parameters: dict[str, Any] = Field(default_factory=dict)


class AvatarSpeakPayload(BaseModel):
    """Payload driving an avatar's dialogue, emotion, and gesture."""

    message_id: str
    role_name: str
    controller: str
    text: str
    emotion: str = "neutral"
    gesture: str = "explain"
    look_at: list[str] = Field(default_factory=lambda: ["ALL"])
    referenced_sections: list[str] = Field(default_factory=list)
    scripted_action: str | None = None
    wait_for_ack: bool = True


class HumanTurnPayload(BaseModel):
    """Payload submitted by the human user's avatar inside Unity."""

    role_name: str
    text: str
    addressed_to: list[str] = Field(default_factory=lambda: ["ALL"])
