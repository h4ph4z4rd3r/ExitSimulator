"""Pydantic models for post-simulation synthesis and ToE evaluation."""

from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field


class QuestionAssessment(BaseModel):
    """Assessment of a single Test of Effectiveness (ToE) evaluation question."""

    question: str
    answer: Literal["YES", "PARTIAL", "NO"]
    evidence: str
    gap: str


class EvaluationDimension(BaseModel):
    """Scored ToE dimension matching scenarios/toe_effectiveness_evaluation.json."""

    name: str
    score: int = Field(..., ge=1, le=5)
    question_assessment: list[QuestionAssessment] = Field(default_factory=list)
    score_justification: str


class AssessmentSummary(BaseModel):
    """Executive summary of the ToE evaluation."""

    overall_rating: str
    key_critical_success_factors: list[str] = Field(default_factory=list)
    priority_remediations: list[str] = Field(default_factory=list)


class ToEEvaluation(BaseModel):
    """Full Test of Effectiveness evaluation output."""

    assessment_summary: AssessmentSummary
    dimensions: list[EvaluationDimension] = Field(default_factory=list)
    toe_improvement_feedback: str


class LessonLearned(BaseModel):
    """Synthesized takeaway from the simulation run."""

    lesson_id: str
    title: str
    category: str
    observation: str
    impact: str
    evidence_ticks: list[int] = Field(default_factory=list)


class RemedialAction(BaseModel):
    """Actionable improvement mapped back to an exit plan section and owner."""

    action_id: str
    title: str
    target_exit_plan_section: str
    gap_description: str
    recommended_change: str
    owner_role: str
    priority: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    target_timeframe_days: int = Field(default=30, ge=1)


class SynthesisReport(BaseModel):
    """Complete end-of-simulation synthesis artifact."""

    run_id: str
    scenario_id: str
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    executive_summary: str
    lessons_learned: list[LessonLearned] = Field(default_factory=list)
    remedial_actions: list[RemedialAction] = Field(default_factory=list)
    toe_evaluation: ToEEvaluation
