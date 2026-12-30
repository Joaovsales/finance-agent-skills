---
name: securo-monthly-spend
description: >-
  Read one month of balances, transactions and budgets from a self-hosted Securo
  instance over MCP and report spend, income, budget variance and data gaps. Use
  when asked where a month's money went; read-only by default.
---

# Securo monthly spend

Produce a traceable review of one closed month from data the instance already holds: what
was spent, on what, against which target, and what the data fails to cover. Read it through
MCP tools. Write nothing.

The generic connection path is in [docs/securo-mcp-setup.md](../../docs/securo-mcp-setup.md)
and the agent rules that bound this work are in
[docs/agent-instructions.md](../../docs/agent-instructions.md). If the person also archives a
ledger at month end, that is a different skill: [monthly-budget-close](../monthly-budget-close/SKILL.md)
— this one only reads the instance.

## Before answering

- **Local overrides.** If `.local/securo-monthly-spend.md` exists (git-ignored), read it
  first: it may name the workspace, reporting currency, account labels to treat as cards or
  as savings, category groups, budget targets, the accounting basis the person expects, and
  known sync gaps. Its names override the generic ones here. Never copy its contents into a
  committed file, a fixture or a report.
- **Confirm the surface.** Resolve the workspace and reporting currency, then list the read
  tools this release exposes. Note which of `list_accounts`, `list_transactions`,
  `list_categories`, `list_budgets`, `aggregate`, `get_budget_vs_actual`, `get_income_expenses`
  and `get_cash_flow` are present before planning anything. An absent tool changes the plan,
  not the promise.
- **Pick the basis and say it.** Purchase date and bill (accrual) date are both legitimate and
  give different totals for the same month. Use the instance's accrual mode when card
  spending dominates and the person is asking about the month they paid; use purchase date
  when they are asking what they bought. Never mix the two inside one table, and state the
  choice in the answer.

## Procedure

1. **Scope.** Fix the month (start and end date), the reporting currency, the workspace and
   the accounting basis. Deduce nothing from the current date about which month is "last".
2. **Map the accounts.** Read `list_accounts` and record each account's display name, type,
   currency, statement close day, payment due day and shared-balance group. This is what lets
   you tell a card's spend from a checking account's outflow, and it exposes accounts that
   are disconnected or missing from the sync.
3. **Pull the totals.** Use `aggregate` grouped by category with the explicit date window,
   `tx_type: expense`, `exclude_transfers: true`, `exclude_ignored: true`, and the accounting
   mode you chose. Then the same window for income. Pull `list_transactions` only for the rows
   you need as evidence — the largest items, the uncategorised ones, and each category's
   outliers.
4. **Reconcile before totalling.** Exclude transfers between the person's own accounts (both
   legs). Count a card purchase and its checking-account payment once, using `is_paid`,
   `effective_bill_date` and `bill_id` to pair them. Count duplicate rows from overlapping
   syncs once (same account, payee, amount and date). Treat each instalment as its own expense
   in the month its bill falls in, and report a series whose later instalments have not been
   imported as a gap rather than as zero.
5. **Report credits separately.** Refunds and reversals are credits, not negative spending.
   Show gross spend, credits, and net only when it is labelled net. A category whose credits
   exceed its spend has a negative net — say so instead of clamping it to zero.
6. **Handle currency properly.** Convert with the rate the instance stored for that date (a
   BRL instance uses the central-bank PTAX series). Quote the pair, the rate and its date. If
   no rate exists for a currency, keep a separate subtotal, exclude it from the converted
   total, and mark that total incomplete. Never fetch your own rate or reuse an older one.
7. **Compare with targets.** Read the budgets and `get_budget_vs_actual` for the month. Report
   per category: target, actual, difference and percentage used, plus the budget's source and
   date. A category with no target is reported as having none; do not invent a target, and do
   not present a national or recommended split as if the person had chosen it.
8. **Income and savings.** Use recorded income only. Report savings as income minus net spend
   and label the rate; if income is absent, zero or partial, report the spend and say the rate
   is not computable instead of producing a number that flatters.
9. **State the coverage.** List what the month does not include: days with no sync, months
   before the first sync, connected accounts with no rows, uncategorised rows (with their
   total), ignored rows, pending rows, and currencies excluded for lack of a rate. Say which
   of these could change the headline number and in which direction.

## Reading the numbers

Distinguish recorded facts from your inference, and say which is which. Card spending dated
late in a month is usually billed in the next one, so a purchase-date view can make a month
look expensive and the following one cheap. A card's outstanding balance is not this month's
bill. A pending row is recorded, not settled. Ignored rows are the person's decision, not
missing data — count them as excluded and name the total. Partial coverage means weights and
shares are shares of the *known* subset; label them that way.

## Writing: not part of this skill

This skill writes nothing. If the person asks to record something while you are here — a
manual holding, a corrected category, a note — that is a separate opt-in capability: it
requires a tool the operator enabled by name plus a database grant, a preview, and explicit
approval before `"apply": true`. Without all three, say the capability is not enabled and
offer to prepare the values for them to enter in the app. Never route around the refusal with
SQL, the HTTP API or a scrape.

## Output

1. **Scope** — workspace, month, accounting basis, reporting currency, as-of date of the sync.
2. **Headline** — net spend, income, savings rate, in one or two sentences.
3. **By category** — table: actual, credits, net, target, difference, % used, with the
   uncategorised total as its own row.
4. **Largest items** — the few transactions behind the biggest categories, with date and payee.
5. **Month over month** — per-category change against the previous month, only where the
   previous month's data is known to be complete.
6. **Coverage and gaps** — missing syncs, pending rows, ignored rows, excluded currencies,
   absent targets, and what each could change.
7. **Sources** — which tools and filters produced each table, so the person can reproduce it.

Report anything skipped or unverified. Do not state a total you cannot reproduce from the
tool output, and do not describe a gap as a small number.

## Reference implementation

`tests/spend_review.py` is a standard-library reference for the arithmetic above —
attribution, transfer and duplicate exclusion, instalments, credits, FX with a missing rate,
budget variance and coverage notes — driven by the fictional fixtures in `tests/fixtures/`.
The agent's job is judgement; this module is the arithmetic, and its suite is the contract.
Run it before trusting your own aggregation:

```sh
cd skills/securo-monthly-spend/tests && python3 -m unittest discover -v
```
