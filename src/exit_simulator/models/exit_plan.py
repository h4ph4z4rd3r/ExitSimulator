"""Pydantic models for ingested exit plan and contract documents."""

from pydantic import BaseModel, Field


class ExitPlanDocument(BaseModel):
    """Structured representation of an ingested exit plan."""

    title: str
    source_path: str
    language: str = "unknown"
    raw_text: str
    sections: dict[str, str] = Field(default_factory=dict)

    def find_sections(self, keyword: str) -> dict[str, str]:
        """Return sections whose heading or content matches a case-insensitive keyword."""
        needle = keyword.lower()
        return {
            heading: body
            for heading, body in self.sections.items()
            if needle in heading.lower() or needle in body.lower()
        }


class ContractDocument(BaseModel):
    """Structured representation of an ingested contract."""

    title: str
    source_path: str
    raw_text: str
    clauses: dict[str, str] = Field(default_factory=dict)
