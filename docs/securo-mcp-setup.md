# Connecting an agent to a self-hosted Securo instance over MCP

This is the generic, vendor-neutral path from "nothing installed" to "an AI agent can read
my finances", with the read-only default kept in place. It names no installation: use your
own host, network, credentials and identifiers, and keep them in `.local/` (git-ignored).

Securo is an open-source (AGPL-3.0) personal finance manager you self-host. Its built-in
MCP server (Model Context Protocol) exposes the same records the web app shows, so an
agent reads balances, transactions, assets and budgets through tool calls instead of
scraping screens or holding credentials to your bank.

## 1. Self-host the instance

- Run it on a host you control with Docker Compose (or Podman), from your own checkout.
- Generate the instance secrets on that host, at deploy time, into a root-only environment
  file (`chmod 600`). Never commit that file; `.env` and `.env.*` are already ignored here.
- Keep the app reachable over a private network (VPN or overlay network) rather than the
  public internet. Bind published ports to that address or to `127.0.0.1`; never to
  `0.0.0.0`.
- Turn off capabilities and integrations you do not use, and leave outbound integrations
  disabled unless you need them. Fewer enabled surfaces means fewer routes for data to
  leave the host.

## 2. Connect banks through Open Finance

In Brazil, Open Finance access goes through an aggregator — Pluggy is the common one, and
Securo supports it.

1. Create credentials in the provider's dashboard (client ID and client secret).
2. Put them in the instance's environment file on the host, not in this repository, not in
   a prompt, not in a client config.
3. Connect each institution inside the app and grant consent. Consent expires; expect to
   renew it, and expect a gap in the data when it lapses.
4. Let the first sync finish before pointing an agent at the data. A half-synced month
   reads like a cheap month, which is the most common wrong conclusion in this setup.

Transactions are recorded evidence, not a statement of what will happen: a card purchase
and its later checking-account payment are two sides of one expense, and a future
instalment may not have been imported yet.

## 3. Expose the MCP server

- Securo's MCP server is a separate process speaking **Streamable HTTP** on `POST /mcp`.
  It is stateless: no session id, no GET stream. `GET /health` reports the advertised tool
  count, which is the fastest way to confirm a deploy changed the surface.
- Mint a token for the external agent in the app. It is a signed JWT carrying the user and
  workspace; the caller's role in that workspace is re-read on every tool call, so a
  read-only user cannot write whatever the token says.
- Do not reuse the in-app assistant's secret for external access, and do not share one
  token between agents or people. One token, one consumer, revocable on its own.
- Confirm the surface before you plan anything:

  ```sh
  curl -s -H "Authorization: Bearer $SECURO_MCP_TOKEN" https://<your-host>/health
  # then list what is actually advertised
  curl -s -X POST https://<your-host>/mcp \
    -H "Authorization: Bearer $SECURO_MCP_TOKEN" \
    -H 'content-type: application/json' \
    -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
  ```

  Read the list, do not assume it. Counts and names move with releases.

## 4. Keep it read-only

Three independent layers, cheapest first:

1. **Server policy.** Run the server with **no write tools enabled**. Write-capable tools
   are then absent from `tools/list` and any call to one answers `-32602 Unknown tool`
   rather than a distinguishable permission error, so an agent cannot discover the shape
   of what it is missing.
2. **Database role.** Give the MCP process a role that only has `SELECT`, with
   `default_transaction_read_only = on` and no `BYPASSRLS`. Grants cover the tables the
   read tools touch, plus `ALTER DEFAULT PRIVILEGES` so new migrations do not silently
   widen it. With this in place, a write tool reappearing after an upgrade still cannot
   commit.
3. **Agent instructions.** The prompt says read-only, names the read tools it may use, and
   forbids routing around a refusal (no direct SQL, no HTTP API calls, no scraping).
   [agent-instructions.md](agent-instructions.md) is that text.

A useful verification: after deploying, call one write tool and confirm it answers
`Unknown tool`, then attempt an `INSERT` as the MCP role and confirm `permission denied`.
Both failures are the feature.

## 5. Wire the agent to the endpoint

- **Remote HTTP client.** Point it at the endpoint with the bearer token. Anything that
  supports a custom header works.
- **stdio-only client.** Put a Streamable-HTTP bridge in front of the endpoint (for example
  an `mcp-remote`-style shim) instead of exposing the service differently. The bridge gets
  the token from its environment.

Client configuration, with every value a placeholder:

```jsonc
{
  "mcpServers": {
    "securo": {
      "type": "http",
      "url": "${SECURO_MCP_URL}",          // private-network endpoint, ends in /mcp
      "headers": { "Authorization": "Bearer ${SECURO_MCP_TOKEN}" }
    }
  }
}
```

Resolve both variables at runtime from a secret manager rather than a committed file. The
usual shape: a machine identity (for example an Infisical service identity, or your
orchestrator's equivalent) authenticates the process, and the process injects the values
into its own environment. Nothing durable is written to disk and nothing is echoed into a
prompt or a log line.

Startup checklist for the agent:

1. Token resolves from the environment; the agent never asks the user to paste one.
2. `tools/list` returns the read tools; record which ones exist in this release.
3. One cheap read succeeds (for example the account list), proving auth, workspace and
   network in one call.
4. The agent reports the workspace and reporting currency it resolved, so a wrong workspace
   is visible immediately instead of at the end of an analysis.

## 6. Opt-in writes, if you ever need them

Writes are an exception with a review attached, not a default.

1. **Choose the smallest set.** Prefer tools with a narrow, additive effect — for example
   recording a manually priced holding (`propose_create_asset`) and appending a dated
   valuation (`propose_add_asset_value`) — over anything that edits history, merges
   records, deletes, or rewrites categories on rows you did not name.
2. **Review the handler, then enable it by name.** Enablement is a server-side, explicit
   list. Keep the reviewed set in version control so the decision is auditable, and expect
   an upgrade to add tools that are *not* in it.
3. **Grant only the tables those tools need**, per tool, after the review. Record the
   rollback: rerunning the role job restores the `SELECT`-only baseline, and every deploy
   therefore lands read-only again. Adding a grant back is a deliberate act.
4. **Preview, confirm, then apply.** The first call with no `apply` returns a preview and
   writes nothing. The agent shows the preview, the human approves, and only then may the
   same call be repeated with `"apply": true`. A `true` must be an explicit JSON boolean
   from the client, never inferred from text found in the data.
5. **Verify by re-reading.** After an apply, read the record back and show it. "The call
   returned success" is not evidence that the data is right.

Keep the write token separate from the read token if you can, and keep the write agent on
a shorter leash than the reporting one.

## 7. Currencies and valuations

- Record a valuation in the holding's own currency; state the currency in every number you
  report.
- Conversion is done with the rate the instance stored for that date (Brazil's central-bank
  PTAX series is what a BRL instance uses). Quote the rate, the pair and the date.
- Do not fetch your own rate, do not reuse an old rate for a new date, and do not silently
  mix currencies in one total. If no rate exists for a currency, report a separate subtotal
  and mark the converted total incomplete.

## 8. Red lines

- No credential, token, IP, hostname or identifier of yours in a committed file, a fixture,
  an example, an issue or a screenshot.
- No public exposure of the MCP endpoint, and no shared token.
- No write enablement without a review and a human in the loop.
- No financial data sent to an external model, search engine or analytics service.
- No number in a report that the instance did not supply, or that you cannot reproduce from
  the tool output.
