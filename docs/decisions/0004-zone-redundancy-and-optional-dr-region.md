# 0004. Zone-redundant by default, standby DR region optional

- Status: Superseded by 0012 (DR region decision narrowed: Sweden South is the selected production DR target)
- Date: 2026-09-30

## Context

Treasury execution and same-day liquidity must survive a datacentre failure. Sweden Central has three availability zones. Its Azure pair, Sweden South, is a restricted-access region: passive replication works there, but running compute needs a Microsoft access request. Several zone settings can only be set when a resource is created: the Container Apps environment, API Management Standard v2, Application Gateway, Azure Firewall and public IPs.

## Decision

- Make every component zone-redundant in Sweden Central where the service supports it. The settings for each component are in `.azure/deployment-plan.md` section 6.6.
- Put creation-time zone settings in the workload Bicep before first deployment.
- Use a minimum of three replicas (one per zone) for AI Search and the critical Container Apps.
- Execution fails closed whenever a control-plane dependency is unavailable.
- This ADR originally left a standby DR region optional. [ADR 0012](0012-production-zone-resilience-and-backups.md) supersedes that: Sweden South is the selected production regional DR target, using warm standby for data and pilot light for compute (section 6.7). It is not deployed, its Microsoft access request and recovery targets are unverified, and Fabric is recovered by rebuild because Sweden South has no Fabric capacity.

## Consequences

- Losing one zone causes no data loss and needs no manual failover.
- Zone redundancy increases cost: Search replicas, Container Apps replicas that never scale to zero, and minimum Application Gateway instances.
- Fabric regional recovery depends on asynchronous OneLake replication plus a scripted rebuild, so its RPO and RTO must be proven by testing.
- No existing resource needed redeploying: only resource groups and the Fabric F2 capacity exist, and Fabric is already platform zone-redundant.
