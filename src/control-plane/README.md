# Control plane

Placeholder for the deterministic control services. Nothing is deployed yet.

Planned components (target resource group `rg-treasury-control-pov-swc`):

- **Proposal API and policy engine** (Container Apps): validates agent proposals against schema, recalculates policy limits independently and rejects stale data watermarks. It runs the deterministic rules in [`policy/regulatory-checks.json`](policy/regulatory-checks.json) (EMIR, MiFID II, MAR, IFRS 9, transfer pricing, GDPR, AI Act, NIS2, accounting retention); see [ADR 0005](../../docs/decisions/0005-regulatory-controls-by-design.md).
- **Workflow ledger** (Azure SQL, Entra-only auth): proposals, approvals, idempotency keys and reconciliation state.
- **Treasury cycle orchestration** (Logic Apps Standard): owns durable state transitions and approval routing.
- **Command queue** (Service Bus): execution commands sent only after policy and approval pass.

See [architecture §2 and §6](../../docs/treasury-agent-azure-architecture.md).
