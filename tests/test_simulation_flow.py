"""End-to-end dry-run test for SimulationEngine, SimulationLogger, and Synthesizer."""

from pathlib import Path
import tempfile
import unittest

from exit_simulator.config import SimulatorConfig
from exit_simulator.ingestion.loader import load_contract, load_exit_plan, load_scenario
from exit_simulator.llm.mock import MockLLMProvider
from exit_simulator.models.evaluation import ToEEvaluation
from exit_simulator.orchestration.engine import SimulationEngine
from exit_simulator.synthesis.synthesizer import Synthesizer

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestSimulationFlow(unittest.TestCase):
    def test_end_to_end_dry_run_and_synthesis(self) -> None:
        scenario = load_scenario(REPO_ROOT / "scenarios" / "payment_platform_failure.yaml")
        exit_plan = load_exit_plan(REPO_ROOT / "docs_examples" / "fictive exit plan 2.txt")
        contract = load_contract(REPO_ROOT / "docs_examples" / "fictive contract.txt")

        with tempfile.TemporaryDirectory() as tmpdir:
            config = SimulatorConfig(runs_dir=Path(tmpdir))
            engine = SimulationEngine(
                scenario=scenario,
                exit_plan=exit_plan,
                contract=contract,
                human_roles=["Exit Manager"],
                llm_provider=MockLLMProvider(),
                config=config,
                run_id="test-run",
            )

            # Verify orchestrator_only_info is excluded from agent role prompts
            agent_prompt = engine.build_role_system_prompt("CIO")
            for tick in scenario.event_timeline:
                if tick.orchestrator_only_info:
                    self.assertNotIn(tick.orchestrator_only_info, agent_prompt)

            state = engine.run_all_ticks()
            self.assertEqual(state.status, "COMPLETED")
            self.assertEqual(state.current_tick, len(scenario.event_timeline))
            self.assertEqual(len(engine.logger.outcomes), len(scenario.event_timeline))
            self.assertGreater(len(engine.logger.findings), 0)
            self.assertGreater(len(engine.logger.assumptions), 0)

            report = Synthesizer().synthesize(
                run_id=state.run_id,
                scenario=scenario,
                exit_plan=exit_plan,
                logger=engine.logger,
            )
            self.assertGreater(len(report.lessons_learned), 0)
            self.assertGreater(len(report.remedial_actions), 0)

            toe_file = engine.run_dir / "toe_evaluation.json"
            self.assertTrue(toe_file.exists())
            parsed_toe = ToEEvaluation.model_validate_json(toe_file.read_text(encoding="utf-8"))
            self.assertGreater(len(parsed_toe.dimensions), 0)
            self.assertTrue((engine.run_dir / "lessons_learned.md").exists())
            self.assertTrue((engine.run_dir / "simulation_log.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
