"""Loaders for YAML/JSON scenarios and TXT/MD/PDF exit plans and contracts."""

import json
import re
from pathlib import Path
import yaml

from exit_simulator.models.evaluation import ToEEvaluation
from exit_simulator.models.exit_plan import ContractDocument, ExitPlanDocument
from exit_simulator.models.scenario import Scenario

SECTION_HEADING_RE = re.compile(r"^(DEEL\s+\d+.*|\d+\.\d+\s+.*)$", re.MULTILINE)
CLAUSE_HEADING_RE = re.compile(r"^(\d+\.\s+[A-Z][A-Z0-9 ,&-]+)$", re.MULTILINE)


def _read_document_text(path: Path) -> str:
    """Read text from .txt, .md, or .pdf (when pypdf is installed)."""
    if not path.exists():
        raise FileNotFoundError(f"Document not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "PDF ingestion requires optional dependency 'pypdf'. "
                "Install with `pip install exit-simulator[pdf]` or supply a .txt/.md file."
            ) from exc
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    return path.read_text(encoding="utf-8")


def _split_sections(raw_text: str, pattern: re.Pattern[str]) -> dict[str, str]:
    """Split a document into heading -> body sections using a regex heading pattern."""
    matches = list(pattern.finditer(raw_text))
    if not matches:
        return {"full_document": raw_text.strip()}

    sections: dict[str, str] = {}
    for idx, match in enumerate(matches):
        heading = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw_text)
        body = raw_text[start:end].strip(" =\n\r\t-")
        if body:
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


def load_scenario(path: str | Path) -> Scenario:
    """Load and validate a YAML or JSON scenario file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Scenario file not found: {file_path}")

    raw = file_path.read_text(encoding="utf-8")
    data = json.loads(raw) if file_path.suffix.lower() == ".json" else yaml.safe_load(raw)
    return Scenario.model_validate(data)


def load_exit_plan(path: str | Path) -> ExitPlanDocument:
    """Load an exit plan document and segment it into structured sections."""
    file_path = Path(path)
    raw_text = _read_document_text(file_path)
    first_non_empty = next((line.strip(" =") for line in raw_text.splitlines() if line.strip(" =")), file_path.stem)
    sections = _split_sections(raw_text, SECTION_HEADING_RE)
    return ExitPlanDocument(
        title=first_non_empty,
        source_path=str(file_path),
        language=_detect_language(raw_text),
        raw_text=raw_text,
        sections=sections,
    )


def load_contract(path: str | Path) -> ContractDocument:
    """Load a contract document and segment major numbered clauses."""
    file_path = Path(path)
    raw_text = _read_document_text(file_path)
    first_non_empty = next((line.strip(" =") for line in raw_text.splitlines() if line.strip(" =")), file_path.stem)
    clauses = _split_sections(raw_text, CLAUSE_HEADING_RE)
    return ContractDocument(
        title=first_non_empty,
        source_path=str(file_path),
        raw_text=raw_text,
        clauses=clauses,
    )


def load_toe_evaluation(path: str | Path) -> ToEEvaluation:
    """Load and validate a ToE evaluation JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"ToE evaluation file not found: {file_path}")
    data = json.loads(file_path.read_text(encoding="utf-8"))
    return ToEEvaluation.model_validate(data)
