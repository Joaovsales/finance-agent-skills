"""Deterministic synthetic monthly spend review; standard library only.

Every workspace, account, payee, category and amount is fictional. The module is
the arithmetic the `securo-monthly-spend` skill describes: attribution by bill or
purchase date, transfer and duplicate exclusion, instalments, credits kept apart
from gross spend, conversion with the instance's own rate (and a separate subtotal
when a rate is missing), budget variance, and the coverage gaps that qualify the
headline. It reads nothing and writes nothing.
"""
import json
import sys
from collections import OrderedDict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

CENT = Decimal("0.01")
TENTH = Decimal("0.1")
ZERO = Decimal("0")
UNCATEGORISED = "Uncategorised"
BASES = ("accrual", "purchase")


def money(value):
    """Quantize to cents, half-up, so totals are reproducible."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(value):
    return f"{money(value)}"


def pct(part, whole):
    """One-decimal percentage, or None when the denominator is not usable."""
    if whole is None or whole == ZERO:
        return None
    return f"{(part / whole * 100).quantize(TENTH, rounding=ROUND_HALF_UP)}%"


def month_of(day):
    return day[:7]


def review_month(data, mode="accrual"):
    """Review one month of synthetic MCP-shaped data under an explicit basis."""
    if mode not in BASES:
        raise ValueError(f"mode must be one of {BASES}, not {mode!r}")

    target = data["month"]
    reporting = data["workspace"]["reporting_currency"]
    accounts = {account["id"]: account for account in data["accounts"]}
    rates = {fx["pair"]: fx for fx in data.get("fx", [])}
    budgets = {budget["category"]: budget for budget in data.get("budgets", [])}

    gross, credits = {}, {}
    duplicates, excluded, pending_ids, counted_ids = {}, [], [], []
    other_currency, fx_used, series = {}, {}, {}
    income = ZERO
    seen = {}

    for tx in data["transactions"]:
        account = accounts.get(tx["account_id"])
        if account is None:
            excluded.append({"id": tx["id"], "reason": "account absent from list_accounts"})
            continue
        if tx.get("is_ignored"):
            excluded.append({"id": tx["id"], "reason": "ignored by the user"})
            continue
        if tx.get("transfer_pair_id") or tx.get("tx_type") == "transfer":
            excluded.append({"id": tx["id"], "reason": "transfer between own accounts"})
            continue

        key = (tx["account_id"], tx["payee"], tx["date"], tx["amount"], account["currency"])
        if key in seen:
            duplicates.setdefault(seen[key], {"payee": tx["payee"], "date": tx["date"],
                                              "amount": tx["amount"], "ignored": []})
            duplicates[seen[key]]["ignored"].append(tx["id"])
            excluded.append({"id": tx["id"], "reason": f"duplicate of {seen[key]} from overlapping sync"})
            continue
        seen[key] = tx["id"]

        if mode == "accrual":
            day, basis = tx.get("effective_bill_date") or tx["date"], "bill date"
        else:
            day, basis = tx["date"], "purchase date"
        if month_of(day) != target:
            excluded.append({"id": tx["id"], "reason": f"{basis} {day} falls outside {target}"})
            continue

        amount = money(tx["amount"])
        currency = account["currency"]
        if currency != reporting:
            pair = f"{currency}/{reporting}"
            fx = rates.get(pair)
            if fx is None:
                bucket = other_currency.setdefault(
                    currency, {"rows": 0, "gross": ZERO, "credits": ZERO,
                               "note": f"no {pair} rate from the instance; kept out of the {reporting} totals"})
                bucket["rows"] += 1
                if amount < 0:
                    bucket["gross"] += -amount
                else:
                    bucket["credits"] += amount
                excluded.append({"id": tx["id"], "reason": f"no {pair} rate from the instance"})
                continue
            rate = Decimal(str(fx["rate"]))
            amount = money(amount * rate)
            fx_used[pair] = {"pair": pair, "rate": str(rate), "date": fx["date"], "source": fx["source"]}

        counted_ids.append(tx["id"])
        if tx.get("status", "posted") != "posted":
            pending_ids.append(tx["id"])
        if tx.get("installment"):
            plan = series.setdefault(tx["installment"]["series"],
                                     {"total": tx["installment"]["total"], "positions": []})
            plan["positions"].append(tx["installment"]["position"])

        if tx.get("tx_type") == "income":
            income += amount
            continue
        category = tx.get("category") or UNCATEGORISED
        if amount < 0:
            gross[category] = gross.get(category, ZERO) + (-amount)
        else:
            credits[category] = credits.get(category, ZERO) + amount

    categories = OrderedDict()
    for name in sorted(set(gross) | set(credits)):
        spent, credited = gross.get(name, ZERO), credits.get(name, ZERO)
        net = spent - credited
        row = {"gross": fmt(spent), "credits": fmt(credited), "net": fmt(net)}
        budget = budgets.get(name)
        if budget is None:
            row.update({"budget": None, "variance": None, "used": None})
        else:
            capped = money(budget["amount"])
            row.update({"budget": fmt(capped), "variance": fmt(capped - net),
                        "used": pct(net, capped),
                        "budget_source": budget["source"], "budget_as_of": budget["as_of"]})
        categories[name] = row

    gross_total = sum(gross.values(), ZERO)
    credits_total = sum(credits.values(), ZERO)
    net_total = gross_total - credits_total
    savings = income - net_total

    remaining_series = {
        name: {"total": plan["total"], "positions_seen": sorted(plan["positions"]),
               "not_imported_yet": plan["total"] - max(plan["positions"])}
        for name, plan in series.items()
    }

    no_rows = sorted(account["display_name"] for account in data["accounts"]
                     if account["id"] not in {tx["account_id"] for tx in data["transactions"]})
    notes = []
    if other_currency:
        notes.append("currencies without a rate are excluded from the converted total: "
                     + ", ".join(sorted(other_currency)))
    missing_budgets = sorted(name for name in categories if categories[name]["budget"] is None)
    if missing_budgets:
        notes.append("no budget target for: " + ", ".join(missing_budgets))
    if UNCATEGORISED in categories:
        notes.append(f"{UNCATEGORISED} is spend whose category the data does not carry")
    if pending_ids:
        notes.append("pending rows are recorded, not settled: " + ", ".join(pending_ids))
    if no_rows:
        notes.append("connected accounts with no rows at all: " + ", ".join(no_rows))
    for name, plan in remaining_series.items():
        if plan["not_imported_yet"]:
            notes.append(f"instalment series {name} has {plan['not_imported_yet']} later instalment(s) "
                         "the instance has not imported: a gap, not a zero")
    overwritten = sorted(name for name, row in categories.items()
                         if row["budget"] is not None and Decimal(row["variance"]) < ZERO)
    if overwritten:
        notes.append("over target: " + ", ".join(overwritten))

    return {
        "scope": {"month": target, "mode": mode, "reporting_currency": reporting,
                  "workspace": data["workspace"].get("name")},
        "headline": {"gross": fmt(gross_total), "credits": fmt(credits_total), "net": fmt(net_total),
                     "income": fmt(income), "savings": fmt(savings), "savings_rate": pct(savings, income)},
        "categories": categories,
        "uncategorised": ({"count": sum(1 for tx in data["transactions"]
                                        if tx["id"] in counted_ids and not tx.get("category")
                                        and tx.get("tx_type") != "income"),
                           "net": categories.get(UNCATEGORISED, {}).get("net")}),
        "other_currency": {currency: {"rows": bucket["rows"], "gross": fmt(bucket["gross"]),
                                      "credits": fmt(bucket["credits"]), "note": bucket["note"]}
                           for currency, bucket in other_currency.items()},
        "fx": list(fx_used.values()),
        "duplicates": list(duplicates.values()),
        "installments": remaining_series,
        "pending_rows": pending_ids,
        "row_counts": {"input": len(data["transactions"]), "counted": len(counted_ids),
                       "excluded": len(excluded)},
        "excluded": excluded,
        "coverage_notes": notes,
    }


def main(argv):
    root = Path(__file__).resolve().parent
    data = json.loads((root / "fixtures/synthetic-month.json").read_text(encoding="utf-8"))
    mode = argv[1] if len(argv) > 1 else "accrual"
    print(json.dumps(review_month(data, mode), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
