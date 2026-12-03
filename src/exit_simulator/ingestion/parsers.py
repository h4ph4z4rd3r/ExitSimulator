"""Deterministic structured parsers for Exit Plans (TXT/MD/PDF) and Contracts."""

import re
from typing import Literal

from exit_simulator.models.exit_plan import (
    BcmMeasure,
    CifProfile,
    ContractClause,
    EscalationRule,
    ExitTrigger,
    ExtractedExitPlanMetadata,
    PlanAssumption,
    PlanRoleDefinition,
    RaciEntry,
    RemediationRule,
    RunbookPhase,
)

SEPARATOR_LINE_RE = re.compile(r"^\s*[─-]{2,}(?:\s+[─-]{2,})+\s*$")
RACI_ROLE_NORMALIZATION: dict[str, str] = {
    "contract owner": "Contract Owner",
    "exit mgr": "Exit Manager",
    "cif owner paym.": "CIF Owner Payments",
    "legal coun- sel": "Legal Counsel",
    "legal counsel": "Legal Counsel",
    "security lead": "Security Lead",
    "bcm mgr": "BCM Manager",
    "arch. lead": "Architecture Lead",
    "finance lead": "Finance Lead",
}


def _find_section_body(sections: dict[str, str], *prefixes_or_keywords: str) -> tuple[str, str]:
    """Return the first (heading, body) matching any keyword/prefix case-insensitively."""
    for heading, body in sections.items():
        low = heading.lower()
        if any(k.lower() in low for k in prefixes_or_keywords):
            return heading, body
    return "", ""


def _parse_dash_table(block_text: str) -> tuple[list[str], list[list[str]]]:
    """Parse a fixed-width table delimited by a Unicode '─── ───' separator line."""
    lines = block_text.splitlines()
    sep_idx = -1
    for idx, line in enumerate(lines):
        if SEPARATOR_LINE_RE.match(line):
            sep_idx = idx
            break
    if sep_idx <= 0:
        return [], []

    sep_line = lines[sep_idx]
    spans = [(m.start(), m.end()) for m in re.finditer(r"[─-]+", sep_line)]
    if not spans:
        return [], []

    def _slice_row(row_line: str) -> list[str]:
        starts: list[int] = []
        for idx, (s, _) in enumerate(spans):
            adj = s
            # Allow 1-2 chars of left-drift when a word starts right before the column dash
            if idx > 0 and adj < len(row_line):
                for delta in (1, 2):
                    pos = s - delta
                    if pos > spans[idx - 1][0] and pos < len(row_line):
                        if row_line[pos] != " " and (pos == 0 or row_line[pos - 1] == " "):
                            adj = pos
                            break
                        if row_line[pos] == " ":
                            break
            starts.append(adj)

        cells: list[str] = []
        for idx, start in enumerate(starts):
            stop = len(row_line) if idx == len(starts) - 1 else starts[idx + 1]
            if start >= len(row_line):
                cells.append("")
            else:
                cells.append(row_line[start:stop].strip())
        return cells

    # Collect up to 4 header lines directly preceding the separator
    header_start = max(0, sep_idx - 4)
    header_parts = [[] for _ in spans]
    for h_idx in range(header_start, sep_idx):
        h_line = lines[h_idx]
        if not h_line.strip():
            header_parts = [[] for _ in spans]
            continue
        row_cells = _slice_row(h_line)
        for col_i, val in enumerate(row_cells):
            if val:
                header_parts[col_i].append(val)
    headers = [" ".join(parts).strip() for parts in header_parts]

    rows: list[list[str]] = []
    for line in lines[sep_idx + 1 :]:
        if not line.strip():
            continue
        # Stop if a new sub-heading or legend line starts without tabular alignment
        if line.strip().startswith(("A =", "Analyse:", "Acceptatiecriteria", "Escalatiedrempels", "Herontwerp")):
            break
        cells = _slice_row(line)
        if not any(cells):
            continue
        # Merge continuation lines where the first column is empty
        if not cells[0] and rows:
            for col_i, val in enumerate(cells):
                if val:
                    rows[-1][col_i] = f"{rows[-1][col_i]} {val}".strip()
        else:
            rows.append(cells)

    return headers, rows


def _parse_triggers(sections: dict[str, str]) -> list[ExitTrigger]:
    heading, body = _find_section_body(sections, "exit triggers")
    if not body:
        return []

    headers, rows = _parse_dash_table(body)
    triggers: list[ExitTrigger] = []
    if headers and rows:
        for row in rows:
            name = row[0] if len(row) > 0 else ""
            threshold = row[1] if len(row) > 1 else ""
            detected_by = row[2] if len(row) > 2 else ""
            if name:
                triggers.append(
                    ExitTrigger(
                        name=name,
                        threshold=threshold,
                        detected_by=detected_by,
                        source_section=heading,
                    )
                )
        return triggers

    # Bullet list fallback (e.g., v1.0 PDF)
    for line in body.splitlines():
        clean = line.strip().lstrip("•-* ").strip()
        if clean:
            triggers.append(ExitTrigger(name=clean, source_section=heading))
    return triggers


def _normalize_raci_header(raw_header: str) -> str:
    clean = " ".join(raw_header.split())
    return RACI_ROLE_NORMALIZATION.get(clean.lower(), clean)


def _parse_roles_raci_and_escalations(
    sections: dict[str, str],
) -> tuple[list[PlanRoleDefinition], list[RaciEntry], list[EscalationRule]]:
    _, body = _find_section_body(sections, "rollen & verantwoordelijkheden")
    if not body:
        return [], [], []

    headers, rows = _parse_dash_table(body)
    raci_entries: list[RaciEntry] = []
    valid_codes: set[str] = {"A", "R", "C", "I"}

    if headers and len(headers) >= 3 and rows:
        role_headers = [_normalize_raci_header(h) for h in headers[1:]]
        for row in rows:
            activity = row[0]
            assignments: dict[str, Literal["A", "R", "C", "I"]] = {}
            for idx, role_label in enumerate(role_headers):
                raw_val = row[idx + 1].strip().upper() if idx + 1 < len(row) else ""
                if raw_val in valid_codes:
                    assignments[role_label] = raw_val  # type: ignore[assignment]
            if activity and assignments:
                raci_entries.append(RaciEntry(activity=activity, assignments=assignments))

    # Parse "Rollen:" incumbent list
    plan_roles: list[PlanRoleDefinition] = []
    in_roles_block = False
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("rollen:"):
            in_roles_block = True
            continue
        if in_roles_block:
            if not stripped or stripped.lower().startswith("escalatie"):
                in_roles_block = False
                continue
            if ":" in stripped:
                role_name, incumbent = stripped.split(":", 1)
                plan_roles.append(
                    PlanRoleDefinition(role=role_name.strip(), incumbent=incumbent.strip())
                )

    # Fallback for simple 2-column role tables (e.g., v1.0 PDF)
    if not plan_roles and not raci_entries:
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped or stripped.lower().startswith("rol "):
                continue
            parts = re.split(r"\s{2,}", stripped, maxsplit=1)
            if len(parts) == 2:
                plan_roles.append(
                    PlanRoleDefinition(role=parts[0].strip(), responsibilities=parts[1].strip())
                )

    # Parse Escalatiepad lines
    escalations: list[EscalationRule] = []
    esc_re = re.compile(
        r"^(Niveau\s+\d+|Level\s+\d+)\s*:\s*(.+?)\s*(?:→|->)\s*([^(]+?)(?:\((.+)\))?$"
    )
    for line in body.splitlines():
        m = esc_re.match(line.strip())
        if m:
            escalations.append(
                EscalationRule(
                    level=m.group(1).strip(),
                    from_role=m.group(2).strip(),
                    to_role=m.group(3).strip(),
                    condition=(m.group(4) or "").strip(),
                )
            )

    return plan_roles, raci_entries, escalations


def _parse_cif_profile(sections: dict[str, str]) -> CifProfile | None:
    _, body = _find_section_body(sections, "critical important function", "cif-continuïteit")
    if not body:
        return None

    name = ""
    subfunctions: list[str] = []
    tolerance_hours: float | None = None

    in_subfunctions = False
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("cif:"):
            name = stripped.split(":", 1)[1].strip()
        elif stripped.lower().startswith("subfuncties:"):
            in_subfunctions = True
        elif in_subfunctions and stripped.startswith(("•", "-", "*")):
            subfunctions.append(stripped.lstrip("•-* ").strip())
        elif in_subfunctions and not stripped:
            in_subfunctions = False

        tol_match = re.search(
            r"(?:verstoringstolerantie|impact tolerance|maximale tolerantie).*?:\s*([0-9]+(?:[.,][0-9]+)?)\s*(?:uur|hour|hours)",
            stripped,
            re.IGNORECASE,
        )
        if tol_match:
            tolerance_hours = float(tol_match.group(1).replace(",", "."))

    if not name and not subfunctions and tolerance_hours is None:
        return None
    return CifProfile(name=name, subfunctions=subfunctions, impact_tolerance_hours=tolerance_hours)


def _parse_assumptions(sections: dict[str, str]) -> list[PlanAssumption]:
    _, body = _find_section_body(sections, "aannames-register", "substitutie-assumpties", "assumptions")
    if not body:
        return []

    headers, rows = _parse_dash_table(body)
    assumptions: list[PlanAssumption] = []
    if headers and rows:
        for row in rows:
            assumptions.append(
                PlanAssumption(
                    assumption_id=row[0] if len(row) > 0 and row[0] else None,
                    statement=row[1] if len(row) > 1 else "",
                    applicable_scenarios=row[2] if len(row) > 2 else "",
                    failure_conditions=row[3] if len(row) > 3 else "",
                    fallback_action=row[4] if len(row) > 4 else "",
                )
            )
        return assumptions

    for idx, line in enumerate(body.splitlines(), start=1):
        clean = line.strip().lstrip("•-* ").strip()
        if clean:
            assumptions.append(PlanAssumption(assumption_id=f"A{idx}", statement=clean))
    return assumptions


def _parse_bcm_measures(sections: dict[str, str]) -> list[BcmMeasure]:
    _, body = _find_section_body(sections, "bcm-maatregelen", "bcm measures")
    if not body:
        return []

    headers, rows = _parse_dash_table(body)
    measures: list[BcmMeasure] = []
    if headers and rows:
        for row in rows:
            measures.append(
                BcmMeasure(
                    priority=row[0] if len(row) > 0 else "",
                    action=row[1] if len(row) > 1 else "",
                    timeframe=row[2] if len(row) > 2 else "",
                    responsible_role=row[3] if len(row) > 3 else "",
                )
            )
    return measures


def _parse_runbook_phases(sections: dict[str, str]) -> list[RunbookPhase]:
    phases: list[RunbookPhase] = []
    phase_re = re.compile(r"^(\d+\.\d+)\s+(FASE\s+\d+.*)$", re.IGNORECASE)
    for heading, body in sections.items():
        m = phase_re.match(heading.strip())
        if not m:
            continue
        steps = [
            line.strip()
            for line in body.splitlines()
            if line.strip().lower().startswith(("stap ", "step "))
        ]
        phases.append(RunbookPhase(phase_id=m.group(1), name=m.group(2).strip(), steps=steps))
    return phases


def _parse_remediation_rules(sections: dict[str, str]) -> list[RemediationRule]:
    _, body = _find_section_body(sections, "remediation", "herontwerp")
    if not body:
        return []

    headers, rows = _parse_dash_table(body)
    rules: list[RemediationRule] = []
    if headers and rows:
        for row in rows:
            timeframe_str = row[2] if len(row) > 2 else ""
            days_match = re.search(r"(\d+)\s*(?:dagen|days)", timeframe_str, re.IGNORECASE)
            rules.append(
                RemediationRule(
                    outcome_trigger=row[0] if len(row) > 0 else "",
                    action=row[1] if len(row) > 1 else "",
                    timeframe_days=int(days_match.group(1)) if days_match else None,
                    owner_role=row[3] if len(row) > 3 else "",
                )
            )
    return rules


def parse_exit_plan_metadata(sections: dict[str, str]) -> ExtractedExitPlanMetadata:
    """Extract structured Exit Plan knowledge from segmented sections."""
    plan_roles, raci_matrix, escalation_rules = _parse_roles_raci_and_escalations(sections)
    return ExtractedExitPlanMetadata(
        cif_profile=_parse_cif_profile(sections),
        triggers=_parse_triggers(sections),
        plan_roles=plan_roles,
        raci_matrix=raci_matrix,
        escalation_rules=escalation_rules,
        assumptions=_parse_assumptions(sections),
        bcm_measures=_parse_bcm_measures(sections),
        runbook_phases=_parse_runbook_phases(sections),
        remediation_rules=_parse_remediation_rules(sections),
    )


def parse_contract_clauses(clauses: dict[str, str]) -> list[ContractClause]:
    """Extract numbered subclauses (e.g. '1.1 ...' and '7.5 Transition Assistance (Clause 14.1)') from contract sections."""
    subclause_re = re.compile(r"^(\d+\.\d+)\s+(.+)$")
    titled_re = re.compile(r"^([^:]{2,70}):\s*(.+)$")
    ref_re = re.compile(r"\((Clause\s+[0-9.]+)\)", re.IGNORECASE)

    structured: list[ContractClause] = []
    for parent_heading, body in clauses.items():
        current: ContractClause | None = None
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            m = subclause_re.match(stripped)
            if m:
                if current is not None:
                    structured.append(current)
                clause_id = m.group(1)
                rest = m.group(2).strip()
                titled = titled_re.match(rest)
                if titled:
                    title_part = titled.group(1).strip()
                    body_part = titled.group(2).strip()
                else:
                    title_part = parent_heading
                    body_part = rest
                ref_match = ref_re.search(title_part)
                current = ContractClause(
                    clause_id=clause_id,
                    title=title_part,
                    text=body_part,
                    parent_section=parent_heading,
                    referenced_clause=ref_match.group(1) if ref_match else None,
                )
            elif current is not None:
                current.text = f"{current.text} {stripped}".strip()
        if current is not None:
            structured.append(current)
    return structured
