# Architecture decision records

Short records of significant design decisions, one per file (`NNNN-title.md`). Supersede an ADR with a new one rather than rewriting it.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-agents-propose-deterministic-services-execute.md) | Agents propose; deterministic services validate, auto-approve within limits (Treasurer above) and execute | Accepted |
| [0002](0002-fabric-medallion-with-reconciliation-gate.md) | Fabric medallion with a reconciliation gate before Gold | Accepted |
| [0003](0003-fabric-workspace-layout.md) | One workspace per medallion layer for the PoV | Accepted (revisit) |
| [0004](0004-zone-redundancy-and-optional-dr-region.md) | Zone-redundant by default; standby DR region optional | Superseded by 0012 (Sweden South selected as DR target) |
| [0005](0005-regulatory-controls-by-design.md) | Regulatory controls by design: agent guardrails plus deterministic checks; accounting evidence stays in Sweden | Accepted |
| [0006](0006-per-agent-model-selection.md) | Per-agent model selection: production models in the PoV (gpt-6-sol, gpt-5.4-mini, Azure Document Intelligence), promotion gates, usage and cost estimate, pay-as-you-go billing | Accepted |
| [0007](0007-treasurer-portal-front-end.md) | Treasurer portal on Container Apps calls a separate Control API; native charts in production, Power BI retained only in the PoV; Rayfin/Fabric Apps deferred until GA | Accepted (revisit at Fabric Apps GA) |
| [0008](0008-foundry-agent-network-injection.md) | Foundry Agent Service Standard setup with network injection into a dedicated subnet; own Cosmos DB, Storage and AI Search; client-side tools fallback by parameter | Accepted |
| [0009](0009-keyless-workflow-router.md) | Keyless workflow router on Container Apps replaces Logic Apps Standard for execution-lane orchestration (tenant blocks shared-key storage) | Accepted |
| [0010 (PoV costs)](0010-pov-cost-optimisation.md) | Developer APIM, optional Foundry state services and 30-day interactive telemetry for the PoV | Accepted for PoV |
| [0010 (Real-time data)](0010-real-time-intelligence-hot-path.md) | Two-speed data platform: Fabric Real-Time Intelligence (Eventstream, Eventhouse, Activator) hot path for intraday balances, FX quotes and freshness; batch medallion stays authoritative | Accepted (production only; not in PoV) |
| [0011](0011-fabric-batch-ml-cash-forecast.md) | Fabric Spark ML batch scoring, recursive 13-week backtesting, monthly retraining and no online endpoint for cash forecasting | Accepted |
| [0012](0012-production-zone-resilience-and-backups.md) | Sweden Central zone resilience, backups and Sweden South as the production DR target | Accepted (DR readiness unverified) |
| [0013](0013-async-agent-runs-and-briefing-cache.md) | Asynchronous agent runs with progress and cached briefings | Accepted |
| [0014](0014-production-edge-and-security-hardening.md) | Production edge (WAF), private access, mandatory controls and AI protection | Accepted |
| [0015](0015-deterministic-funding-guardrails.md) | Deterministic funding guardrails at proposal and pre-execution time | Accepted |

```markdown
# NNNN. Title
- Status: Proposed | Accepted | Superseded by NNNN
- Date: YYYY-MM-DD
## Context
## Decision
## Consequences
```
