"""Loaders for YAML/JSON scenarios and TXT/MD/PDF exit plans and contracts."""

import json
import re
import shutil
import subprocess
from pathlib import Path
import yaml

from exit_simulator.ingestion.parsers import parse_contract_clauses, parse_exit_plan_metadata
from exit_simulator.llm.base import LLMMessage, LLMProvider
from exit_simulator.models.evaluation import ToEEvaluation
from exit_simulator.models.exit_plan import (
    ContractDocument,
    ExitPlanDocument,
    ExtractedExitPlanMetadata,
)
from exit_simulator.models.scenario import Scenario

SECTION_HEADING_RE = re.compile(
    r"^(DEEL\s+\d+.*|PART\s+\d+.*|BIJLAGE\s+[A-Z0-9]+.*|\d+\.\d+\s+.*|\d+\.\s+[A-Z][^\n]{2,80}|#{1,3}\s+.+)$",
    re.MULTILINE,
)
CLAUSE_HEADING_RE = re.compile(r"^(\d+\.\s+[A-Z][A-Z0-9 ,&-]+)$", re.MULTILINE)


def _read_document_text(path: Path) -> str:
    """Read text from .txt, .md, or .pdf (using pypdf if installed, else pdftotext)."""
    if not path.exists():
        raise FileNotFoundError(f"Document not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text = ""
        try:
            from pypdf import PdfReader  # type: ignore[import-not-found]

            reader = PdfReader(str(path))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            pdftotext_bin = shutil.which("pdftotext")
            if not pdftotext_bin:
                raise RuntimeError(
                    "PDF ingestion requires either 'pypdf' (`pip install exit-simulator[pdf]`) "
                    "or the system 'pdftotext' utility."
                )
            result = subprocess.run(
                [pdftotext_bin, "-layout", str(path), "-"],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            text = result.stdout
        return text.replace("\r\n", "\n").replace("\f", "\n")

    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def _split_sections(raw_text: str, pattern: re.Pattern[str]) -> dict[str, str]:
    """Split a document into heading -> body sections using a regex heading pattern."""
    matches = list(pattern.finditer(raw_text))
    if not matches:
        return {"full_document": raw_text.strip()}

    sections: dict[str, str] = {}
    for idx, match in enumerate(matches):
        heading = match.group(1).strip().lstrip("# ").strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw_text)
        # Preserve horizontal indentation on the first line so fixed-width tables stay aligned.
        body_lines = raw_text[start:end].splitlines()
        while body_lines and (not body_lines[0].strip() or set(body_lines[0].strip()) <= {"=", "-"}):
            body_lines.pop(0)
        while body_lines and (not body_lines[-1].strip() or set(body_lines[-1].strip()) <= {"=", "-"}):
            body_lines.pop()
        body = "\n".join(body_lines)
        if body.strip():
            sections[heading] = body
    return sections


def _detect_language(text: str) -> str:
    """Lightweight heuristic to tag English vs Dutch exit plan documents."""
    sample = text[:4000].lower()
    nl_markers = (
        "deel ",
        "inleiding",
        "documentbeheer",
        "bijlage",
        "verantwoordelijk",
        "beschikbaarheid",
        "aanname",
        "continuïteit",
        "toezichthouder",
    )
    if sum(marker in sample for marker in nl_markers) >= 3:
        return "nl"
    return "en"


def enrich_exit_plan_with_llm(
    plan: ExitPlanDocument,
    llm_provider: LLMProvider,
) -> ExitPlanDocument:
    """Use an LLMProvider (e.g., OpenAI ChatGPT) to extract structured Exit Plan knowledge."""
    system_prompt = (
        "You are an expert DORA & contractual exit-plan analyst. Extract structured exit triggers, "
        "roles, RACI assignments, escalation paths, CIF disruption tolerance, assumptions, BCM measures, "
        "runbook phases, and remediation rules from the supplied Exit Plan text."
    )
    excerpt = plan.raw_text[:24000]
    extracted = llm_provider.generate_structured(
        system_prompt=system_prompt,
        messages=[LLMMessage(role="user", content=excerpt)],
        response_model=ExtractedExitPlanMetadata,
        temperature=0.0,
    )
    return plan.model_copy(
        update={
            "extraction_method": "llm",
            "cif_profile": extracted.cif_profile or plan.cif_profile,
            "triggers": extracted.triggers or plan.triggers,
            "plan_roles": extracted.plan_roles or plan.plan_roles,
            "raci_matrix": extracted.raci_matrix or plan.raci_matrix,
            "escalation_rules": extracted.escalation_rules or plan.escalation_rules,
            "assumptions": extracted.assumptions or plan.assumptions,
            "bcm_measures": extracted.bcm_measures or plan.bcm_measures,
            "runbook_phases": extracted.runbook_phases or plan.runbook_phases,
            "remediation_rules": extracted.remediation_rules or plan.remediation_rules,
        }
    )


def load_scenario(path: str | Path) -> Scenario:
    """Load and validate a YAML or JSON scenario file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Scenario file not found: {file_path}")

    raw = file_path.read_text(encoding="utf-8")
    data = json.loads(raw) if file_path.suffix.lower() == ".json" else yaml.safe_load(raw)
    return Scenario.model_validate(data)


def load_exit_plan(
    path: str | Path,
    llm_provider: LLMProvider | None = None,
    use_llm: bool = False,
) -> ExitPlanDocument:
    """Load an exit plan document, extract structured knowledge, and optionally enrich via LLM."""
    file_path = Path(path)
    raw_text = _read_document_text(file_path)
    first_non_empty = next(
        (line.strip(" =") for line in raw_text.splitlines() if line.strip(" =")),
        file_path.stem,
    )
    sections = _split_sections(raw_text, SECTION_HEADING_RE)
    meta = parse_exit_plan_metadata(sections)

    plan = ExitPlanDocument(
        title=first_non_empty,
        source_path=str(file_path),
        language=_detect_language(raw_text),
        raw_text=raw_text,
        sections=sections,
        extraction_method="deterministic",
        cif_profile=meta.cif_profile,
        triggers=meta.triggers,
        plan_roles=meta.plan_roles,
        raci_matrix=meta.raci_matrix,
        escalation_rules=meta.escalation_rules,
        assumptions=meta.assumptions,
        bcm_measures=meta.bcm_measures,
        runbook_phases=meta.runbook_phases,
        remediation_rules=meta.remediation_rules,
    )

    if use_llm and llm_provider is not None:
        return enrich_exit_plan_with_llm(plan, llm_provider)
    return plan


def load_contract(path: str | Path) -> ContractDocument:
    """Load a contract document and segment major numbered clauses and subclauses."""
    file_path = Path(path)
    raw_text = _read_document_text(file_path)
    first_non_empty = next(
        (line.strip(" =") for line in raw_text.splitlines() if line.strip(" =")),
        file_path.stem,
    )
    clauses = _split_sections(raw_text, CLAUSE_HEADING_RE)
    structured_clauses = parse_contract_clauses(clauses)
    return ContractDocument(
        title=first_non_empty,
        source_path=str(file_path),
        raw_text=raw_text,
        clauses=clauses,
        structured_clauses=structured_clauses,
    )


def load_toe_evaluation(path: str | Path) -> ToEEvaluation:
    """Load and validate a ToE evaluation JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"ToE evaluation file not found: {file_path}")
    data = json.loads(file_path.read_text(encoding="utf-8"))
    return ToEEvaluation.model_validate(data)
