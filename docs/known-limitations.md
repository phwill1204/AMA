# Known limitations

## By design

- **Agents never execute.** Every action passes through the deterministic policy engine and, above the thresholds, a treasurer. This adds latency compared with a fully autonomous design.
- **Agent confidence is not a control.** It never gates approval or execution. Provenance checks verify access to cited tables and the watermark, not every claim in a briefing.
- **Gold is only as current as its sources.** Same-day liquidity is a target, not a measured SLA. It depends on feed schedules and a successful reconciliation gate. Unavailable Gold reference data blocks execution; age alone does not block the PoV because the age limit is disabled.

## Data and forecasting

- The repository ships with synthetic data only. Real ERP, TMS and bank formats need source-specific ingestion and mapping.
- Forecast accuracy depends on history. The [model promotion gate](../fabric/README.md#cash-forecast-model-promotion) compares a candidate's WAPE with the incumbent's; it does not demonstrate the separate +30-point business target against a frozen legacy baseline.
- The regulatory data classification is illustrative and is not legal or compliance advice. The [regulatory and accounting assessment](compliance/regulatory-assessment.md) describes applicability and proposed controls, not a production compliance determination.

## Execution and integration

- The execution adapters simulate the TMS, bank and SWIFT interfaces. Live execution requires bank onboarding, certificates and TMS integration testing.
- Only [eligible reconciled simulator FX forward fills](agents/regulatory-reporting.md#confirmed-fill-preparation-in-the-portal) can export schema-validated EMIR XML marked **NOT FOR FILING**. Trade-repository filing and acknowledgement are out of scope.
- The demo records the approver but does not enforce separate proposer and approver identities. Agent evaluations use synthetic scores in warn-only mode; the production gate requires fresh evidence and enforcement.

## Platform

- The PoV uses one subscription and runs its Container Apps in Norway East, with core data services in Sweden Central; it has no regional failover. The [production design](architecture/README.md#component-alignment-and-deliberate-differences) has separate environments and a zone-resilient Sweden Central primary, and selects Sweden South for regional recovery ([ADR 0012](decisions/0012-production-zone-resilience-and-backups.md)). The standby is not deployed or proven; region access, service support and recovery tests remain open. Countries with data-residency restrictions may need regional landing zones.
- The Fabric layout uses one workspace per medallion layer. For larger estates, consider a single schema-enabled lakehouse per environment ([ADR 0003](decisions/0003-fabric-workspace-layout.md)).
- An F2 capacity suits demonstration volumes only. Size the capacity to real data volumes and refresh frequency (the [cost forecast](production/production-cost-forecast.md) assumes F16).
- The Fabric deployer authenticates with the signed-in user's Azure CLI token. Automated CI/CD should use a service principal or workload identity.
