"""Pydantic models for ingested exit plan and contract documents."""

from typing import Any, Literal
from pydantic import BaseModel, Field


class ExitTrigger(BaseModel):
    """Measurable exit trigger defined in the Exit Plan."""

    name: str
    threshold: str = ""
    detected_by: str = ""
    source_section: str = ""


class PlanRoleDefinition(BaseModel):
    """Role described in the Exit Plan with optional incumbent and summary."""

    role: str
    incumbent: str | None = None
    responsibilities: str = ""


class RaciEntry(BaseModel):
    """Single activity row in the Exit Plan RACI matrix."""

    activity: str
    assignments: dict[str, Literal["A", "R", "C", "I"]] = Field(default_factory=dict)


class EscalationRule(BaseModel):
    """Escalation path defined in the Exit Plan."""

    level: str
    from_role: str
    to_role: str
    condition: str = ""


class CifProfile(BaseModel):
    """Critical Important Function (CIF) profile and disruption tolerance."""

    name: str = ""
    subfunctions: list[str] = Field(default_factory=list)
    impact_tolerance_hours: float | None = None


class PlanAssumption(BaseModel):
    """Assumption from the Exit Plan Assumptions Register."""

    assumption_id: str | None = None
    statement: str
    applicable_scenarios: str = ""
    failure_conditions: str = ""
    fallback_action: str = ""


class BcmMeasure(BaseModel):
    """Sequenced Business Continuity Management measure."""

    priority: str
    action: str
    timeframe: str = ""
    responsible_role: str = ""


class RunbookPhase(BaseModel):
    """Operational exit runbook phase and its steps."""

    phase_id: str
    name: str
    steps: list[str] = Field(default_factory=list)


class RemediationRule(BaseModel):
    """Mandatory remediation rule from ToE Readiness."""

    outcome_trigger: str
    action: str
    timeframe_days: int | None = None
    owner_role: str = ""


class ContractClause(BaseModel):
    """Individual numbered clause or subclause extracted from a Contract."""

    clause_id: str
    title: str
    text: str
    parent_section: str = ""
    referenced_clause: str | None = None


class ExtractedExitPlanMetadata(BaseModel):
    """Structured subset used for both deterministic parsing and LLM-assisted extraction."""

    cif_profile: CifProfile | None = None
    triggers: list[ExitTrigger] = Field(default_factory=list)
    plan_roles: list[PlanRoleDefinition] = Field(default_factory=list)
    raci_matrix: list[RaciEntry] = Field(default_factory=list)
    escalation_rules: list[EscalationRule] = Field(default_factory=list)
    assumptions: list[PlanAssumption] = Field(default_factory=list)
    bcm_measures: list[BcmMeasure] = Field(default_factory=list)
    runbook_phases: list[RunbookPhase] = Field(default_factory=list)
    remediation_rules: list[RemediationRule] = Field(default_factory=list)


class ExitPlanDocument(BaseModel):
    """Structured representation of an ingested exit plan."""

    title: str
    source_path: str
    language: str = "unknown"
    raw_text: str
    sections: dict[str, str] = Field(default_factory=dict)
    extraction_method: str = "deterministic"

    cif_profile: CifProfile | None = None
    triggers: list[ExitTrigger] = Field(default_factory=list)
    plan_roles: list[PlanRoleDefinition] = Field(default_factory=list)
    raci_matrix: list[RaciEntry] = Field(default_factory=list)
    escalation_rules: list[EscalationRule] = Field(default_factory=list)
    assumptions: list[PlanAssumption] = Field(default_factory=list)
    bcm_measures: list[BcmMeasure] = Field(default_factory=list)
    runbook_phases: list[RunbookPhase] = Field(default_factory=list)
    remediation_rules: list[RemediationRule] = Field(default_factory=list)

    def find_sections(self, keyword: str) -> dict[str, str]:
        """Return sections whose heading or content matches a case-insensitive keyword."""
        needle = keyword.lower()
        return {
            heading: body
            for heading, body in self.sections.items()
            if needle in heading.lower() or needle in body.lower()
        }

    def discover_role_names(self) -> list[str]:
        """Return deduplicated role names discovered in RACI, plan_roles, BCM, and escalation."""
        seen: dict[str, str] = {}
        candidates: list[str] = []
        candidates.extend(r.role for r in self.plan_roles)
        for row in self.raci_matrix:
            candidates.extend(row.assignments.keys())
        candidates.extend(m.responsible_role for m in self.bcm_measures if m.responsible_role)
        for esc in self.escalation_rules:
            candidates.extend([esc.from_role, esc.to_role])

        for name in candidates:
            clean = name.strip()
            if clean and clean.lower() not in seen:
                seen[clean.lower()] = clean
        return list(seen.values())

    def get_role_context(
        self,
        role_name: str,
        aliases: list[str] | None = None,
    ) -> dict[str, Any]:
        """Collect RACI duties, triggers, escalations, and BCM measures matching a role."""
        match_names = {role_name.strip().lower()}
        if aliases:
            match_names.update(a.strip().lower() for a in aliases if a.strip())

        def _matches(candidate: str) -> bool:
            c = candidate.strip().lower()
            return c in match_names or any(m in c or c in m for m in match_names if len(m) >= 3)

        raci_duties = []
        for entry in self.raci_matrix:
            for col_role, code in entry.assignments.items():
                if _matches(col_role):
                    raci_duties.append({"activity": entry.activity, "raci": code, "plan_role": col_role})

        owned_triggers = [t for t in self.triggers if t.detected_by and _matches(t.detected_by)]
        escalations = [
            e for e in self.escalation_rules if _matches(e.from_role) or _matches(e.to_role)
        ]
        bcm_tasks = [m for m in self.bcm_measures if m.responsible_role and _matches(m.responsible_role)]
        role_defs = [r for r in self.plan_roles if _matches(r.role)]

        return {
            "role_definitions": role_defs,
            "raci_duties": raci_duties,
            "owned_triggers": owned_triggers,
            "escalations": escalations,
            "bcm_tasks": bcm_tasks,
        }

    def get_assumptions_for_scenario(self, scenario_tag: str | None = None) -> list[PlanAssumption]:
        """Filter assumptions by scenario letter/tag (e.g. 'A', 'B', 'C') if provided."""
        if not scenario_tag:
            return list(self.assumptions)
        tag = scenario_tag.strip().upper()
        return [
            a
            for a in self.assumptions
            if not a.applicable_scenarios
            or "ALLE" in a.applicable_scenarios.upper()
            or "ALL" in a.applicable_scenarios.upper()
            or tag in a.applicable_scenarios.upper()
        ]


class ContractDocument(BaseModel):
    """Structured representation of an ingested contract."""

    title: str
    source_path: str
    raw_text: str
    clauses: dict[str, str] = Field(default_factory=dict)
    structured_clauses: list[ContractClause] = Field(default_factory=list)

    def find_clauses(self, keyword: str) -> list[ContractClause]:
        """Return structured clauses matching a keyword in title, text, or clause reference."""
        needle = keyword.lower()
        return [
            c
            for c in self.structured_clauses
            if needle in c.title.lower()
            or needle in c.text.lower()
            or (c.referenced_clause and needle in c.referenced_clause.lower())
        ]
