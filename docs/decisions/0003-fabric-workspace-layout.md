# 0003. One Fabric workspace per medallion layer for the PoV

- Status: Accepted (revisit before production)
- Date: 2026-09-30

## Context

Current Fabric guidance allows either a workspace per layer or a single workspace with a schema-enabled lakehouse (`bronze`, `silver`, `gold` schemas). Dev, test and prod must be separate workspaces in either pattern. Workspaces carry no direct cost; capacity and storage do.

## Decision

The PoV uses four workspaces (Bronze, Silver, Gold, Governance) on one F2 capacity, to demonstrate clear access boundaries between raw and published data.

## Consequences

- Strong, easily explained layer isolation.
- Across dev/test/prod this becomes 12 workspaces, and cross-workspace pipelines start more Spark sessions on a small capacity.
- For production, consider consolidating to one schema-enabled lakehouse workspace per environment, keeping Governance separate only if isolation is required.
