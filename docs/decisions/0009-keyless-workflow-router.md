# 0009. Keyless workflow router on Container Apps replaces Logic Apps Standard

- Status: Accepted
- Date: 2026-10-08

## Context

The execution lane needs durable hand-offs:

- from Treasurer approval to the pre-execution regulatory check;
- from a `Pass` result to execution;
- from an unconfirmed bank instruction to a delayed reconciliation re-check.

The original design used three Logic Apps Standard workflows: `wf-approval`, `wf-validation-result` and `wf-reconciliation`.

The tenant's governance process enforces `allowSharedKeyAccess=false` on every storage account. The Logic Apps Standard host needs shared-key access to its runtime storage, so the deployed app never started. Zip deploy returned 504 and the runtime APIs timed out. Durable Functions depends on the same kind of host storage.

## Decision

- Run the orchestration as `ca-treasury-workflow-router`, a Container App in the existing zone-redundant environment, with these properties:
  - no ingress;
  - the workflow managed identity (`id-treasury-workflow`);
  - no keys or connection strings.
- It consumes three queues with Service Bus peek-lock:
  - `approval-requests` → `regulatory-checks` (stage `pre-execution`).
  - `regulatory-results` → `execution-requests`, only when the outcome is `Pass` and an instruction hash is present. Every other outcome is held.
  - `reconciliation-events` → a scheduled `execution-results` re-check when the event is `AwaitingConfirmation`. The delay is set by `RECHECK_DELAY_SECONDS`.
- Use deterministic `MessageId`s with Service Bus duplicate detection, so retries are idempotent. Malformed messages are dead-lettered.
- The router holds no business state. Authoritative state stays in the Azure SQL ledger and the WORM evidence archive (ADR 0001).
- Production uses the same design. This is not a PoV-only deviation.

## Alternatives considered

| Option | Why not chosen |
|---|---|
| Logic Apps Standard with a shared-key exception | Needs a tenant-level exception to a security control, and adds a storage account key to manage and rotate. |
| Durable Functions | Has the same dependency on shared-key host storage. |
| Logic Apps Consumption | Its run history holds financial payloads outside our network boundary, and it has no VNet integration for private Service Bus. |
| Agent-owned orchestration | Breaks ADR 0001: agents must not drive execution. |

## Consequences

- The router is fully keyless and private, and it is a fifth service on the platform Container Apps already runs. It needs no extra plan or storage account.
- There is no visual designer or run history. Each hand-off is logged to Application Insights, and the SQL ledger is the audit trail.
- The router is plain Python (`src/services/treasury_services/workflow_router.py`), so its routing rules are unit-tested (`tests/test_execution.py`).
- The Logic App, its WS1 plan, its runtime storage account and four private endpoints were deleted. `snet-logic-apps` is kept but unused. Remove it in the next network change.
- The separate Fabric capacity auto-pause Logic App (Consumption, no storage) is unaffected.
