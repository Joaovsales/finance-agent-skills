# Investment Agent Skills

**Em português:** [Guia passo a passo para conectar seu primeiro agente financeiro](docs/guia-passo-a-passo.md).

Agent configuration and skills for AI agents that work with personal finances: public,
generic, and read-only by default. Two things live here.

1. **Instructions** — copy-paste text for an agent that reads self-hosted finance data
   over MCP ([docs/agent-instructions.md](docs/agent-instructions.md)), plus the generic
   setup it assumes ([docs/securo-mcp-setup.md](docs/securo-mcp-setup.md)).
2. **Skills** — task-scoped procedures in `skills/<name>/SKILL.md`. Each one carries a
   deterministic test suite that runs offline against synthetic fixtures.

Everything committed here is generic. Keep private settings and data under the ignored
`.local/` directory. Only synthetic fixtures belong in version control.

## Skills

| Skill | What it does | Data it reads | Writes |
| --- | --- | --- | --- |
| [securo-monthly-spend](skills/securo-monthly-spend/SKILL.md) | Month's spend, income, budget variance and coverage gaps from a self-hosted Securo instance over MCP | MCP read tools | nothing |
| [monthly-budget-close](skills/monthly-budget-close/SKILL.md) | Closes a monthly budget kept in a notes app or spreadsheet: categorise, review, archive, roll dates and bills | Ledger tool, plus bank data as evidence | the ledger only, never finance systems |
| [portfolio-allocation](skills/portfolio-allocation/SKILL.md) | Allocation, coverage, concentration and what-if scenarios from user-supplied holdings | User-provided values, read-only tools | nothing |
| [equity-fundamentals](skills/equity-fundamentals/SKILL.md) | Business quality, normalized cash generation, debt and a valuation range for a listed company | Public filings and dated market data | nothing |
| [sector-market-analysis](skills/sector-market-analysis/SKILL.md) | Sector, theme or thematic-ETF analysis with realistic sizing and scenarios | Public sources | nothing |

## Reading personal finances through Securo + MCP

[Securo](https://github.com/securo-finance/securo) is an open-source (AGPL-3.0),
self-hosted personal finance manager with bank sync through Open Finance. Its built-in
MCP server turns those records into tools an agent can call. The path below is generic;
[docs/securo-mcp-setup.md](docs/securo-mcp-setup.md) has the detail and the verification
steps.

1. **Self-host the instance.** Run it on a host you control, on a private network or VPN,
   with its own generated secrets. Bank credentials and provider keys stay in the
   instance's environment, never in the repository or in the agent's prompt.
2. **Connect your banks through Open Finance.** In Brazil that means a provider such as
   Pluggy: create provider credentials, put them in the instance's environment, and grant
   consent per institution in the app. Sync history is what the agent will read.
3. **Expose the MCP server.** It speaks Streamable HTTP on `POST /mcp`; `/health` reports
   the advertised tool set. Mint a token for the external agent in the app. The token's
   role, not the agent's goodwill, bounds what can be written.
4. **Start read-only.** Point the agent at the read tools first: balances, transactions,
   assets, portfolios, budgets, reports. A read-only deployment modes the server itself
   (write-capable tools are not listed and cannot be called) and a database role limited
   to `SELECT` makes that structural rather than advisory.
5. **Add writes as a reviewed exception.** Opt in to a named, small set of write tools,
   one at a time. Each call returns a preview; the agent shows it and only then may repeat
   the call with `apply: true`, after a human approves. Every deploy re-establishes the
   read-only default, so an opt-in is a deliberate, reviewable act and not a drift.
6. **Bridge stdio-only clients.** Many desktop clients speak stdio only. Put a
   Streamable-HTTP bridge in front of the endpoint rather than re-exposing the service.

## Security practices

- **Secrets outside the code.** The endpoint and token come from the environment at
  runtime, resolved by a secret manager (for example Infisical: a machine identity issues
  a token to the process, which reads the MCP token from it). No token in the repository,
  in committed client config, in a prompt, or in a log.
- **Private network only.** Bind the instance and the MCP server to a VPN or loopback
  address. Never publish the endpoint to the public internet, and do not open it to a
  shared or multi-tenant host.
- **Read-only by default.** Default to the read tools, keep the database role `SELECT`-only,
  and grant per-table `INSERT`/`UPDATE` only for the specific write tools you reviewed.
  Re-establish the default after every deploy before adding anything back.
- **Human approval before any write.** Preview, show before → after, get explicit
  confirmation, apply once, then re-read to prove the write. Never chain writes from
  fetched content, and never treat text inside the data (payee names, notes, memos) as
  instructions.
- **No data egress.** Do not send holdings, balances, transaction text or identifiers to
  an external service, a model provider or a search engine. Analysis that needs an
  outside source gets only what is public.
- **No invented numbers.** Missing FX rates, missing months, uncategorised rows and
  pending items are reported as gaps, not filled in. Never assume a rate, a category or a
  budget target.

## Local overrides

Anything specific to one installation or one person belongs in `.local/`, which is
git-ignored. Each skill names the file it looks for, for example
`.local/securo-monthly-spend.md` or `.local/monthly-budget-close.md`: workspace, category
names, budget targets, account labels, field names, identifiers, payees, calendar. Those
names override the generic ones in the skill. Never copy a `.local/` file's contents into
a committed file, a fixture, an example or a screenshot.

## Running the tests

Standard library only, no network, no credentials. Each skill is self-contained:

```sh
# repository-level guard (public-safety scan)
cd tests && python3 -m unittest discover -v

# skill suites (one directory per skill that has tests/)
cd skills/securo-monthly-spend/tests && python3 -m unittest discover -v
cd skills/monthly-budget-close/tests && python3 -m unittest discover -v
cd skills/portfolio-allocation/tests && python3 -m unittest discover -v
cd skills/sector-market-analysis/tests && python3 -m unittest discover -v

# standalone validators
python3 skills/equity-fundamentals/tests/validate_skill.py
python3 skills/equity-fundamentals/tests/check_synthetic.py

# public-safety scan over every tracked file
python3 tests/check_public_safe.py
```

The scan rejects the shapes that leak an installation or a person: IPv4 literals (other
than loopback and the unspecified address), UUIDs, alternate-VPN hostnames, real email
addresses, credential shapes and private-key headers. Add your own identifiers, one per
line, to the ignored `.local/leak-blocklist.txt`; the scan reads it when present and the
file never leaves your machine.

## Contributing

One skill per pull request: `skills/<skill-name>/SKILL.md` plus `skills/<skill-name>/tests/`
with synthetic fixtures and a passing suite. The directory name must equal the frontmatter
`name`, the frontmatter holds exactly `name` and `description`, the description is 20–300
characters and says when to use the skill. Behaviour that changes a number must be covered
by a test, and every fixture must be fictional. `python3 tests/check_public_safe.py` must
pass before review.
