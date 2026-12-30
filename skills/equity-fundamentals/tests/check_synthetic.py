#!/usr/bin/env python3
"""Deterministic behavior checks for fictional cyclical and loss-maker cases."""
import json
from datetime import date
from math import isclose
from pathlib import Path

root = Path(__file__).resolve().parents[1]
cyclical = json.loads((root / "tests/synthetic-cyclical.json").read_text())
loss = json.loads((root / "tests/synthetic-loss-maker.json").read_text())
skill = (root / "SKILL.md").read_text()
assert cyclical["notice"].startswith("Entirely fictional") and loss["notice"].startswith("Entirely fictional")

# Peak earnings make the stock screen cheap; through-cycle earnings do not.
headline_pe = cyclical["spot_price"] / cyclical["peak_earnings_per_share"]
normalized_pe = cyclical["spot_price"] / cyclical["through_cycle_earnings_per_share"]
assert (headline_pe, normalized_pe) == (5, 20)

# EV-based scenario values explicitly bridge nonzero net debt to equity per share.
ev_equity_values = {
    name: (s["ebitda_m"] * s["ev_ebitda"] - cyclical["net_debt_m"]) / cyclical["shares_m"]
    for name, s in cyclical["ev_scenarios"].items()
}
assert ev_equity_values == {"bear": 19.5, "base": 36.0, "bull": 55.5}
assert cyclical["net_debt_m"] > 0

# Currency translation uses a nontrivial, dated rate, never the post-cutoff rate.
cutoff = date.fromisoformat(cyclical["valuation_date"])
assert date.fromisoformat(cyclical["spot_price_date"]) <= cutoff
assert date.fromisoformat(cyclical["fx_date"]) <= cutoff
assert date.fromisoformat(cyclical["later_fx_observation"]["date"]) > cutoff
price_in_reporting_currency = cyclical["spot_price"] * cyclical["fx_rate"]
assert cyclical["fx_pair"] == "USD/EUR" and cyclical["fx_rate"] == 0.92
assert isclose(price_in_reporting_currency, 36.8)
admissible_filings = [f for f in cyclical["filing_evidence"] if date.fromisoformat(f["filed"]) <= cutoff]
assert [f["document"] for f in admissible_filings] == ["Fictional annual filing"]

# Loss-maker: route through EV/revenue, runway, margin and diluted shares—not P/E.
assert loss["net_income_m"] < 0
assert "pe" not in loss and "eps" not in loss
loss_maker_values = {
    name: (loss["scenario_revenue_m"][name] * multiple - loss["net_debt_m"]) / loss["diluted_shares_m"]
    for name, multiple in loss["ev_revenue_multiples"].items()
}
assert all(v > 0 for v in loss_maker_values.values())
assert loss["runway_years"] > 0 and loss["profitability_assumption"] and loss["invalidation"]

for phrase in ("negative P/E", "through-cycle", "spot share price", "invalidation", "primary filings", "sensitivity", "on or before that cutoff", "never use later prices", "equity value = enterprise value − net debt"):
    assert phrase in skill, f"missing workflow requirement: {phrase}"
print(f"PASS: fictional cyclical case; peak P/E {headline_pe:.1f}x vs normalized P/E {normalized_pe:.1f}x")
print("PASS: EV-to-equity bridge (net debt $1,200m) bear/base/bull = $19.50/$36.00/$55.50 per share")
print("PASS: as-of cutoff excludes later FX and filing; $40.00 x 0.92 USD/EUR (2026-02-19) = EUR 36.80")
print("PASS: loss-maker avoids P/E; EV/revenue scenarios with $200m net debt and 120m diluted shares = $" + "/$".join(f"{v:.2f}" for v in loss_maker_values.values()))
