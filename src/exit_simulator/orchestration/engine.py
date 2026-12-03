"""Simulation orchestration engine coordinating ticks, roles, and logging."""

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from exit_simulator.config import SimulatorConfig
from exit_simulator.llm.base import AgentTurnOutput, LLMMessage, LLMProvider
from exit_simulator.logging.sim_logger import SimulationLogger
from exit_simulator.models.exit_plan import ContractDocument, ExitPlanDocument
from exit_simulator.models.scenario import EventTick, Scenario
from exit_simulator.models.simulation import (
    AssumptionCheck,
    Finding,
    InteractionMessage,
    OutcomeRecord,
    RoleAssignment,
    SimulationState,
)

HumanInputCallback = Callable[[str, EventTick, list[InteractionMessage]], str]


class SimulationEngine:
    """Orchestrates a prepared exit simulation guided by an Exit Plan and Contract."""

    def __init__(
        self,
        scenario: Scenario,
        exit_plan: ExitPlanDocument,
        contract: ContractDocument | None,
        human_roles: list[str],
        llm_provider: LLMProvider,
        config: SimulatorConfig | None = None,
        run_id: str | None = None,
    ) -> None:
        self.scenario = scenario
        self.exit_plan = exit_plan
        self.contract = contract
        self.llm = llm_provider
        self.config = config or SimulatorConfig()

        timestamp_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.run_id = run_id or f"{timestamp_slug}_{scenario.id}"
        self.run_dir = Path(self.config.runs_dir) / self.run_dir_name(self.run_id)
        self.logger = SimulationLogger(self.run_dir)

        assignments = self._build_role_assignments(human_roles)
        self.state = SimulationState(
            run_id=self.run_id,
            scenario_id=scenario.id,
            status="INITIALIZED",
            current_tick=0,
            cif_status=scenario.setting_the_scene.initial_state.cif_status,
            role_assignments=assignments,
        )
        self.logger.save_state(self.state)

    @staticmethod
    def run_dir_name(run_id: str) -> str:
        return run_id.replace("/", "_")

    def _build_role_assignments(self, human_roles: list[str]) -> list[RoleAssignment]:
        human_set = {role.strip().lower() for role in human_roles}
        assignments: list[RoleAssignment] = []

        for r in self.scenario.responsible_roles:
            ctrl = "human" if r.role.lower() in human_set else "agent"
            assignments.append(RoleAssignment(role_name=r.role, category="responsible", controller=ctrl))

        for s in self.scenario.supporting_roles:
            ctrl = "human" if s.role.lower() in human_set else "agent"
            assignments.append(RoleAssignment(role_name=s.role, category="supporting", controller=ctrl))

        return assignments

    def build_role_system_prompt(self, role_name: str) -> str:
        """Build a role-scoped prompt without exposing orchestrator_only_info."""
        plan_headings = ", ".join(list(self.exit_plan.sections.keys())[:12])
        contract_title = self.contract.title if self.contract else "None provided"

        for r in self.scenario.responsible_roles:
            if r.role == role_name:
                return (
                    f"ROLE: {r.role}\n"
                    "CATEGORY: Responsible Role (neutral operational owner)\n"
                    f"DESCRIPTION: {r.description}\n"
                    "GUIDANCE: Derive your objectives, escalation steps, and actions strictly "
                    f"from the Exit Plan ({self.exit_plan.title}) and Contract ({contract_title}).\n"
                    f"EXIT PLAN SECTIONS: {plan_headings}"
                )

        for s in self.scenario.supporting_roles:
            if s.role == role_name:
                objectives = "; ".join(s.objectives)
                return (
                    f"ROLE: {s.role}\n"
                    "CATEGORY: Supporting Role\n"
                    f"PROFILE: {s.profile}\n"
                    f"OBJECTIVES: {objectives}\n"
                    f"INSTRUCTIONS: {s.instructions}\n"
                    f"REFERENCE EXIT PLAN ({self.exit_plan.title}) SECTIONS: {plan_headings}\n"
                    f"REFERENCE CONTRACT: {contract_title}"
                )

        raise ValueError(f"Unknown role: {role_name}")

    def run_tick(
        self,
        tick: EventTick,
        human_callback: HumanInputCallback | None = None,
    ) -> OutcomeRecord:
        """Execute a single scenario tick across human and AI roles."""
        self.state.status = "RUNNING"
        self.state.current_tick = tick.tick
        self.logger.log_system(
            tick.tick,
            f"Starting {tick.label}",
            {"sim_timestamp": tick.timestamp.isoformat(), "cif_status": self.state.cif_status},
        )

        # Public briefing visible to all roles (orchestrator_only_info is withheld)
        briefing = InteractionMessage(
            tick=tick.tick,
            turn=0,
            sim_timestamp=tick.timestamp,
            sender="Orchestrator",
            recipients=["ALL"],
            content=f"[{tick.label}] {tick.public_info}",
        )
        self.logger.log_interaction(briefing)

        turn = 1
        tick_messages: list[InteractionMessage] = [briefing]

        for assignment in self.state.role_assignments:
            if turn > self.config.max_turns_per_tick:
                break

            if assignment.controller == "human":
                if human_callback is not None:
                    response_text = human_callback(assignment.role_name, tick, tick_messages)
                else:
                    response_text = (
                        f"[{assignment.role_name} - Human] Acknowledged '{tick.label}'. "
                        "Coordinating response per Exit Plan RACI."
                    )
                msg = InteractionMessage(
                    tick=tick.tick,
                    turn=turn,
                    sim_timestamp=tick.timestamp,
                    sender=assignment.role_name,
                    recipients=["ALL"],
                    content=response_text,
                )
            else:
                system_prompt = self.build_role_system_prompt(assignment.role_name)
                transcript = "\n".join(f"{m.sender}: {m.content}" for m in tick_messages)
                agent_out = self.llm.generate_structured(
                    system_prompt=system_prompt,
                    messages=[LLMMessage(role="user", content=transcript)],
                    response_model=AgentTurnOutput,
                    temperature=self.config.temperature,
                )
                msg = InteractionMessage(
                    tick=tick.tick,
                    turn=turn,
                    sim_timestamp=tick.timestamp,
                    sender=assignment.role_name,
                    recipients=agent_out.addressed_to,
                    content=agent_out.message,
                    referenced_plan_sections=agent_out.referenced_sections,
                )

            self.logger.log_interaction(msg)
            tick_messages.append(msg)
            turn += 1

        # Record structured tick finding, assumption check, and outcome
        self.logger.log_finding(
            Finding(
                tick=tick.tick,
                category="Coordination & Plan Execution",
                severity="MEDIUM",
                summary=f"Completed tick '{tick.label}' with {len(tick_messages) - 1} role actions.",
                evidence_event_ids=[m.event_id for m in tick_messages[1:]],
                plan_section_ref="2.2 Rollen & Verantwoordelijkheden (RACI)",
            )
        )

        if tick.orchestrator_only_info:
            self.logger.log_assumption(
                AssumptionCheck(
                    tick=tick.tick,
                    statement=f"Provider/operational readiness during {tick.label}",
                    status="CHALLENGED",
                    notes=f"Hidden stressor active: {tick.orchestrator_only_info}",
                    evidence_event_ids=[briefing.event_id],
                )
            )

        outcome = OutcomeRecord(
            tick=tick.tick,
            decision=f"Tick {tick.tick} actions logged across {len(self.state.role_assignments)} roles.",
            decided_by="War Room",
            cif_status_after=self.state.cif_status,
            notes=f"Suggested follow-up inject available: {len(tick.inject_suggestions)}",
        )
        self.logger.log_outcome(outcome)
        self.logger.save_state(self.state)
        return outcome

    def run_all_ticks(self, human_callback: HumanInputCallback | None = None) -> SimulationState:
        """Execute every tick in the scenario timeline sequentially."""
        for tick in self.scenario.event_timeline:
            self.run_tick(tick, human_callback=human_callback)

        self.state.status = "COMPLETED"
        self.logger.log_system(self.state.current_tick, "Simulation completed.")
        self.logger.save_state(self.state)
        return self.state
