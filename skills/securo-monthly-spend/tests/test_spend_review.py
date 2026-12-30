import copy
import json
import re
import unittest
from pathlib import Path

from spend_review import review_month

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")
FLAT = " ".join(SKILL.split())
DATA = json.loads((ROOT / "tests/fixtures/synthetic-month.json").read_text(encoding="utf-8"))


def data_without(predicate):
    data = copy.deepcopy(DATA)
    data["transactions"] = [tx for tx in data["transactions"] if not predicate(tx)]
    return data


class SpendReviewTest(unittest.TestCase):
    def setUp(self):
        self.accrual = review_month(DATA, "accrual")

    def test_accrual_puts_a_december_instalment_in_its_january_bill(self):
        furniture = self.accrual["categories"]["Furniture"]
        self.assertEqual((furniture["gross"], furniture["net"]), ("300.00", "300.00"))
        excluded = {row["id"]: row["reason"] for row in self.accrual["excluded"]}
        self.assertEqual(excluded["t01"], "bill date 2027-02-05 falls outside 2027-01")
        self.assertNotIn("t08", excluded)

    def test_purchase_basis_moves_the_same_month_and_is_declared(self):
        purchase = review_month(DATA, "purchase")
        self.assertEqual(self.accrual["scope"]["mode"], "accrual")
        self.assertEqual(purchase["scope"]["mode"], "purchase")
        self.assertEqual(self.accrual["headline"]["gross"], "940.00")
        self.assertEqual(purchase["headline"]["gross"], "910.00")
        self.assertEqual(purchase["categories"]["Food"]["gross"], "200.00")
        self.assertEqual(purchase["categories"]["Furniture"]["gross"], "150.00")
        excluded = {row["id"]: row["reason"] for row in purchase["excluded"]}
        self.assertEqual(excluded["t08"], "purchase date 2026-12-20 falls outside 2027-01")
        self.assertNotIn("t01", excluded)

    def test_transfers_duplicates_and_ignored_rows_are_excluded_not_summed(self):
        excluded = {row["id"]: row["reason"] for row in self.accrual["excluded"]}
        self.assertEqual(excluded["t04"], "transfer between own accounts")
        self.assertEqual(excluded["t05"], "transfer between own accounts")
        self.assertEqual(excluded["t11"], "ignored by the user")
        self.assertEqual(excluded["t10"], "duplicate of t09 from overlapping sync")
        self.assertEqual([row["ignored"] for row in self.accrual["duplicates"]], [["t10"]])
        self.assertEqual(self.accrual["row_counts"], {"input": 15, "counted": 9, "excluded": 6})
        self.assertEqual(self.accrual["categories"]["Leisure"]["gross"], "30.00")

    def test_credits_stay_apart_from_gross_spend(self):
        leisure = self.accrual["categories"]["Leisure"]
        self.assertEqual((leisure["gross"], leisure["credits"], leisure["net"]),
                         ("30.00", "45.00", "-15.00"))
        self.assertEqual(self.accrual["headline"]["gross"], "940.00")
        self.assertEqual(self.accrual["headline"]["credits"], "45.00")
        self.assertEqual(self.accrual["headline"]["net"], "895.00")
        self.assertEqual(self.accrual["headline"]["savings"], "4105.00")
        self.assertEqual(self.accrual["headline"]["savings_rate"], "82.1%")

    def test_missing_rate_keeps_a_separate_subtotal_and_the_rate_is_quoted(self):
        self.assertEqual(self.accrual["categories"]["Software"]["gross"], "270.00")
        self.assertEqual(self.accrual["other_currency"], {"EUR": {
            "rows": 1, "gross": "20.00", "credits": "0.00",
            "note": "no EUR/BRL rate from the instance; kept out of the BRL totals"}})
        self.assertEqual(self.accrual["fx"], [{"pair": "USD/BRL", "rate": "5.40", "date": "2027-01-31",
                                               "source": "instance (central-bank series)"}])
        self.assertIn("currencies without a rate are excluded from the converted total: EUR",
                      self.accrual["coverage_notes"])

    def test_budget_variance_and_absent_targets(self):
        food = self.accrual["categories"]["Food"]
        self.assertEqual((food["budget"], food["variance"], food["used"]), ("600.00", "520.00", "13.3%"))
        self.assertEqual((food["budget_source"], food["budget_as_of"]), ("example budget", "2026-12-28"))
        software = self.accrual["categories"]["Software"]
        self.assertEqual((software["variance"], software["used"]), ("-170.00", "270.0%"))
        self.assertIsNone(self.accrual["categories"]["Furniture"]["budget"])
        self.assertIsNone(self.accrual["categories"]["Furniture"]["variance"])
        self.assertIn("no budget target for: Furniture, Leisure, Uncategorised",
                      self.accrual["coverage_notes"])
        self.assertTrue(any(note.startswith("over target: ") for note in self.accrual["coverage_notes"]))

    def test_later_instalments_are_a_gap_not_a_zero(self):
        self.assertEqual(self.accrual["installments"],
                         {"sofa-2026": {"total": 6, "positions_seen": [1, 2],
                                        "not_imported_yet": DATA["expected"]["next_month_installments_not_imported"]}})
        self.assertEqual(self.accrual["installments"]["sofa-2026"]["not_imported_yet"], 4)
        self.assertTrue(any("a gap, not a zero" in note for note in self.accrual["coverage_notes"]))

    def test_pending_and_uncategorised_rows_are_visible(self):
        self.assertEqual(self.accrual["pending_rows"], ["t15"])
        self.assertEqual(self.accrual["uncategorised"], {"count": 1, "net": "60.00"})
        self.assertIn("Uncategorised", self.accrual["categories"])
        self.assertIn("pending rows are recorded, not settled: t15", self.accrual["coverage_notes"])

    def test_savings_rate_is_none_without_usable_income(self):
        no_income = data_without(lambda tx: tx["tx_type"] == "income")
        review = review_month(no_income, "accrual")
        self.assertEqual(review["headline"]["income"], "0.00")
        self.assertIsNone(review["headline"]["savings_rate"])
        self.assertEqual(review["headline"]["net"], "895.00")

    def test_unknown_basis_is_rejected_instead_of_guessed(self):
        with self.assertRaises(ValueError):
            review_month(DATA, "cash")


class SkillContractTest(unittest.TestCase):
    def test_frontmatter_and_routing(self):
        match = re.match(r"\A---\nname: securo-monthly-spend\ndescription: >-\n(.*?)\n---\n", SKILL, re.DOTALL)
        self.assertTrue(match)
        description = " ".join(match.group(1).split())
        self.assertLessEqual(len(description), 300)
        self.assertGreaterEqual(len(description), 20)
        self.assertIn("Use when", description)

    def test_read_only_boundary_is_stated(self):
        for phrase in ("Write nothing.", "not part of this skill", "requires a tool the operator enabled by name",
                       "explicit approval before", "Never route around the refusal"):
            self.assertIn(phrase, FLAT)

    def test_required_evidence_rules_are_present(self):
        for phrase in ("Never mix the two inside one table", "Count a card purchase and its checking-account payment once",
                       "duplicate rows from overlapping syncs", "Refunds and reversals are credits",
                       "no rate exists for a currency", "do not invent a target",
                       "rate the instance stored", "State the coverage"):
            self.assertIn(phrase, FLAT)

    def test_local_overrides_follow_the_repository_convention(self):
        self.assertIn(".local/securo-monthly-spend.md", FLAT)
        self.assertIn("git-ignored", FLAT)
        self.assertIn("Never copy its contents into a committed file", FLAT)

    def test_committed_files_hold_no_private_identifiers(self):
        uuid = re.compile(r"[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}", re.I)
        ipv4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
        allowed = {"127.0.0.1", "0.0.0.0"}
        for path in ROOT.rglob("*"):
            if not path.is_file() or path.suffix not in {".md", ".py", ".json"}:
                continue
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(uuid.search(text), path)
            offenders = {match.group(0) for match in ipv4.finditer(text)} - allowed
            self.assertEqual(offenders, set(), path)
            self.assertNotIn("." + "ts" + ".net", text, path)
            self.assertNotIn("collection" + "://", text, path)


if __name__ == "__main__":
    unittest.main()
