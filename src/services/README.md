# Treasury services

These are the Python services behind the Valeron treasury agents. All of them ship in one container image (`Dockerfile`, with `src/` as the build context). The `SERVICE` environment variable chooses which FastAPI app uvicorn starts.

| `SERVICE` | Role | Ingress |
|---|---|---|
| `control_api` | The single API used by the portal and agents. It handles Entra JWT validation and role checks, Gold reads, proposals, approvals with four-eyes control, ledger and evidence writes, and the decision events. Agent runs are asynchronous: `POST /agents/{name}/runs` returns 202 with a run id, the runner reports progress and the result on Service Bus, and the portal polls `GET /agents/runs/{id}`. Completed briefings are cached in `treasury.agent_runs` by agent, question and entities. | Behind the agent APIM at `/treasury` |
| `agent_runner` | Consumes queued run requests and runs the Foundry agents with allow-listed tools (`query_gold`, `submit_proposal`). Model-facing Gold results default to 25 rows and are capped at 40. It stamps provenance and a 24-hour expiry from submission on each proposal and queues it for policy checks. Agents never execute anything. | Internal worker; its health endpoint uses internal ingress |
| `policy_engine` | A Service Bus consumer. It evaluates proposals against `control-plane/policy/regulatory-checks.json` and applies the funding guardrails (`guardrails.py`, `GR-*`, ADR 0015: Blocked or routed to a person), then writes `PolicyPassed`/`PolicyRejected` to the ledger. | None (worker) |
| `regulatory_validator` | Task 5. Consumes `regulatory-checks`. Re-verifies an approved proposal against the ledger, its WORM evidence hash, the policy rules and current Gold limits (mandate, liquidity headroom, counterparty utilisation, FX), re-runs the funding guardrails (a routed rule needs a person's approval, not delegated authority), then builds the deterministic instruction and its SHA-256. Writes the result to WORM and `regulatory-results`. | None (worker) |
| `execution_adapter` | Task 5. Consumes `execution-requests`. Refuses anything without a stored `Pass` whose hash matches, then `POST`s the instruction through the execution APIM with `Idempotency-Key = executionId`, using the only identity holding `Treasury.Execute`. | None (worker) |
| `reconciliation` | Task 5. Consumes `execution-results`. Reads the bank confirmation through the execution APIM (`Treasury.Confirmations.Read`) and compares currency, amount, counterparty and value date: Matched, PartialFill, Break or AwaitingConfirmation (re-checked by `workflow_router`; a Break after `MAX_RECON_ATTEMPTS`, rule RC-EMIR-05). | None (worker) |
| `workflow_router` | Task 5. The three execution-lane hand-offs: `approval-requests` to `regulatory-checks` (stage `pre-execution`), `regulatory-results` to `execution-requests` (`Pass` with an instruction hash only), and `reconciliation-events` to `execution-results` as a scheduled re-check (`RECHECK_DELAY_SECONDS`, default 60). Stateless, keyless (workflow managed identity on Service Bus only), deterministic message IDs. It replaces the Logic Apps Standard workflows (deployment plan 6.5.1). | None (worker) |
| `bank_simulator` | Task 5, PoV only. Stands in for the TMS/bank behind the execution APIM: idempotent `POST /instructions` and delayed `GET /instructions/{id}` confirmations with partial fills and holiday rolls. | VNet only, the execution APIM backend |
| `portal_app` | The treasurer portal: an MSAL SPA served under a strict CSP. Settings come from `/config.json`. | Behind the agent APIM at `/portal/` |

The migrator job uses the same image with the command `python -m treasury_services.migrate`. It applies `sql/001_ledger.sql`, `sql/002_execution.sql` and `sql/003_agent_runs.sql` and creates the contained database users given in `SQL_USERS`.

## Environment variables

| Variable | Used by | Notes |
|---|---|---|
| `TENANT_ID`, `API_CLIENT_ID` | all | Used to validate Entra tokens. The audience is `api://{API_CLIENT_ID}`. |
| `AZURE_CLIENT_ID` | all | The client ID of the user-assigned managed identity. |
| `SQL_SERVER`, `SQL_DATABASE` | control_api, policy_engine, migrate | The ledger database. Default database: `sqldb-treasury-ledger`. |
| `GOLD_SQL_SERVER`, `GOLD_DATABASE` | control_api | The Fabric warehouse SQL endpoint. Default database: `wh_treasury_gold`. |
| `SERVICEBUS_FQDN` | control_api, agent_runner, policy_engine | Agent-run request queue, the session-enabled result and progress queue, plus the proposal and decision queues. |
| `AUDIT_BLOB_ENDPOINT` | control_api | The WORM evidence container. |
| `AGENT_CACHE_TTL_MINUTES`, `AGENT_RUN_MAX_SECONDS` | control_api | Defaults `360` and `600`. A cached briefing is reused within the TTL while the Gold data date is unchanged. A run unfinished after the ceiling is failed. |
| `CONTROL_API_IDENTITY_CLIENT_ID`, `AGENT_GATEWAY_URL` | agent_runner | The agent calls Gold back through the agent APIM using its own identity. |
| `FOUNDRY_PROJECT_ENDPOINT` | agent_runner | The Foundry project endpoint (network-injected). |

Each agent-run response includes model-reported token usage and a dated retail-cost estimate. The runner also emits
one privacy-safe `TreasuryAgentRequestCost` event plus token, cost and duration metrics to Application Insights.
See [`docs/runbooks/agent-request-cost-observability.md`](../../docs/runbooks/agent-request-cost-observability.md)
for the scope, limitations and KQL queries.
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | all | Optional. Local auth is off, so the managed identity needs the Monitoring Metrics Publisher role. |
| `MAX_DATA_AGE_HOURS` | control_api, policy_engine | Default `36`. The PoV sets `0` (the check is disabled) because the synthetic Gold data is static. |
| `REQUIRE_DISTINCT_APPROVER` | control_api | Default `true`. The PoV uses `false` so a single tester can both run and approve. |
| `POLICY_VERSION` | policy_engine | Default `2026.09-draft`. |
| `TREASURY_ASSETS` | all | Optional override for the location of the agent and policy assets. |
| `SPA_CLIENT_ID`, `PORTAL_REDIRECT_URI`, `API_BASE_URL`, `POWERBI_REPORT_ID`, `ENVIRONMENT_LABEL` | portal_app | These are returned to the SPA through `/config.json`. |
| `EXECUTION_GATEWAY_URL`, `EXECUTION_API_CLIENT_ID` | execution_adapter, reconciliation | The execution APIM `/execution` base URL and the app ID whose token audience it accepts. |
| `RUNTIME_BLOB_ENDPOINT`, `SIMULATOR_CONTAINER` | bank_simulator | Simulator state. Default container `bank-simulator`. |
| `CONFIRM_DELAY_SECONDS`, `MAX_RECON_ATTEMPTS` | bank_simulator, reconciliation | Defaults `45` and `6`. |
| `SQL_USERS` | migrate | Takes `name|clientId|role;...`. The role is one of `treasury_control_api`, `treasury_policy_engine`, `treasury_regulatory_validator`, `treasury_execution_adapter` or `treasury_reconciliation`. |

## Proposal validity and data age

The runner assigns `expiresAt` from its UTC submission time plus **24 hours**, overriding any model-supplied value.
It returns the assigned expiry to the agent; `dataAsOf` remains the date of the Gold evidence. An old data watermark
cannot make a newly submitted proposal already expired, nor does a new expiry make old source data fresh.

The policy engine checks expiry against the current clock. `PE-FRESH-01` verifies only that `dataAsOf` matches
the observed Gold watermark and explicitly says when data-age enforcement is disabled. `PE-FRESH-02` independently
blocks data older than `MAX_DATA_AGE_HOURS` when enabled, and records a pass for data within the limit. The configured
36-hour default and the static-data PoV's `0` override are unchanged. Pre-execution validation repeats these checks.
Informational `ForecastReview` notes still require valid evidence but do not require approval or expiry enforcement.

Existing rejected proposals and cached briefings are not rewritten or renewed. After deploying this change, request
a fresh analysis (rather than a cached briefing) to create a proposal under the corrected expiry rule.

## Build

Docker is not required. ACR builds the image remotely:

```powershell
az acr build -r <acr-name> -t treasury-services:<tag> -f services/Dockerfile src
```

## Tests

The EMIR download validates against ESMA's DATTAR 1.1.0 schema. The image build downloads and
checksum-verifies the schema. To run the same integration test locally, set `ESMA_EMIR_SCHEMA_ZIP`
to the downloaded [ESMA incoming messages archive](https://www.esma.europa.eu/sites/default/files/emir_refit_-_incoming_messages_-_final_-_v1.0.0.zip).

The tests run offline. Azure, SQL and Foundry are all faked.

```powershell
pip install -r src/services/requirements.txt
python -m unittest discover -s tests -v
```
