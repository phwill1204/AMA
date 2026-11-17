# Known limitations

## By design

- **Agents never execute.** Every action passes through the deterministic policy engine and, above the thresholds, a treasurer. This adds latency compared with a fully autonomous design.
- **Agent confidence is not a control.** It is shown as context only and never gates approval or execution.
- **Gold is only as current as its sources.** Group liquidity is same-day, not real-time. It depends on bank and ERP feed schedules, and a failed reconciliation deliberately blocks Gold.

## Data and forecasting

- The repository ships with synthetic data only. Real ERP, TMS and bank formats need source-specific ingestion and mapping.
- Forecast accuracy depends on history. Entities with sparse or volatile cash flows fall back to simpler models, and the +30-point target requires an agreed baseline and backtesting before it can be claimed.
- The regulatory data classification is illustrative and is not legal or compliance advice. The [regulatory and accounting assessment](compliance/regulatory-assessment.md) covers EMIR, MiFID II, DORA, NIS2, GDPR, Swedish accounting, IFRS 9 and the EU AI Act, and lists the gaps to close before pilot and production. [ADR 0005](decisions/0005-regulatory-controls-by-design.md) records how guardrails respond to them.

## Execution and integration

- The execution adapters simulate the TMS, bank and SWIFT interfaces. Live execution requires bank onboarding, certificates and TMS integration testing.
- EMIR reports are drafted and validated. Submission to a trade repository is out of scope.

## Platform

- The reference deployment uses a single subscription in Sweden Central, zone-redundant across its three availability zones wherever the service supports it. Surviving the loss of the whole region needs the optional standby DR region ([ADR 0004](decisions/0004-zone-redundancy-and-optional-dr-region.md)). Production requires separate dev, test and prod environments. Countries with data-residency restrictions may need regional landing zones.
- The Fabric layout uses one workspace per medallion layer. For larger estates, consider a single schema-enabled lakehouse per environment ([ADR 0003](decisions/0003-fabric-workspace-layout.md)).
- An F2 capacity suits demonstration volumes only. Size the capacity to real data volumes and refresh frequency (the [cost forecast](production-cost-forecast.md) assumes F16).
- The Fabric deployer authenticates with the signed-in user's Azure CLI token. Automated CI/CD should use a service principal or workload identity.
