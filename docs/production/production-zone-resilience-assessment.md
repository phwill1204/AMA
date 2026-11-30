# Production zone resilience and backup assessment

**Assessment date:** 2026-10-20  
**Azure subscription:** `ME-MngEnvMCAP778902-phwill-1`  
**Primary analytical region:** Sweden Central  
**Container Apps region:** Norway East (capacity workaround recorded in the deployment plan)

This assessment compares the deployed proof of value (PoV) with the production architecture. The objective is that every service that supports availability zones is zone resilient, while state and configuration also have an appropriate backup or reconstruction path.

The [Sweden South regional recovery design](../architecture/treasury-agent-azure-architecture.md#sweden-south-regional-recovery)
is separate from this dated zone assessment. It is selected for production but not deployed or validated.

Costs are indicative Azure retail list prices in USD for 730 hours per month, retrieved on the assessment date. They exclude negotiated discounts, reservations, taxes, data transfer, transactions, storage growth and application request charges.

## Executive findings

The platform services that provide zone resilience automatically are already protected: Fabric, Service Bus, Event Grid, Azure Container Registry and Key Vault. The deployed storage accounts are also correctly configured as ZRS or GZRS.

The material gaps are:

1. Both deployed API Management gateways use the Developer tier, which isn't zone resilient or suitable for production.
2. The Container Apps environment is zone redundant, but every application has only one minimum replica. A replica in the failed zone must be replaced before the application recovers.
3. The SQL ledger is zone redundant, but it uses General Purpose serverless rather than the production Business Critical design.
4. The SQL ledger has only seven days of point-in-time retention, uses zone-redundant rather than geo-zone-redundant backup storage, and has no long-term retention policy.
5. Production AI Search requires three replicas. No customer-managed Search or Cosmos DB resource was visible in the live subscription inventory at assessment time, so the Foundry Standard agent-state dependencies must be verified or redeployed explicitly.
6. Fabric protects OneLake data only when the capacity disaster-recovery setting and regional pairing support it. Fabric item definitions and several item types still need a customer-owned reconstruction process.

## Live zone-resilience assessment

| Component | Live configuration | Zone-resilient now? | Production action | Indicative monthly difference |
|---|---|---:|---|---:|
| Microsoft Fabric | F2, Sweden Central | Yes, platform managed | No zone change. Enable the Fabric capacity DR setting if the paired region supports the workload, and retain the scripted rebuild path | **$0** for zone resilience |
| Fabric Gold Lakehouse/Warehouse | OneLake-backed | Yes, platform managed | Keep atomic Gold publication and the previous successful run. Retain independent reconstruction inputs and test a rebuild; do not assume OneLake replication in Sweden South | Zone resilience included; recovery storage and operations are usage based |
| Foundry account and model endpoints | S0, Sweden Central | Platform managed; no customer zone switch | Deploy alternate regional endpoints for regional DR, not zone resilience. Keep agents stateless | **$0** zone surcharge; secondary inference is usage based |
| AI Search | Customer-managed resource not visible in the live inventory | Not verified | Production S1 with three replicas for read/write availability and best-effort zone distribution | **$735.84 total**, **+$490.56** versus one S1 replica |
| Foundry Cosmos DB state | Customer-managed resource not visible in the live inventory | Not verified | Standard agent mode must use an explicitly managed, zone-redundant Cosmos DB account with continuous backup | Zone redundancy has no separate RU surcharge; backup and regional replication depend on configured throughput and storage |
| Service Bus | Premium, one messaging unit, `zoneRedundant=true` | Yes | No zone change. Use Geo-Replication separately for regional DR | **$0** |
| Agent APIM | Developer, one unit | No | Standard v2, zone redundancy enabled, two units | See APIM calculation below |
| Execution APIM | Developer, one unit | No | Standard v2, zone redundancy enabled, two units | See APIM calculation below |
| Container Apps environment | Internal, zone redundant, Norway East | Yes at environment level | Keep the creation-time zone setting | **$0** environment surcharge |
| Container Apps applications | Nine apps, each `minReplicas=1` | No at application level | Production control-plane apps use `minReplicas=3`; the bank simulator is PoV-only | About **+$165.58/month** idle baseline for the eight production apps |
| Event Grid system topics | Sweden Central | Yes, automatic | Keep retry, dead-letter and idempotent consumer configuration | **$0** |
| Event Hubs | Not deployed | Not applicable | If added for a non-Fabric streaming source, deploy in a zone-enabled region; zone resilience is platform managed | **$0** zone surcharge |
| Fabric Data Factory | Fabric-managed pipelines | Yes, platform managed | Preserve idempotent activities, watermarks and Git-managed definitions | **$0** |
| SQL ledger | `GP_S_Gen5`, 2 vCore max, 0.5 vCore minimum, 60-minute auto-pause, zone redundant | Yes, but not the selected production tier | Business Critical Gen5, 2 vCore, provisioned, zone redundant | See SQL calculation below |
| Runtime storage | Standard ZRS | Yes | Keep ZRS | **$0** |
| Audit/evidence storage | Standard GZRS | Yes | Keep GZRS, immutability and legal holds | **$0** |
| Container Registry | Premium; the legacy property reports disabled | Yes | No action. ACR is automatically zone redundant in supported regions regardless of the legacy property | **$0** |
| Key Vault | Standard/Premium service in Sweden Central | Yes, platform managed | Keep soft delete and purge protection; use a separate recovery vault for regional DR if required | **$0** |
| Logic App used to pause Fabric | Consumption workflow | Yes, platform managed | No action; it isn't in the financial execution path | **$0** |

## Cost calculations

### API Management

The live gateways are Developer tier. The current production Bicep decision is Standard v2 with zone redundancy and two units per gateway.

| Configuration | Two gateways/month |
|---|---:|
| Current: Developer, one unit each | $96.07 |
| Minimum zone-capable: Standard v2, one primary unit each | $1,825.00 |
| Production decision: Standard v2, two units each | $3,124.40 |
| **Production increase over current** | **$3,028.33** |

Standard v2 pricing also includes per-call charges. The table covers standing unit cost only. Two units provide capacity headroom as well as zone resilience; current Microsoft guidance allows a single Standard v2 unit to be zone redundant, but the second unit reduces the performance impact of losing capacity.

### Container Apps

The environment itself has zone redundancy enabled, which has no separate surcharge. The gap is the minimum application replica count.

The eight production applications currently represented in the PoV require approximately **$82.79/month** for one continuously idle replica at their configured CPU and memory sizes. Moving from one to three minimum replicas adds two idle replicas:

```text
2 × $82.79 = approximately $165.58/month
```

This is an idle baseline. Active vCPU, memory and request charges can make the actual increase larger. The PoV-only bank simulator is excluded; setting all nine deployed apps to three replicas would add approximately **$177.40/month**.

### Azure AI Search

An S1 replica in Sweden Central is approximately **$245.28/month**.

| Replicas | Monthly cost | Purpose |
|---:|---:|---|
| 1 | $245.28 | PoV only; maintenance and zone events can interrupt service |
| 2 | $490.56 | Read-only SLA and better maintenance resilience |
| 3 | $735.84 | Read/write SLA and best-effort distribution across three zones |

The production increase from one to three replicas is approximately **$490.56/month**.

### SQL ledger

The ledger is already zone redundant, but it is **not Business Critical**. Its live settings are:

- General Purpose serverless, Gen5.
- Maximum 2 vCores and minimum 0.5 vCore while active.
- Auto-pause after 60 minutes.
- Zone-redundant compute and data.
- Maximum data size 32 GiB.

The production decision is Business Critical Gen5, 2 vCores, provisioned and zone redundant.

| SQL compute | Indicative monthly compute |
|---|---:|
| Current serverless when paused | $0 |
| Current serverless continuously active at 0.5 vCore minimum | $335.18 |
| Current serverless continuously active at 2 vCores maximum | $1,340.71 |
| Business Critical Gen5, 2 vCores | **$488.92** |

The exact increase can't be stated as one number because the current database auto-pauses and bills according to active vCore-seconds. Relative to continuous operation at the current minimum, Business Critical adds about **$153.75/month**. If the current database averages more than approximately 0.73 active vCores, Business Critical compute can cost less than the zone-redundant serverless configuration.

At the full 32 GiB configured maximum, indicative storage is approximately:

- General Purpose zone-redundant storage: **$8.77/month**.
- Business Critical storage: **$9.52/month**.
- Difference: approximately **$0.75/month**.

Business Critical includes multiple high-availability replicas. Enabling zone distribution for those replicas doesn't add a separate zone charge.

## SQL ledger backup resilience

### What is built in now

Azure SQL currently provides:

- A full backup every week.
- Differential backups every 12 hours.
- Transaction log backups approximately every 10 minutes.
- Point-in-time restore for **7 days**.
- Zone-redundant backup storage.
- An earliest currently available restore point exposed by the service.

These controls protect against database corruption, accidental changes and the loss of one availability zone.

### Current gaps

- Zone-redundant backup storage doesn't protect against loss of the entire Sweden Central region.
- Long-term retention is disabled.
- Immutable long-term retention is disabled.
- No failover group or active geo-secondary is deployed.
- A restore test and evidence schedule isn't recorded.

### Production backup decision

1. Change short-term backup storage from `Zone` to `GeoZone` where supported, so backups retain zone resilience and are copied to the paired region.
2. Increase point-in-time retention from 7 to **35 days**.
3. Configure immutable long-term retention, subject to the final legal retention schedule:
   - weekly backups for 12 weeks;
   - monthly backups for 12 months;
   - yearly backups for 7 years.
4. Verify support for a Sweden South geo-secondary/failover group and exercise regional recovery against the 1 hour RPO and 4 hours RTO objectives. Backups alone don't meet a low RTO.
5. Perform quarterly restore tests into an isolated subscription and retain the results as audit evidence.
6. Continue writing approval, execution and regulatory evidence to immutable GZRS Blob Storage. SQL backup isn't the statutory evidence archive.

Indicative LTR storage is **$0.0595 per retained GB-month** for RA-GZRS. Cost depends on compressed backup size and the number of retained recovery points. A conservative upper-bound example using 32 GiB and 31 retained full backups is:

```text
32 GiB × 31 copies × $0.0595 = approximately $59.02/month
```

Actual cost should be lower while the ledger is small, but grows with retained backup volume.

## Backup and reconstruction requirements for other components

Zone redundancy protects against infrastructure failure. It doesn't protect against deletion, corruption, faulty deployments or regional loss. The following component-specific controls are required.

| Component | Traditional backup needed? | Required protection |
|---|---|---|
| Fabric OneLake data | Yes, for critical source and reconstruction data | Enable the capacity DR setting where supported. Retain authoritative raw inputs and immutable evidence in GZRS Storage. Test copying Lakehouse Delta tables and `_delta_log` into a recovery capacity |
| Fabric notebooks, pipelines, semantic models and SQL | Configuration backup rather than data backup | Keep definitions in Git and deploy through CI/CD. Export item definitions that aren't completely represented in source control |
| Fabric Gold | Rebuildable, but retain recovery points | Publish by run/version, retain the previous successful Gold version and rebuild from reconciled Silver or authoritative sources |
| Foundry agents | No durable conversational state should be authoritative | Store agent instructions, tool schemas and deployment configuration in Git. Use a secondary model deployment for regional DR |
| Foundry Cosmos DB state | Yes if Standard agent mode retains threads or files | Continuous backup, zone redundancy and an approved regional strategy. Durable business state remains in SQL |
| AI Search | No authoritative backup | Keep source documents in GZRS Storage and index definitions in Git; rebuild the index or deploy a second service |
| Service Bus | No traditional backup API | Use Geo-Replication for regional DR. SQL remains the source of truth; use DLQs and reconciliation for recovery |
| API Management | Configuration backup | Keep OpenAPI definitions, policies, named-value references and Bicep in Git. Redeploy Standard v2 into a recovery region |
| Container Apps | No state backup | Keep signed images in ACR and definitions in Bicep. Geo-replicate ACR for regional DR. Store state only in SQL, Service Bus or governed storage |
| Event Grid | No event backup guarantee | Keep the authoritative event at the source, configure retries and dead-letter to resilient Storage, and make consumers idempotent |
| Event Hubs, if added | Stream retention plus archive | Configure sufficient retention, consumer checkpoints in ZRS storage and Capture to GZRS ADLS for replay |
| Fabric Data Factory | Configuration and checkpoint protection | Git-managed definitions, idempotent pipeline activities and external watermarks/checkpoints |
| Key Vault | Object recovery rather than whole-vault backup | Soft delete, purge protection, object backups where required and a separately deployed recovery vault for critical certificates |
| Container Registry | Image replication | Preserve release digests and use Premium geo-replication for regional recovery |
| Log Analytics and Application Insights | Only for audit-required telemetry | Export selected logs to immutable GZRS Storage; don't treat operational retention as the regulatory archive |

## Implementation priorities

1. **Critical:** upgrade both APIM gateways to Standard v2, two units, zone redundancy enabled.
2. **Critical:** convert SQL to Business Critical 2 vCore, keep zone redundancy, and remove auto-pause.
3. **High:** set the eight production Container Apps to three minimum replicas.
4. **High:** deploy or verify explicit Foundry Standard-mode Cosmos DB and AI Search dependencies; use zone redundancy and three Search replicas.
5. **High:** change SQL backup redundancy to GeoZone, enable 35-day PITR and approve the LTR policy.
6. **High:** enable and test the Fabric capacity DR setting; preserve independent GZRS reconstruction data.
7. **Medium:** add SQL and Service Bus regional replication after the recovery region and residency decision is approved.
8. **Ongoing:** run quarterly zone, restore and regional recovery exercises.

## Sources

- [Reliability in Microsoft Fabric](https://learn.microsoft.com/fabric/security/reliability-fabric)
- [Fabric experience-specific disaster recovery guidance](https://learn.microsoft.com/fabric/security/experience-specific-guidance)
- [Reliability in Azure SQL Database](https://learn.microsoft.com/azure/reliability/reliability-sql-database)
- [Azure SQL automated backups](https://learn.microsoft.com/azure/azure-sql/database/automated-backups-overview)
- [Azure SQL long-term retention](https://learn.microsoft.com/azure/azure-sql/database/long-term-retention-overview)
- [Reliability in API Management](https://learn.microsoft.com/azure/reliability/reliability-api-management)
- [Reliability in Azure Container Apps](https://learn.microsoft.com/azure/reliability/reliability-container-apps)
- [Reliability in Azure AI Search](https://learn.microsoft.com/azure/reliability/reliability-ai-search)
- [Reliability in Azure Service Bus](https://learn.microsoft.com/azure/reliability/reliability-service-bus)
- [Azure Container Registry zone redundancy](https://learn.microsoft.com/azure/container-registry/zone-redundancy)
- [Azure Retail Prices API](https://prices.azure.com/)
