from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "SKILL.md").read_text()
FIXTURE = (ROOT / "tests/fixtures/synthetic-case.md").read_text()


class SkillContractTests(unittest.TestCase):
    def test_routing_and_scope(self):
        self.assertTrue(SKILL.startswith("---\nname: sector-market-analysis\n"))
        for term in ("geography", "horizon", "company valuation", "portfolio allocation"):
            self.assertIn(term.lower(), SKILL.lower())

    def test_evidence_and_market_discipline(self):
        for term in ("primary sources", "as-of dates", "overlapping segments", "adoption"):
            self.assertIn(term.lower(), SKILL.lower())

    def test_thesis_and_scenarios(self):
        for term in ("disconfirming evidence", "base, bull, and bear", "observable indicators"):
            self.assertIn(term.lower(), SKILL.lower())

    def test_etf_lookthrough_and_synthetic_misleading_case(self):
        for term in ("underlying exposures", "weights", "overlap", "currency"):
            self.assertIn(term.lower(), SKILL.lower())
        self.assertIn("$900 billion", FIXTURE)
        self.assertIn("No look-through holdings", FIXTURE)
        self.assertIn("synthetic", FIXTURE.lower())


if __name__ == "__main__":
    unittest.main()
