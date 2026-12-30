import re
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from close_plan import LEDGER, TRANSACTIONS, advance_instalment, plan_close, shift_month

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")


class ClosePlanTest(unittest.TestCase):
    def setUp(self):
        self.plan = plan_close()

    def test_categorises_from_bank_evidence_before_archive_and_archive_totals(self):
        course = next(r for r in self.plan["categorised"] if r["name"].startswith("Online course"))
        self.assertEqual((course["category"], course["evidence"]), ("Studies", "Example Learning Co"))
        self.assertEqual(self.plan["asked"], [])
        self.assertEqual(self.plan["archive"], {"rows": 7, "total": "1495.50"})

    def test_ambiguous_line_is_asked_and_blocks_retrospective(self):
        plan = plan_close(transactions=TRANSACTIONS[1:])
        self.assertEqual(plan["asked"], ["Online course (3/10)"])
        self.assertIsNone(plan["retrospective"])

    def test_retrospective_by_category_split_and_month_over_month(self):
        review = self.plan["retrospective"]
        self.assertEqual(str(review["table"]["Tech"]["diff"]), "-50.00")
        self.assertEqual(str(review["table"]["Tech"]["mom"]), "600.00")
        self.assertEqual(review["overspends"], ["Studies"])
        self.assertEqual(review["underspends"], ["Tech", "Food", "Leisure"])
        self.assertEqual(review["split"]["wants"], {"share": "65.2%", "target": "30%"})
        self.assertEqual(sum(r["actual"] for r in review["table"].values()),
                         sum(Decimal(r["amount"]) for r in LEDGER))

    def test_prune_keeps_only_recurring_and_instalment_lines(self):
        self.assertEqual(self.plan["trashed"], ["Groceries", "Dinner out"])
        self.assertEqual([r["name"] for r in self.plan["kept"]], ["Online course (4/10)", "Streaming", "Gym"])

    def test_instalments_advance_and_last_one_drops(self):
        self.assertEqual(advance_instalment("Course (3/10)"), ("Course (4/10)", 6))
        self.assertEqual(advance_instalment("Sofa (9/10)"), ("Sofa (10/10)", 0))
        self.assertIsNone(advance_instalment("Laptop (12/12)"))
        self.assertEqual(self.plan["dropped"], ["Laptop (12/12)"])

    def test_cancelled_recurring_line_is_dropped(self):
        plan = plan_close(cancelled={"Streaming"})
        self.assertIn("Streaming", plan["dropped"])
        self.assertNotIn("Streaming", [r["name"] for r in plan["kept"]])

    def test_dates_roll_to_same_day_clamped_to_month_end(self):
        self.assertEqual([r["date"] for r in self.plan["kept"]], ["2026-12-10", "2026-12-05", "2026-12-30"])
        self.assertEqual(shift_month(date(2026, 1, 31)), date(2026, 2, 28))
        self.assertEqual(shift_month(date(2026, 12, 15)), date(2027, 1, 15))

    def test_bills_roll_autopay_stays_paid_others_proposed_from_bank(self):
        bills = {b["name"]: b for b in self.plan["bills"]}
        self.assertEqual((bills["Phone (AUTO)"]["deadline"], bills["Phone (AUTO)"]["paid"]), ("2026-12-09", True))
        self.assertEqual((bills["Internet"]["paid"], bills["Internet"]["proposed_paid"]), (False, True))
        self.assertEqual((bills["Card statement"]["paid"], bills["Card statement"]["proposed_paid"]), (False, False))

    def test_annual_plan_leaves_ledger_with_reminder_two_weeks_before_renewal(self):
        self.assertNotIn("Hosting annual plan", [r["name"] for r in self.plan["kept"]])
        self.assertEqual(self.plan["reminders"], [
            {"name": "Hosting annual plan", "renewal": "2026-12-15", "remind_on": "2026-12-01"}])


class SkillContractTest(unittest.TestCase):
    def test_frontmatter_and_routing(self):
        match = re.match(r"\A---\nname: monthly-budget-close\ndescription: >-\n(.*?)\n---\n", SKILL, re.DOTALL)
        self.assertTrue(match)
        description = " ".join(match.group(1).split())
        self.assertLessEqual(len(description), 300)
        self.assertIn("Use at month end", description)

    def test_steps_in_required_order(self):
        steps = ["Categorise before archiving", "Retrospective", "Archive.", "Prune to recurring",
                 "Advance instalments", "Roll dates", "Bills of the month", "Annual plans leave the ledger"]
        positions = [SKILL.index(f"**{s}") for s in steps]
        self.assertEqual(positions, sorted(positions))

    def test_safety_rules(self):
        for phrase in ("never write to finance systems, move money", "to trash", "listed to the user first",
                       "Before each bulk write", "automations", "never set them", "14 days before",
                       ".local/monthly-budget-close.md"):
            self.assertIn(phrase, SKILL)

    def test_committed_files_hold_no_private_identifiers(self):
        uuid = re.compile(r"[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}", re.I)
        for path in ROOT.rglob("*"):
            if path.is_file() and path.suffix in {".md", ".py"}:
                text = path.read_text(encoding="utf-8")
                self.assertIsNone(uuid.search(text), path)
                self.assertNotIn("collection" + "://", text, path)


if __name__ == "__main__":
    unittest.main()
