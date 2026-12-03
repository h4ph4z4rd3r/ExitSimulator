"""Tests for exit plan and contract document ingestion."""

from pathlib import Path
import unittest

from exit_simulator.ingestion.loader import load_contract, load_exit_plan

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestIngestion(unittest.TestCase):
    def test_load_fictive_exit_plan(self) -> None:
        plan_path = REPO_ROOT / "docs_examples" / "fictive exit plan 2.txt"
        plan = load_exit_plan(plan_path)
        self.assertEqual(plan.language, "nl")
        self.assertGreater(len(plan.sections), 10)
        matches = plan.find_sections("RACI")
        self.assertGreater(len(matches), 0)

    def test_load_fictive_contract(self) -> None:
        contract_path = REPO_ROOT / "docs_examples" / "fictive contract.txt"
        contract = load_contract(contract_path)
        self.assertIn("SAAS AGREEMENT", contract.title)
        self.assertGreater(len(contract.clauses), 5)


if __name__ == "__main__":
    unittest.main()
