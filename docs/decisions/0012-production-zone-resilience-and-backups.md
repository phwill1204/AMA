# 0012. Production zone resilience and backup baseline

- Status: Accepted
- Date: 2026-10-20
- Supersedes: 0004 for the production baseline

## Context

ADR 0004 selected zone redundancy before most of the PoV was deployed. The live environment now provides enough evidence to refine the production baseline:

- Fabric, Service Bus, Event Grid, Container Registry and Key Vault provide platform-managed zone resilience.
- The Container Apps environment is zone redundant, but the applications have one minimum replica.
- API Management is Developer tier.
- The SQL ledger is zone-redundant General Purpose serverless rather than Business Critical.
- SQL backup retention is seven days with ZRS backup storage and no LTR.
- Foundry Standard agent mode requires customer-owned Cosmos DB, Storage and AI Search durability.

## Decision

- Every service in the Sweden Central production primary uses zone resilience where Azure supports it.
- Both APIM trust boundaries use Standard v2 with zone redundancy and two units.
- Every production control-plane Container App uses three minimum replicas. The PoV bank simulator isn't a production component.
- The SQL ledger uses Business Critical Gen5, two provisioned vCores, zone redundancy and no auto-pause.
- SQL uses 35-day point-in-time retention, GeoZone backup storage where supported and immutable LTR after legal approval of the retention schedule.
- AI Search uses S1 with three replicas for read/write availability.
- Foundry Standard-mode state services are explicit customer-managed resources: zone-redundant Cosmos DB with continuous backup, GZRS/ZRS Storage as appropriate and three-replica AI Search.
- **Sweden South is the production regional DR target for Sweden Central.** Use warm standby for approved data and pilot-light compute where supported. The PoV has no regional standby; its Norway East Container Apps are not a DR environment.
- Protect raw reconstruction data and keep an independently readable immutable evidence copy in Sweden. Do not rely on OneLake geo-replication or assume the primary APIM SKU is available in Sweden South.
- Region access, service and SKU support, end-to-end recovery exercises and funding are production gates. Until they pass, this is a selected region, not a deployable or proven failover design. Reconcile SQL, messaging and pending TMS/bank outcomes before authorising a single execution writer.

## Consequences

- Estimated standing cost increases are approximately $3,028/month for two Standard v2 APIM gateways with two units, $166/month for three minimum replicas across the eight production Container Apps, and $491/month to move AI Search from one to three S1 replicas.
- Business Critical SQL is approximately $489/month for two vCores before storage and backups. The delta from serverless varies with current activity.
- The architecture requires quarterly restore and zone-failure tests.
- Regional recovery targets of 4 hours RTO and 1 hour RPO for priority control workflows must be demonstrated separately; they are not claimed for analytics. See the [Sweden South recovery design](../architecture/treasury-agent-azure-architecture.md#sweden-south-regional-recovery).
- Service-managed zone resilience isn't treated as backup. Git, GZRS/immutable Storage, SQL retention and tested reconstruction remain required.

The detailed live assessment and price assumptions are in [production-zone-resilience-assessment.md](../production/production-zone-resilience-assessment.md).
