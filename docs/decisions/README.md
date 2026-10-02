# Architecture decision records

Short records of significant design decisions, one per file (`NNNN-title.md`). Supersede an ADR with a new one rather than rewriting it.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-agents-propose-deterministic-services-execute.md) | Agents propose; deterministic services validate, approve and execute | Accepted |
| [0002](0002-fabric-medallion-with-reconciliation-gate.md) | Fabric medallion with a reconciliation gate before Gold | Accepted |
| [0003](0003-fabric-workspace-layout.md) | One workspace per medallion layer for the PoV | Accepted (revisit) |
| [0004](0004-zone-redundancy-and-optional-dr-region.md) | Zone-redundant by default; standby DR region optional | Accepted |
| [0005](0005-regulatory-controls-by-design.md) | Regulatory controls by design: agent guardrails plus deterministic checks; accounting evidence stays in Sweden | Accepted |
| [0006](0006-per-agent-model-selection.md) | Per-agent model selection: production models in the PoV (gpt-6-sol, gpt-5.4-mini, mistral-document-ai-2512), promotion gates, usage and cost estimate, pay-as-you-go billing | Accepted |

Template:

```markdown
# NNNN. Title
- Status: Proposed | Accepted | Superseded by NNNN
- Date: YYYY-MM-DD
## Context
## Decision
## Consequences
```
