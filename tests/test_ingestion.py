"""Tests for exit plan (TXT & PDF) and contract document ingestion and structured parsing."""

from pathlib import Path
import tempfile
import unittest

from exit_simulator.ingestion.loader import load_contract, load_exit_plan
from exit_simulator.llm.mock import MockLLMProvider

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestIngestion(unittest.TestCase):
    def test_load_fictive_exit_plan_v2_structured(self) -> None:
        plan_path = REPO_ROOT / "docs_examples" / "fictive exit plan 2.txt"
        plan = load_exit_plan(plan_path)
        self.assertEqual(plan.language, "nl")
        self.assertGreater(len(plan.sections), 10)
        self.assertIsNotNone(plan.cif_profile)
        assert plan.cif_profile is not None
        self.assertEqual(plan.cif_profile.impact_tolerance_hours, 4.0)

        self.assertGreaterEqual(len(plan.triggers), 6)
        self.assertGreaterEqual(len(plan.raci_matrix), 8)
        self.assertGreaterEqual(len(plan.escalation_rules), 3)
        self.assertEqual(len(plan.assumptions), 7)
        self.assertEqual(plan.assumptions[0].assumption_id, "A1")
        self.assertGreaterEqual(len(plan.bcm_measures), 6)
        self.assertGreaterEqual(len(plan.runbook_phases), 5)
        self.assertGreaterEqual(len(plan.remediation_rules), 4)

        # Verify role-context lookup matches CIF Owner Payments via alias for Process Owner
        ctx = plan.get_role_context("Process Owner", aliases=["CIF Owner", "CIF Owner Payments"])
        self.assertGreater(len(ctx["raci_duties"]), 0)

    def test_load_fictive_exit_plan_pdf_fallback(self) -> None:
        pdf_path = REPO_ROOT / "docs_examples" / "Fictive Exit Plan.pdf"
        plan = load_exit_plan(pdf_path)
        self.assertEqual(plan.language, "nl")
        self.assertGreater(len(plan.triggers), 0)
        self.assertGreater(len(plan.plan_roles), 0)
        self.assertGreater(len(plan.assumptions), 0)
        self.assertIsNotNone(plan.cif_profile)
        assert plan.cif_profile is not None
        self.assertEqual(plan.cif_profile.impact_tolerance_hours, 4.0)

    def test_unstructured_exit_plan_graceful_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            doc_path = Path(tmpdir) / "unstructured_plan.md"
            doc_path.write_text(
                "# Cloud Exit Playbook\n\nWhen SLA falls below 99%, notify Legal and activate backup.",
                encoding="utf-8",
            )
            plan = load_exit_plan(doc_path, llm_provider=MockLLMProvider(), use_llm=True)
            self.assertEqual(plan.language, "en")
            self.assertIn("Cloud Exit Playbook", plan.sections)
            self.assertEqual(plan.extraction_method, "llm")

    def test_load_fictive_contract_subclauses(self) -> None:
        contract_path = REPO_ROOT / "docs_examples" / "fictive contract.txt"
        contract = load_contract(contract_path)
        self.assertIn("SAAS AGREEMENT", contract.title)
        self.assertGreater(len(contract.clauses), 5)
        self.assertGreaterEqual(len(contract.structured_clauses), 15)
        step_in = contract.find_clauses("Step-In")
        self.assertEqual(len(step_in), 1)
        self.assertEqual(step_in[0].referenced_clause, "Clause 14.3")


if __name__ == "__main__":
    unittest.main()
