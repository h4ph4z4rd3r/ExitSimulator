"""End-to-end tests for SimulationEngine, role mapping, OpenAI provider, and Synthesizer."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from exit_simulator.config import SimulatorConfig
from exit_simulator.ingestion.loader import load_contract, load_exit_plan, load_scenario
from exit_simulator.llm import create_llm_provider
from exit_simulator.llm.base import AgentTurnOutput, LLMMessage
from exit_simulator.llm.mock import MockLLMProvider
from exit_simulator.llm.openai_provider import OpenAILLMProvider
from exit_simulator.models.evaluation import ToEEvaluation
from exit_simulator.orchestration.engine import SimulationEngine, suggest_plan_to_scenario_mappings
from exit_simulator.synthesis.synthesizer import Synthesizer

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestSimulationFlow(unittest.TestCase):
    def test_role_mapping_enrichment_and_dry_run_synthesis(self) -> None:
        scenario = load_scenario(REPO_ROOT / "scenarios" / "payment_platform_failure.yaml")
        exit_plan = load_exit_plan(REPO_ROOT / "docs_examples" / "fictive exit plan 2.txt")
        contract = load_contract(REPO_ROOT / "docs_examples" / "fictive contract.txt")

        suggested = suggest_plan_to_scenario_mappings(exit_plan, scenario)
        self.assertEqual(suggested.get("CIF Owner"), "Process Owner")
        self.assertEqual(suggested.get("CIF Owner Payments"), "Process Owner")

        with tempfile.TemporaryDirectory() as tmpdir:
            config = SimulatorConfig(runs_dir=Path(tmpdir))
            engine = SimulationEngine(
                scenario=scenario,
                exit_plan=exit_plan,
                contract=contract,
                human_roles=["Process Owner"],
                llm_provider=MockLLMProvider(),
                config=config,
                run_id="test-phase2-run",
                role_enrichments={
                    "Process Owner": {
                        "profile": "Calm operations director focused on preserving SEPA CT clearing windows."
                    }
                },
            )

            # Verify Exit Plan RACI, Contract clauses, and enrichment appear in prompts
            contract_owner_prompt = engine.build_role_system_prompt("Contract Owner")
            self.assertIn("RACI DUTIES:", contract_owner_prompt)
            self.assertIn("RELEVANT CONTRACT CLAUSES:", contract_owner_prompt)

            process_owner_prompt = engine.build_role_system_prompt("Process Owner")
            self.assertIn("CHARACTER PROFILE ENRICHMENT:", process_owner_prompt)

            # Verify orchestrator_only_info is excluded from agent role prompts
            cio_prompt = engine.build_role_system_prompt("CIO")
            for tick in scenario.event_timeline:
                if tick.orchestrator_only_info:
                    self.assertNotIn(tick.orchestrator_only_info, cio_prompt)

            state = engine.run_all_ticks()
            self.assertEqual(state.status, "COMPLETED")
            self.assertEqual(state.current_tick, len(scenario.event_timeline))
            self.assertEqual(len(engine.logger.outcomes), len(scenario.event_timeline))
            self.assertGreater(len(engine.logger.findings), 0)

            # Verify real Exit Plan assumption IDs (A2, A3, A4, etc.) were matched
            assumption_ids = {a.assumption_id for a in engine.logger.assumptions if a.assumption_id}
            self.assertTrue(len(assumption_ids) >= 2)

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

    def test_openai_provider_requires_api_key_and_parses_structured_output(self) -> None:
        with patch("exit_simulator.llm.openai_provider.load_env_file"), patch.dict(
            os.environ, {}, clear=True
        ):
            with self.assertRaises(ValueError):
                OpenAILLMProvider()

        fake_response = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "message": "Activate BCM fallback per Deel 3.",
                                "addressed_to": ["BCM Manager"],
                                "referenced_sections": ["3.2 BCM-maatregelen"],
                                "proposed_decision": "Activate fallback engine",
                                "done_for_tick": True,
                            }
                        )
                    }
                }
            ]
        }

        class _FakeHTTPResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self) -> bytes:
                return json.dumps(fake_response).encode("utf-8")

        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-secret"}, clear=False):
            provider = create_llm_provider(SimulatorConfig(llm_provider="openai"))
            self.assertIsInstance(provider, OpenAILLMProvider)
            with patch("urllib.request.urlopen", return_value=_FakeHTTPResponse()):
                out = provider.generate_structured(
                    system_prompt="ROLE: Exit Manager",
                    messages=[LLMMessage(role="user", content="Tick 1 update")],
                    response_model=AgentTurnOutput,
                )
            self.assertEqual(out.addressed_to, ["BCM Manager"])
            self.assertIn("Deel 3", out.message)


if __name__ == "__main__":
    unittest.main()
