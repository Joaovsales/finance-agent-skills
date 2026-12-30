"""Deterministic synthetic allocation exercise; standard library only."""
from collections import defaultdict
from decimal import Decimal

ROWS = [
    {"source": "statement", "account": "A1", "instrument": "ABC", "currency": "USD", "value": "6000"},
    {"source": "manual", "account": "A1", "instrument": "ABC", "currency": "USD", "value": "6000"},
    {"source": "statement", "account": "A1", "instrument": "CASH", "currency": "USD", "value": "4000"},
    {"source": "statement", "account": "A2", "instrument": "ABC", "currency": "USD", "value": "2000"},
    {"source": "statement", "account": "A1", "instrument": "EURO", "currency": "EUR", "value": "1000"},
    {"source": "manual", "account": "A1", "instrument": "UNKNOWN", "currency": "USD", "value": None},
]


def analyze(rows=ROWS, scenario=None):
    """Reconcile then apply a user-specified synthetic scenario.

    scenario examples: {"type":"internal", "from":"CASH", "to":"ABC", "amount":"1000"};
    {"type":"contribution", "to":"ABC", "amount":"1000"};
    {"type":"withdrawal", "from":"CASH", "amount":"1000"}.
    """
    groups = defaultdict(list)
    missing = []
    for row in rows:
        key = (row["account"], row["instrument"], row["currency"])
        if row.get("value") is None:
            missing.append({"key": key, "source": row["source"]})
        else:
            groups[key].append(row)

    positions, duplicates, conflicts = {}, [], []
    for key, records in sorted(groups.items()):
        values = {Decimal(record["value"]) for record in records}
        if len(values) != 1:
            conflicts.append({"key": key, "sources": sorted(r["source"] for r in records), "values": sorted(map(str, values))})
            continue
        positions[key] = values.pop()
        if len(records) > 1:
            duplicates.append({"key": key, "kept_source": records[0]["source"], "ignored_sources": [r["source"] for r in records[1:]]})

    # Only USD is valued in the base-currency denominator: EUR stays separate without dated FX.
    base_positions = {(acct, instrument): value for (acct, instrument, currency), value in positions.items() if currency == "USD"}
    pre_by_instrument = defaultdict(Decimal)
    for (_, instrument), value in base_positions.items():
        pre_by_instrument[instrument] += value
    before_denominator = sum(pre_by_instrument.values(), Decimal(0))
    before = dict(pre_by_instrument)
    after = dict(before)
    scenario_result = "hold as-is"

    if scenario:
        amount = Decimal(scenario["amount"])
        kind = scenario["type"]
        if amount <= 0:
            scenario_result = "not applied: amount must be positive"
        elif kind == "internal":
            source, destination = scenario["from"], scenario["to"]
            if before.get(source, Decimal(0)) < amount:
                scenario_result = "not applied: available source cash is insufficient"
            else:
                after[source] -= amount
                after[destination] = after.get(destination, Decimal(0)) + amount
                scenario_result = f"internal redistribution; denominator unchanged at USD {before_denominator}"
        elif kind == "contribution":
            destination = scenario["to"]
            after[destination] = after.get(destination, Decimal(0)) + amount
            scenario_result = f"external contribution; denominator increases by USD {amount}"
        elif kind == "withdrawal":
            source = scenario["from"]
            if before.get(source, Decimal(0)) < amount:
                scenario_result = "not applied: available source is insufficient"
            else:
                after[source] -= amount
                scenario_result = f"external withdrawal; denominator decreases by USD {amount}"
        else:
            scenario_result = "not applied: unsupported scenario type"

    def weight_map(values):
        denominator = sum(values.values(), Decimal(0))
        return ({name: f"{value / denominator:.1%}" for name, value in sorted(values.items())} if denominator else {}), denominator

    before_weights, before_denominator = weight_map(before)
    after_weights, after_denominator = weight_map(after)
    euro_subtotal = sum((v for (a, i, c), v in positions.items() if c == "EUR"), Decimal(0))
    return {
        "base_currency": "USD",
        "before_denominator_usd": str(before_denominator),
        "after_denominator_usd": str(after_denominator),
        "denominator_scope": "valued USD subset; unresolved conflicts and missing values excluded; EUR excluded without dated FX",
        "unconverted_eur_subtotal": str(euro_subtotal),
        "fx": "not supplied; EUR excluded from USD denominator",
        "duplicates_ignored": duplicates,
        "conflicts_excluded": conflicts,
        "missing_value_positions": missing,
        "before_weights": before_weights,
        "after_weights": after_weights,
        "scenario_result": scenario_result,
    }


if __name__ == "__main__":
    import json
    result = analyze(scenario={"type": "internal", "from": "CASH", "to": "ABC", "amount": "1000"})
    print(json.dumps(result, indent=2, sort_keys=True))
