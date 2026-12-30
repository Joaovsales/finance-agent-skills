"""Deterministic synthetic month-close plan; standard library only.

All names, payees and amounts are fictional. The planner only computes the
changes the skill would show the user before writing; it writes nothing.
"""
import calendar
import re
from datetime import date, timedelta
from decimal import Decimal

INSTALMENT = re.compile(r"\((\d+)\s*/\s*(\d+)\)")
REMINDER_LEAD_DAYS = 14

LEDGER = [
    {"name": "Groceries", "date": "2026-11-08", "amount": "310.00", "category": "Food", "recurring": False},
    {"name": "Online course (3/10)", "date": "2026-11-10", "amount": "120.00", "category": None, "recurring": False},
    {"name": "Laptop (12/12)", "date": "2026-11-15", "amount": "250.00", "category": "Tech", "recurring": False},
    {"name": "Streaming", "date": "2026-11-05", "amount": "40.00", "category": "Leisure", "recurring": True},
    {"name": "Gym", "date": "2026-11-30", "amount": "90.00", "category": "Health", "recurring": True},
    {"name": "Hosting annual plan", "date": "2026-11-01", "amount": "600.00", "category": "Tech", "recurring": True, "annual": True},
    {"name": "Dinner out", "date": "2026-11-20", "amount": "85.50", "category": "Leisure", "recurring": False},
]

BILLS = [
    {"name": "Phone (AUTO)", "deadline": "2026-11-09", "paid": True},
    {"name": "Internet", "deadline": "2026-11-12", "paid": True},
    {"name": "Card statement", "deadline": "2026-11-30", "paid": True},
]

TRANSACTIONS = [
    {"payee": "Example Learning Co", "date": "2026-11-10", "amount": "-120.00"},
    {"payee": "Example Hosting", "date": "2025-12-15", "amount": "-600.00"},
    {"payee": "Example Hosting", "date": "2025-12-15", "amount": "-600.00"},
    {"payee": "Example Internet", "date": "2026-12-02", "amount": "-99.90"},
]

CATEGORY_HINTS = {"Example Learning Co": "Studies"}
BILL_PAYEES = {"Internet": "Example Internet"}
INTENDED = {"Food": "350", "Studies": "100", "Tech": "900", "Leisure": "150", "Health": "90"}
BUCKETS = {"Food": "needs", "Health": "needs", "Studies": "savings", "Tech": "wants", "Leisure": "wants"}
BUCKET_TARGETS = {"needs": "0.50", "wants": "0.30", "savings": "0.20"}
PREVIOUS_MONTH = {"Food": "280", "Studies": "120", "Tech": "250", "Leisure": "60", "Health": "90"}


def shift_month(day: date, months: int = 1) -> date:
    """Same day in another month, clamped to that month's last day."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def advance_instalment(name: str):
    """Return (new_name, remaining) or None when the last instalment was paid."""
    match = INSTALMENT.search(name)
    if not match:
        return name, None
    current, total = int(match.group(1)), int(match.group(2))
    if current >= total:
        return None
    nxt = current + 1
    return f"{name[:match.start()]}({nxt}/{total}){name[match.end():]}", total - nxt


def is_recurring(row) -> bool:
    return bool(row.get("recurring")) or bool(INSTALMENT.search(row["name"]))


def unique_transactions(transactions):
    seen, kept = set(), []
    for tx in transactions:
        key = (tx["payee"], tx["date"], tx["amount"])
        if key not in seen:
            seen.add(key)
            kept.append(tx)
    return kept


def categorise(rows, transactions):
    """Fill missing categories from bank evidence; unresolved lines are asked."""
    out, asked = [], []
    for row in rows:
        if row["category"]:
            out.append(dict(row))
            continue
        hits = [tx for tx in transactions
                if Decimal(tx["amount"]).copy_abs() == Decimal(row["amount"])
                and abs((date.fromisoformat(tx["date"]) - date.fromisoformat(row["date"])).days) <= 3
                and tx["payee"] in CATEGORY_HINTS]
        if len(hits) == 1:
            out.append({**row, "category": CATEGORY_HINTS[hits[0]["payee"]], "evidence": hits[0]["payee"]})
        else:
            out.append(dict(row))
            asked.append(row["name"])
    return out, asked


def retrospective(rows, intended=INTENDED, previous=PREVIOUS_MONTH):
    """Per-category actual vs intended, bucket split vs targets, month-over-month."""
    actual = {}
    for row in rows:
        actual[row["category"]] = actual.get(row["category"], Decimal(0)) + Decimal(row["amount"])
    table = {cat: {"intended": Decimal(intended.get(cat, "0")), "actual": value,
                   "diff": value - Decimal(intended.get(cat, "0")),
                   "mom": value - Decimal(previous.get(cat, "0"))}
             for cat, value in sorted(actual.items())}
    total = sum(actual.values(), Decimal(0))
    split = {}
    for cat, value in actual.items():
        split[BUCKETS[cat]] = split.get(BUCKETS[cat], Decimal(0)) + value
    by_diff = sorted(table, key=lambda cat: table[cat]["diff"])
    return {"table": table,
            "split": {b: {"share": f"{split.get(b, 0) / total:.1%}", "target": f"{Decimal(t):.0%}"}
                      for b, t in BUCKET_TARGETS.items()},
            "overspends": [c for c in reversed(by_diff) if table[c]["diff"] > 0][:3],
            "underspends": [c for c in by_diff if table[c]["diff"] < 0][:3]}


def plan_close(ledger=LEDGER, bills=BILLS, transactions=TRANSACTIONS, cancelled=()):
    txs = unique_transactions(transactions)
    categorised, asked = categorise(ledger, txs)
    review = None if asked else retrospective(categorised)
    archive = {"rows": len(categorised), "total": str(sum(Decimal(r["amount"]) for r in categorised))}

    trashed, dropped, reminders, kept = [], [], [], []
    for row in categorised:
        if row.get("annual"):
            charges = sorted(date.fromisoformat(t["date"]) for t in txs if Decimal(t["amount"]).copy_abs() == Decimal(row["amount"]))
            renewal = shift_month(charges[-1], 12) if charges else None
            reminders.append({"name": row["name"], "renewal": str(renewal),
                              "remind_on": str(renewal - timedelta(days=REMINDER_LEAD_DAYS)) if renewal else None})
            continue
        if not is_recurring(row):
            trashed.append(row["name"])
            continue
        advanced = advance_instalment(row["name"])
        if advanced is None:
            dropped.append(row["name"])
            continue
        if row["name"] in cancelled:
            dropped.append(row["name"])
            continue
        new_name, remaining = advanced
        kept.append({**row, "name": new_name, "remaining": remaining,
                     "date": str(shift_month(date.fromisoformat(row["date"])))})

    new_bills = []
    for bill in bills:
        deadline = shift_month(date.fromisoformat(bill["deadline"]))
        auto = "(AUTO)" in bill["name"]
        payee = BILL_PAYEES.get(bill["name"])
        evidence = next((t for t in txs if t["payee"] == payee
                         and date.fromisoformat(t["date"]).replace(day=1) == deadline.replace(day=1)), None) if payee else None
        new_bills.append({"name": bill["name"], "deadline": str(deadline), "paid": auto,
                          "proposed_paid": bool(evidence) and not auto,
                          "evidence": evidence["date"] if evidence else None})

    return {"archive": archive, "asked": asked, "retrospective": review, "categorised": categorised, "trashed": trashed,
            "dropped": dropped, "kept": kept, "bills": new_bills, "reminders": reminders}


if __name__ == "__main__":
    import json
    print(json.dumps(plan_close(), indent=2, default=str))
