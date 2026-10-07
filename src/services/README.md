# Treasury services

These are the Python services behind the Valeron treasury agents. All of them ship in one container image (`Dockerfile`, with `src/` as the build context). The `SERVICE` environment variable chooses which FastAPI app uvicorn starts.

| `SERVICE` | Role | Ingress |
|---|---|---|
| `control_api` | The single API used by the portal and agents. It handles Entra JWT validation and role checks, Gold reads, proposals, approvals with four-eyes control, ledger and evidence writes, and the decision events. | Behind the agent APIM at `/treasury` |
| `agent_runner` | Runs the Foundry agents with allow-listed tools (`query_gold`, `submit_proposal`). It stamps provenance on each proposal and queues it for policy checks. Agents never execute anything. | Internal only, called by `control_api` |
| `policy_engine` | A Service Bus consumer. It evaluates proposals against `control-plane/policy/regulatory-checks.json` and writes `PolicyPassed`/`PolicyRejected` to the ledger. | None (worker) |
| `portal_app` | The treasurer portal: an MSAL SPA served under a strict CSP. Settings come from `/config.json`. | Behind the agent APIM at `/portal/` |

The migrator job uses the same image with the command `python -m treasury_services.migrate`. It applies `sql/001_ledger.sql` and creates the contained database users given in `SQL_USERS`.

## Environment variables

| Variable | Used by | Notes |
|---|---|---|
| `TENANT_ID`, `API_CLIENT_ID` | all | Used to validate Entra tokens. The audience is `api://{API_CLIENT_ID}`. |
| `AZURE_CLIENT_ID` | all | The client ID of the user-assigned managed identity. |
| `SQL_SERVER`, `SQL_DATABASE` | control_api, policy_engine, migrate | The ledger database. Default database: `sqldb-treasury-ledger`. |
| `GOLD_SQL_SERVER`, `GOLD_DATABASE` | control_api | The Fabric warehouse SQL endpoint. Default database: `wh_treasury_gold`. |
| `SERVICEBUS_FQDN` | control_api, agent_runner, policy_engine | The proposal and decision queues. |
| `AUDIT_BLOB_ENDPOINT` | control_api | The WORM evidence container. |
| `AGENT_RUNNER_URL` | control_api | The internal FQDN of the agent-runner. |
| `CONTROL_API_IDENTITY_CLIENT_ID`, `AGENT_GATEWAY_URL` | agent_runner | The agent calls Gold back through the agent APIM using its own identity. |
| `FOUNDRY_PROJECT_ENDPOINT` | agent_runner | The Foundry project endpoint (network-injected). |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | all | Optional. Local auth is off, so the managed identity needs the Monitoring Metrics Publisher role. |
| `MAX_DATA_AGE_HOURS` | control_api, policy_engine | Default `36`. The PoV sets `0` (the check is disabled) because the synthetic Gold data is static. |
| `REQUIRE_DISTINCT_APPROVER` | control_api | Default `true`. The PoV uses `false` so a single tester can both run and approve. |
| `POLICY_VERSION` | policy_engine | Default `2026.09-draft`. |
| `TREASURY_ASSETS` | all | Optional override for the location of the agent and policy assets. |
| `SPA_CLIENT_ID`, `PORTAL_REDIRECT_URI`, `API_BASE_URL`, `POWERBI_REPORT_ID`, `ENVIRONMENT_LABEL` | portal_app | These are returned to the SPA through `/config.json`. |
| `SQL_USERS` | migrate | Takes `name|clientId|role;...`. The role is either `treasury_control_api` or `treasury_policy_engine`. |

## Build

Docker is not required. ACR builds the image remotely:

```powershell
az acr build -r <acr-name> -t treasury-services:<tag> -f services/Dockerfile src
```

## Tests

The tests run offline. Azure, SQL and Foundry are all faked.

```powershell
pip install -r src/services/requirements.txt
python -m unittest discover -s tests -v
```
