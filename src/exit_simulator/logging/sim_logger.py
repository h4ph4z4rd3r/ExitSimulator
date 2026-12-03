"""Append-only simulation logger capturing interactions, findings, assumptions, and outcomes."""

import json
from pathlib import Path

from exit_simulator.models.simulation import (
    AssumptionCheck,
    Finding,
    InteractionMessage,
    LogEvent,
    OutcomeRecord,
    SimulationState,
)


class SimulationLogger:
    """Persists chronological simulation events and structured annotations under a run directory."""

    def __init__(self, run_dir: Path) -> None:
        self.run_dir = run_dir
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.run_dir / "simulation_log.jsonl"
        self.state_path = self.run_dir / "state.json"
        self.annotations_path = self.run_dir / "findings_and_assumptions.json"

        self.interactions: list[InteractionMessage] = []
        self.findings: list[Finding] = []
        self.assumptions: list[AssumptionCheck] = []
        self.outcomes: list[OutcomeRecord] = []

    def _append_event(self, event: LogEvent) -> None:
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(event.model_dump_json() + "\n")

    def log_system(self, tick: int, message: str, details: dict | None = None) -> None:
        """Record a system or orchestrator lifecycle event."""
        payload = {"message": message, **(details or {})}
        self._append_event(LogEvent(event_type="system", tick=tick, payload=payload))

    def log_inject(self, tick: int, inject_text: str, source: str = "orchestrator") -> None:
        """Record a scenario inject delivered to the War Room."""
        self._append_event(
            LogEvent(
                event_type="inject",
                tick=tick,
                payload={"source": source, "inject": inject_text},
            )
        )

    def log_interaction(self, message: InteractionMessage) -> None:
        """Record a human or AI role interaction message."""
        self.interactions.append(message)
        self._append_event(
            LogEvent(
                event_type="interaction",
                tick=message.tick,
                payload=message.model_dump(mode="json"),
            )
        )

    def log_finding(self, finding: Finding) -> None:
        """Record a finding observed during the simulation."""
        self.findings.append(finding)
        self._append_event(
            LogEvent(
                event_type="finding",
                tick=finding.tick,
                payload=finding.model_dump(mode="json"),
            )
        )
        self._flush_annotations()

    def log_assumption(self, assumption: AssumptionCheck) -> None:
        """Record an assumption status check (ASSUMED, VALIDATED, CHALLENGED, VIOLATED)."""
        self.assumptions.append(assumption)
        self._append_event(
            LogEvent(
                event_type="assumption",
                tick=assumption.tick,
                payload=assumption.model_dump(mode="json"),
            )
        )
        self._flush_annotations()

    def log_outcome(self, outcome: OutcomeRecord) -> None:
        """Record the decision and CIF state outcome at the close of a tick."""
        self.outcomes.append(outcome)
        self._append_event(
            LogEvent(
                event_type="outcome",
                tick=outcome.tick,
                payload=outcome.model_dump(mode="json"),
            )
        )
        self._flush_annotations()

    def save_state(self, state: SimulationState) -> None:
        """Write the latest SimulationState snapshot."""
        self.state_path.write_text(state.model_dump_json(indent=2), encoding="utf-8")

    def _flush_annotations(self) -> None:
        data = {
            "findings": [f.model_dump(mode="json") for f in self.findings],
            "assumptions": [a.model_dump(mode="json") for a in self.assumptions],
            "outcomes": [o.model_dump(mode="json") for o in self.outcomes],
        }
        self.annotations_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
