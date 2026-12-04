"""Simulation orchestration engine coordinating ticks, roles, exit-plan grounding, and logging."""

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from exit_simulator.config import SimulatorConfig
from exit_simulator.llm.base import AgentTurnOutput, LLMMessage, LLMProvider
from exit_simulator.logging.sim_logger import SimulationLogger
from exit_simulator.models.exit_plan import ContractDocument, ExitPlanDocument, PlanAssumption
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
SimulationEventObserver = Callable[[str, int, dict[str, Any]], None]


def suggest_plan_to_scenario_mappings(
    exit_plan: ExitPlanDocument,
    scenario: Scenario,
    config: SimulatorConfig | None = None,
) -> dict[str, str]:
    """Suggest Exit Plan role -> Scenario role mappings using aliases and scenario overrides."""
    cfg = config or SimulatorConfig()
    scenario_roles_by_lower = {name.lower(): name for name in scenario.all_role_names()}

    # Build reverse alias lookup: alias_lower -> scenario_role_name
    alias_to_scenario: dict[str, str] = {}
    for canonical_role, aliases in cfg.role_aliases.items():
        target = scenario_roles_by_lower.get(canonical_role.lower())
        if target:
            alias_to_scenario[canonical_role.lower()] = target
            for alias in aliases:
                alias_to_scenario[alias.lower()] = target

    # Also allow scenario roles themselves as direct matches
    for low_name, exact_name in scenario_roles_by_lower.items():
        alias_to_scenario.setdefault(low_name, exact_name)

    mappings: dict[str, str] = {}
    for plan_role in exit_plan.discover_role_names():
        low = plan_role.lower()
        if low in alias_to_scenario:
            mappings[plan_role] = alias_to_scenario[low]
            continue
        # Substring fallback
        for alias_low, target in alias_to_scenario.items():
            if len(alias_low) >= 4 and (alias_low in low or low in alias_low):
                mappings[plan_role] = target
                break

    # Apply explicit overrides from scenario and config
    for src_dict in (scenario.role_mappings, cfg.role_mapping_overrides):
        for plan_role, target_role in src_dict.items():
            if target_role in scenario.all_role_names():
                mappings[plan_role] = target_role

    return mappings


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
        role_mappings: dict[str, str] | None = None,
        role_enrichments: dict[str, dict[str, Any]] | None = None,
        include_unmapped_plan_roles: bool = False,
        event_observer: SimulationEventObserver | None = None,
    ) -> None:
        self.scenario = scenario
        self.exit_plan = exit_plan
        self.contract = contract
        self.llm = llm_provider
        self.config = config or SimulatorConfig()
        self.role_enrichments = role_enrichments or {}
        self.event_observer = event_observer

        self.plan_to_scenario_map = suggest_plan_to_scenario_mappings(
            exit_plan, scenario, self.config
        )
        if role_mappings:
            self.plan_to_scenario_map.update(role_mappings)

        timestamp_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.run_id = run_id or f"{timestamp_slug}_{scenario.id}"
        self.run_dir = Path(self.config.runs_dir) / self.run_dir_name(self.run_id)
        self.logger = SimulationLogger(self.run_dir)

        assignments = self._build_role_assignments(
            human_roles=human_roles,
            include_unmapped_plan_roles=include_unmapped_plan_roles,
        )
        self.state = SimulationState(
            run_id=self.run_id,
            scenario_id=scenario.id,
            status="INITIALIZED",
            current_tick=0,
            cif_status=scenario.setting_the_scene.initial_state.cif_status,
            role_assignments=assignments,
        )
        self.logger.save_state(self.state)

    def _emit_event(self, event_type: str, tick: int, payload: dict[str, Any]) -> None:
        """Notify an attached external observer (such as the Unity bridge) of simulation events."""
        if self.event_observer is not None:
            self.event_observer(event_type, tick, payload)

    @staticmethod
    def run_dir_name(run_id: str) -> str:
        return run_id.replace("/", "_")

    def _mapped_plan_roles_for(self, scenario_role: str) -> list[str]:
        mapped = [
            plan_role
            for plan_role, target in self.plan_to_scenario_map.items()
            if target.lower() == scenario_role.lower()
        ]
        for alias in self.config.role_aliases.get(scenario_role, []):
            if alias not in mapped:
                mapped.append(alias)
        return mapped

    def _build_role_assignments(
        self,
        human_roles: list[str],
        include_unmapped_plan_roles: bool = False,
    ) -> list[RoleAssignment]:
        human_set = {role.strip().lower() for role in human_roles}
        assignments: list[RoleAssignment] = []

        for r in self.scenario.responsible_roles:
            ctrl = "human" if r.role.lower() in human_set else "agent"
            enrichment = self.role_enrichments.get(r.role, {})
            assignments.append(
                RoleAssignment(
                    role_name=r.role,
                    category="responsible",
                    controller=ctrl,
                    mapped_plan_roles=self._mapped_plan_roles_for(r.role),
                    character_profile=enrichment.get("profile") or r.profile,
                    enrichment_objectives=enrichment.get("objectives") or list(r.objectives),
                    enrichment_instructions=enrichment.get("instructions") or r.instructions,
                )
            )

        for s in self.scenario.supporting_roles:
            ctrl = "human" if s.role.lower() in human_set else "agent"
            enrichment = self.role_enrichments.get(s.role, {})
            assignments.append(
                RoleAssignment(
                    role_name=s.role,
                    category="supporting",
                    controller=ctrl,
                    mapped_plan_roles=self._mapped_plan_roles_for(s.role),
                    character_profile=enrichment.get("profile") or s.profile,
                    enrichment_objectives=enrichment.get("objectives") or list(s.objectives),
                    enrichment_instructions=enrichment.get("instructions") or s.instructions,
                )
            )

        if include_unmapped_plan_roles:
            mapped_low = {k.lower() for k in self.plan_to_scenario_map}
            existing_low = {a.role_name.lower() for a in assignments}
            for plan_role in self.exit_plan.discover_role_names():
                if plan_role.lower() in mapped_low or plan_role.lower() in existing_low:
                    continue
                ctrl = "human" if plan_role.lower() in human_set else "agent"
                enrichment = self.role_enrichments.get(plan_role, {})
                assignments.append(
                    RoleAssignment(
                        role_name=plan_role,
                        category="exit_plan",
                        controller=ctrl,
                        mapped_plan_roles=[plan_role],
                        character_profile=enrichment.get("profile"),
                        enrichment_objectives=enrichment.get("objectives", []),
                        enrichment_instructions=enrichment.get("instructions", ""),
                    )
                )

        return assignments

    def _get_assignment(self, role_name: str) -> RoleAssignment | None:
        for assignment in self.state.role_assignments:
            if assignment.role_name == role_name:
                return assignment
        return None

    def _contract_snippets_for_role(self, role_name: str) -> list[str]:
        if not self.contract or not self.contract.structured_clauses:
            return []
        low = role_name.lower()
        keywords = ["exit", "transition", "data"]
        if "legal" in low or "contract" in low:
            keywords = ["termination", "sla", "step-in", "transition", "audit", "liability"]
        elif "security" in low:
            keywords = ["security", "data", "audit", "encrypt"]
        elif "process" in low or "bcm" in low or "cif" in low:
            keywords = ["sla", "rto", "step-in", "availability"]

        matched: list[str] = []
        seen_ids: set[str] = set()
        for kw in keywords:
            for clause in self.contract.find_clauses(kw):
                if clause.clause_id not in seen_ids:
                    seen_ids.add(clause.clause_id)
                    ref = f" [{clause.referenced_clause}]" if clause.referenced_clause else ""
                    matched.append(f"{clause.clause_id} {clause.title}{ref}: {clause.text[:220]}")
                if len(matched) >= 4:
                    return matched
        return matched

    def build_role_system_prompt(self, role_name: str) -> str:
        """Build a role-scoped prompt grounded in the Exit Plan & Contract without orchestrator_only_info."""
        assignment = self._get_assignment(role_name)
        aliases = assignment.mapped_plan_roles if assignment else self._mapped_plan_roles_for(role_name)
        plan_ctx = self.exit_plan.get_role_context(role_name, aliases=aliases)

        lines = [
            f"ROLE: {role_name}",
            f"CATEGORY: {assignment.category if assignment else 'unknown'}",
            f"SCENARIO: {self.scenario.title}",
            f"EXIT PLAN: {self.exit_plan.title} (lang={self.exit_plan.language})",
        ]

        if self.exit_plan.cif_profile:
            cif = self.exit_plan.cif_profile
            lines.append(
                f"CIF: {cif.name or 'Payments'} | Impact Tolerance: "
                f"{cif.impact_tolerance_hours or 'unspecified'} hours"
            )

        # Scenario role definition & character profile enrichment
        for r in self.scenario.responsible_roles:
            if r.role == role_name:
                lines.append(f"RESPONSIBLE ROLE DESCRIPTION: {r.description}")
                lines.append(
                    "GUIDANCE: Derive objectives, escalation steps, and actions strictly from the Exit Plan and Contract."
                )
        for s in self.scenario.supporting_roles:
            if s.role == role_name:
                lines.append(f"PROFILE: {s.profile}")
                if s.objectives:
                    lines.append(f"OBJECTIVES: {'; '.join(s.objectives)}")
                if s.instructions:
                    lines.append(f"INSTRUCTIONS: {s.instructions}")

        if assignment and assignment.character_profile:
            lines.append(f"CHARACTER PROFILE ENRICHMENT: {assignment.character_profile}")
        if assignment and assignment.enrichment_objectives:
            lines.append(f"ENRICHED OBJECTIVES: {'; '.join(assignment.enrichment_objectives)}")
        if assignment and assignment.enrichment_instructions:
            lines.append(f"ENRICHED INSTRUCTIONS: {assignment.enrichment_instructions}")

        if plan_ctx["raci_duties"]:
            duties = "; ".join(
                f"{d['activity']} ({d['raci']} as {d['plan_role']})"
                for d in plan_ctx["raci_duties"][:8]
            )
            lines.append(f"RACI DUTIES: {duties}")
        if plan_ctx["owned_triggers"]:
            triggers = "; ".join(
                f"{t.name}: {t.threshold}" for t in plan_ctx["owned_triggers"][:5]
            )
            lines.append(f"MONITORED EXIT TRIGGERS: {triggers}")
        if plan_ctx["bcm_tasks"]:
            bcm = "; ".join(
                f"[{m.priority}] {m.action} ({m.timeframe})" for m in plan_ctx["bcm_tasks"][:5]
            )
            lines.append(f"BCM MEASURES: {bcm}")
        if plan_ctx["escalations"]:
            esc = "; ".join(
                f"{e.level}: {e.from_role} -> {e.to_role} ({e.condition})"
                for e in plan_ctx["escalations"]
            )
            lines.append(f"ESCALATION PATHS: {esc}")

        contract_snippets = self._contract_snippets_for_role(role_name)
        if contract_snippets:
            lines.append("RELEVANT CONTRACT CLAUSES:")
            lines.extend(f"- {snippet}" for snippet in contract_snippets)

        lines.append(
            "EXPRESSIVE CUES: Set 'emotion' and 'gesture' to fit your role's tone, and optionally set "
            "'scripted_action' if triggering a visual scene cue."
        )

        return "\n".join(lines)

    def _match_relevant_assumptions(self, tick: EventTick) -> list[PlanAssumption]:
        """Match Exit Plan assumptions relevant to the tick's stressors."""
        if not self.exit_plan.assumptions:
            return []
        haystack = f"{tick.public_info} {tick.orchestrator_only_info}".lower()
        keyword_map = {
            "A1": ("cooperat", "delay", "stalling", "reallocation", "kennis"),
            "A2": ("api", "offline", "stop", "rate limit", "certificate"),
            "A3": ("backup", "corrupt", "audit log", "data", "vault", "unrecoverable"),
            "A4": ("paystream", "onboard", "mapping", "xml", "iso20022"),
            "A5": ("fallback", "sepa", "capacity", "batch"),
            "A6": ("sick", "engineer", "resign", "personeel"),
            "A7": ("legal", "step-in", "jurisdiction", "insolvency", "fee"),
        }
        matched: list[PlanAssumption] = []
        for assumption in self.exit_plan.assumptions:
            aid = (assumption.assumption_id or "").upper()
            kws = keyword_map.get(aid, ())
            if any(kw in haystack for kw in kws):
                matched.append(assumption)
        return matched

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

        briefing = InteractionMessage(
            tick=tick.tick,
            turn=0,
            sim_timestamp=tick.timestamp,
            sender="Orchestrator",
            recipients=["ALL"],
            content=f"[{tick.label}] {tick.public_info}",
        )
        self.logger.log_interaction(briefing)
        self._emit_event(
            "tick.start",
            tick.tick,
            {
                "label": tick.label,
                "sim_timestamp": tick.timestamp.isoformat(),
                "public_info": tick.public_info,
                "cif_status": self.state.cif_status,
                "scripted_actions": list(tick.scripted_actions),
            },
        )
        for action_id in tick.scripted_actions:
            self._emit_event(
                "scripted_action.trigger",
                tick.tick,
                {"action_id": action_id, "source": "scenario_tick"},
            )

        turn = 1
        tick_messages: list[InteractionMessage] = [briefing]

        for assignment in self.state.role_assignments:
            if turn > self.config.max_turns_per_tick:
                break

            if assignment.controller == "human":
                self._emit_event(
                    "human.prompt_turn",
                    tick.tick,
                    {
                        "role_name": assignment.role_name,
                        "label": tick.label,
                        "public_info": tick.public_info,
                    },
                )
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
                    emotion="neutral",
                    gesture="explain",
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
                    emotion=agent_out.emotion,
                    gesture=agent_out.gesture,
                    scripted_action=agent_out.scripted_action,
                )

            self.logger.log_interaction(msg)
            tick_messages.append(msg)
            self._emit_event(
                "avatar.speak",
                tick.tick,
                {
                    "message_id": msg.event_id,
                    "role_name": msg.sender,
                    "controller": assignment.controller,
                    "text": msg.content,
                    "emotion": msg.emotion or "neutral",
                    "gesture": msg.gesture or "explain",
                    "look_at": msg.recipients,
                    "referenced_sections": msg.referenced_plan_sections,
                    "scripted_action": msg.scripted_action,
                    "wait_for_ack": assignment.controller == "agent",
                },
            )
            if msg.scripted_action:
                self._emit_event(
                    "scripted_action.trigger",
                    tick.tick,
                    {"action_id": msg.scripted_action, "source": msg.sender},
                )
            turn += 1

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

        matched_assumptions = self._match_relevant_assumptions(tick)
        if matched_assumptions:
            for item in matched_assumptions:
                self.logger.log_assumption(
                    AssumptionCheck(
                        assumption_id=item.assumption_id,
                        tick=tick.tick,
                        statement=item.statement,
                        status="CHALLENGED" if tick.orchestrator_only_info else "ASSUMED",
                        notes=(
                            f"Fallback: {item.fallback_action}"
                            if item.fallback_action
                            else tick.orchestrator_only_info
                        ),
                        evidence_event_ids=[briefing.event_id],
                    )
                )
        elif tick.orchestrator_only_info:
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
        self._emit_event(
            "scene.load",
            0,
            {
                "scene_name": self.scenario.unity_scene or "WarRoom",
                "scenario_id": self.scenario.id,
                "scenario_title": self.scenario.title,
                "cif_status": self.state.cif_status,
                "roles": [
                    {
                        "role_name": a.role_name,
                        "category": a.category,
                        "controller": a.controller,
                        "character_profile": a.character_profile or "",
                    }
                    for a in self.state.role_assignments
                ],
            },
        )
        for tick in self.scenario.event_timeline:
            self.run_tick(tick, human_callback=human_callback)

        self.state.status = "COMPLETED"
        self.logger.log_system(self.state.current_tick, "Simulation completed.")
        self.logger.save_state(self.state)
        self._emit_event(
            "simulation.complete",
            self.state.current_tick,
            {"run_id": self.run_id, "status": self.state.status, "cif_status": self.state.cif_status},
        )
        return self.state
