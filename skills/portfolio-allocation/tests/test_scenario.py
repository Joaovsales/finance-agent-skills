import unittest

from scenario import ROWS, analyze


class ScenarioTest(unittest.TestCase):
    def test_duplicate_identity_includes_account_and_currency(self):
        result = analyze(scenario={"type": "internal", "from": "CASH", "to": "ABC", "amount": "1000"})
        self.assertEqual(result["before_denominator_usd"], "12000")
        self.assertEqual(result["after_denominator_usd"], "12000")
        self.assertEqual(result["before_weights"], {"ABC": "66.7%", "CASH": "33.3%"})
        self.assertEqual(result["after_weights"], {"ABC": "75.0%", "CASH": "25.0%"})
        self.assertEqual(result["duplicates_ignored"][0]["key"], ("A1", "ABC", "USD"))
        self.assertEqual(result["duplicates_ignored"][0]["ignored_sources"], ["manual"])
        self.assertEqual(result["unconverted_eur_subtotal"], "1000")
        self.assertIn("EUR excluded", result["denominator_scope"])
        self.assertEqual(result["missing_value_positions"][0]["key"], ("A1", "UNKNOWN", "USD"))

    def test_conflicting_values_are_reported_and_excluded_not_raised_or_summed(self):
        rows = ROWS + [{"source": "manual", "account": "A1", "instrument": "ABC", "currency": "USD", "value": "6500"}]
        result = analyze(rows)
        self.assertEqual(result["before_denominator_usd"], "6000")
        self.assertEqual(result["conflicts_excluded"][0]["key"], ("A1", "ABC", "USD"))
        self.assertEqual(result["conflicts_excluded"][0]["values"], ["6000", "6500"])
        self.assertEqual(result["before_weights"], {"ABC": "33.3%", "CASH": "66.7%"})

    def test_insufficient_cash_does_not_create_negative_cash_or_over_100_percent_weights(self):
        result = analyze(scenario={"type": "internal", "from": "CASH", "to": "ABC", "amount": "5000"})
        self.assertIn("insufficient", result["scenario_result"])
        self.assertEqual(result["after_weights"], result["before_weights"])
        self.assertEqual(result["after_denominator_usd"], result["before_denominator_usd"])

    def test_external_contribution_and_withdrawal_recompute_denominators(self):
        contribution = analyze(scenario={"type": "contribution", "to": "ABC", "amount": "1000"})
        withdrawal = analyze(scenario={"type": "withdrawal", "from": "CASH", "amount": "1000"})
        self.assertEqual(contribution["before_denominator_usd"], "12000")
        self.assertEqual(contribution["after_denominator_usd"], "13000")
        self.assertEqual(withdrawal["after_denominator_usd"], "11000")
        self.assertEqual(withdrawal["after_weights"], {"ABC": "72.7%", "CASH": "27.3%"})


if __name__ == "__main__":
    unittest.main()
