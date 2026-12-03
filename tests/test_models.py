"""Tests for scenario and ToE evaluation Pydantic domain models."""

from pathlib import Path
import unittest

from exit_simulator.ingestion.loader import load_scenario, load_toe_evaluation

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestModels(unittest.TestCase):
    def test_existing_scenarios_validate(self) -> None:
        scenario_files = sorted((REPO_ROOT / "scenarios").glob("*.yaml"))
        self.assertGreaterEqual(len(scenario_files), 2)
        for path in scenario_files:
            scenario = load_scenario(path)
            self.assertTrue(scenario.id)
            self.assertGreater(len(scenario.event_timeline), 0)
            self.assertGreater(len(scenario.all_role_names()), 0)

    def test_reference_toe_evaluation_validates(self) -> None:
        toe_path = REPO_ROOT / "scenarios" / "toe_effectiveness_evaluation.json"
        toe = load_toe_evaluation(toe_path)
        self.assertEqual(toe.assessment_summary.overall_rating, "Meets minimum")
        self.assertEqual(len(toe.dimensions), 5)


if __name__ == "__main__":
    unittest.main()
