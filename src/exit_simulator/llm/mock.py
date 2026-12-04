"""Deterministic offline MockLLMProvider for testing and dry-run walkthroughs."""

from typing import TypeVar
from pydantic import BaseModel

from exit_simulator.llm.base import AgentTurnOutput, LLMMessage
from exit_simulator.models.exit_plan import ExtractedExitPlanMetadata

T = TypeVar("T", bound=BaseModel)


class MockLLMProvider:
    """Offline LLM provider producing deterministic, schema-valid responses."""

    def generate_text(
        self,
        system_prompt: str,
        messages: list[LLMMessage],
        temperature: float = 0.2,
    ) -> str:
        last_user = messages[-1].content if messages else ""
        role_hint = "Role Agent"
        for line in system_prompt.splitlines():
            if line.startswith("ROLE:"):
                role_hint = line.split(":", 1)[1].strip()
                break
        return (
            f"[{role_hint} - Dry Run] Reviewed situation update ({len(last_user)} chars) "
            "against the Exit Plan procedures and ready to coordinate next steps."
        )

    def generate_structured(
        self,
        system_prompt: str,
        messages: list[LLMMessage],
        response_model: type[T],
        temperature: float = 0.2,
    ) -> T:
        if response_model is AgentTurnOutput:
            text = self.generate_text(system_prompt, messages, temperature=temperature)
            low_prompt = system_prompt.lower()
            emotion = "alert" if False else "concerned"
            gesture = "explain"
            scripted_action = None
            if "security" in low_prompt:
                emotion = "urgent"
                gesture = "point_to_screen"
                scripted_action = "highlight_security_dashboard"
            elif "cio" in low_prompt:
                emotion = "assertive"
                gesture = "phone_call"
            elif "bcm" in low_prompt:
                emotion = "urgent"
                gesture = "warning_hand"
            return AgentTurnOutput(
                message=text,
                addressed_to=["ALL"],
                referenced_sections=["2.1 Exit Triggers", "2.2 Rollen & Verantwoordelijkheden (RACI)"],
                proposed_decision="Follow Exit Plan escalation and continuity procedures.",
                done_for_tick=True,
                emotion=emotion,  # type: ignore[arg-type]
                gesture=gesture,  # type: ignore[arg-type]
                scripted_action=scripted_action,
            )  # type: ignore[return-value]
        if response_model is ExtractedExitPlanMetadata:
            return ExtractedExitPlanMetadata()  # type: ignore[return-value]
        raise NotImplementedError(
            f"MockLLMProvider does not yet have a fixture for {response_model.__name__}."
        )
