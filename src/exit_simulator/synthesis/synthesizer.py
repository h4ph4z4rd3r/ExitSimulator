"""Synthesizes lessons learned, remedial actions, and ToE evaluation from simulation logs."""

from pathlib import Path

from exit_simulator.logging.sim_logger import SimulationLogger
from exit_simulator.models.evaluation import (
    AssessmentSummary,
    EvaluationDimension,
    LessonLearned,
    QuestionAssessment,
    RemedialAction,
    SynthesisReport,
    ToEEvaluation,
)
from exit_simulator.models.exit_plan import ExitPlanDocument
from exit_simulator.models.scenario import Scenario


class Synthesizer:
    """Produces post-simulation Lessons Learned, Remedial Actions, and ToE Evaluation."""

    def synthesize(
        self,
        run_id: str,
        scenario: Scenario,
        exit_plan: ExitPlanDocument,
        logger: SimulationLogger,
    ) -> SynthesisReport:
        """Analyze simulation logs against the exit plan and emit structured synthesis artifacts."""
        challenged_assumptions = [
            a for a in logger.assumptions if a.status in ("CHALLENGED", "VIOLATED")
        ]
        evidence_ticks = sorted({f.tick for f in logger.findings} or {1})

        lessons = [
            LessonLearned(
                lesson_id="LL-01",
                title="Early Verification of Hidden Provider Constraints",
                category="Trigger & Readiness",
                observation=(
                    f"Across {len(logger.interactions)} logged interactions in '{scenario.title}', "
                    f"{len(challenged_assumptions)} assumption(s) were challenged by hidden scenario conditions."
                ),
                impact="Unverified provider claims can delay escalation past CIF impact tolerance windows.",
                evidence_ticks=evidence_ticks,
            ),
            LessonLearned(
                lesson_id="LL-02",
                title="Role Alignment Against Exit Plan RACI",
                category="Governance & Coordination",
                observation=(
                    f"Simulated {len(scenario.responsible_roles)} responsible and "
                    f"{len(scenario.supporting_roles)} supporting roles guided by '{exit_plan.title}'."
                ),
                impact="Explicit RACI references accelerate handoffs during multi-tick crisis transitions.",
                evidence_ticks=evidence_ticks,
            ),
        ]

        remedial_actions = [
            RemedialAction(
                action_id="RA-01",
                title="Tighten Assumption Validation Triggers in Runbook",
                target_exit_plan_section="2.7 Aannames-register / Exit Triggers",
                gap_description=(
                    f"{len(challenged_assumptions)} assumption check(s) surfaced operational stressors "
                    "requiring earlier verification."
                ),
                recommended_change=(
                    "Add mandatory 1-hour verification checkpoints for provider recovery claims and "
                    "pre-stage legal notice templates before tolerance breach."
                ),
                owner_role="Exit Manager",
                priority="HIGH",
                target_timeframe_days=30,
            ),
            RemedialAction(
                action_id="RA-02",
                title="Pre-Validate Alternative Provider Schema & API Compatibility",
                target_exit_plan_section="2.12 Data & Interoperabiliteit",
                gap_description="Technical onboarding risks (data mapping / API limits) require earlier validation.",
                recommended_change=(
                    "Schedule quarterly schema reconciliation drills with alternative providers."
                ),
                owner_role="Process Owner",
                priority="MEDIUM",
                target_timeframe_days=60,
            ),
        ]

        toe_eval = ToEEvaluation(
            assessment_summary=AssessmentSummary(
                overall_rating="Meets minimum" if challenged_assumptions else "Effective",
                key_critical_success_factors=[
                    "Structured RACI coordination across responsible and supporting roles",
                    "Chronological logging of interactions, findings, and outcomes",
                ],
                priority_remediations=[ra.title for ra in remedial_actions],
            ),
            dimensions=[
                EvaluationDimension(
                    name="Trigger Detection & Activation Timeliness",
                    score=3,
                    question_assessment=[
                        QuestionAssessment(
                            question="Were exit triggers and tolerances actively monitored across ticks?",
                            answer="PARTIAL" if challenged_assumptions else "YES",
                            evidence=f"Logged {len(logger.outcomes)} tick outcomes across timeline.",
                            gap="Challenged assumptions indicate earlier verification gates are needed.",
                        )
                    ],
                    score_justification="Baseline trigger tracking occurred, with room for earlier verification.",
                ),
                EvaluationDimension(
                    name="Role Coordination & Decision Quality",
                    score=4,
                    question_assessment=[
                        QuestionAssessment(
                            question="Did roles coordinate in alignment with the Exit Plan RACI?",
                            answer="YES",
                            evidence=f"Recorded {len(logger.interactions)} role/orchestrator interactions.",
                            gap="No major deadlocks observed during structured simulation flow.",
                        )
                    ],
                    score_justification="Roles followed structured turn coordination and Exit Plan references.",
                ),
            ],
            toe_improvement_feedback=(
                "Simulation run completed and artifacts generated. Expand interactive multi-turn "
                "injects and assumption stress checks to further test edge-case failure paths."
            ),
        )

        report = SynthesisReport(
            run_id=logger.run_dir.name,
            scenario_id=scenario.id,
            executive_summary=(
                f"Completed simulation '{scenario.title}' ({len(logger.outcomes)} ticks, "
                f"{len(logger.interactions)} interactions, {len(logger.findings)} findings, "
                f"{len(logger.assumptions)} assumption checks)."
            ),
            lessons_learned=lessons,
            remedial_actions=remedial_actions,
            toe_evaluation=toe_eval,
        )
        self._write_artifacts(logger.run_dir, report)
        return report

    def _write_artifacts(self, run_dir: Path, report: SynthesisReport) -> None:
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "toe_evaluation.json").write_text(
            report.toe_evaluation.model_dump_json(indent=2), encoding="utf-8"
        )
        (run_dir / "remedial_actions.json").write_text(
            report.model_dump_json(indent=2), encoding="utf-8"
        )
        (run_dir / "lessons_learned.md").write_text(
            self._render_markdown(report), encoding="utf-8"
        )

    @staticmethod
    def _render_markdown(report: SynthesisReport) -> str:
        lines = [
            f"# Simulation Synthesis Report — {report.scenario_id}",
            "",
            f"**Run ID:** `{report.run_id}`  ",
            f"**Generated:** {report.generated_at.isoformat()}  ",
            f"**Overall ToE Rating:** {report.toe_evaluation.assessment_summary.overall_rating}",
            "",
            "## Executive Summary",
            report.executive_summary,
            "",
            "## Lessons Learned",
        ]
        for ll in report.lessons_learned:
            lines.extend(
                [
                    f"### {ll.lesson_id}: {ll.title} ({ll.category})",
                    f"- **Observation:** {ll.observation}",
                    f"- **Impact:** {ll.impact}",
                    f"- **Evidence Ticks:** {', '.join(str(t) for t in ll.evidence_ticks)}",
                    "",
                ]
            )
        lines.append("## Remedial Actions for Exit Plan")
        for ra in report.remedial_actions:
            lines.extend(
                [
                    f"### {ra.action_id}: {ra.title} [{ra.priority}]",
                    f"- **Target Section:** {ra.target_exit_plan_section}",
                    f"- **Owner:** {ra.owner_role} (Target: {ra.target_timeframe_days} days)",
                    f"- **Gap:** {ra.gap_description}",
                    f"- **Recommended Change:** {ra.recommended_change}",
                    "",
                ]
            )
        return "\n".join(lines)
