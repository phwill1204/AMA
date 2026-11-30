# Network and data protection

**Concern:** can someone reach the services or data directly, read sensitive information, or hide their tracks?

## Network

| Control | Detail | Status |
| --- | --- | --- |
| Private-only PaaS | Key Vault, Foundry, SQL, Storage, Service Bus and ACR use private endpoints. Cosmos DB and AI Search capability-host stores were removed from the PoV | In PoV |
| APIM | External Developer gateway for the portal and Entra-protected API; separate Internal Developer gateway for execution. The production design uses private Standard v2 gateways | In PoV; production design differs |
| Container registry | Admin user disabled; public access disabled unless IP ranges are given | In PoV |
| Edge | Application Gateway WAF_v2 in Prevention mode, rate limiting, TLS 1.2+ | Production design (ADR 0014) |
| Egress | Azure Firewall with UDR | Production design |
| Fabric | The PoV uses Entra and Fabric workspace roles, not inbound Private Link. Its separate Power BI report workspace is PoV-only; production requires private data workspaces and native portal charts | In PoV; production design differs |
| Monitoring | Private ingestion through Azure Monitor Private Link Scope; the PoV allows Entra-authenticated public queries | In PoV; private-only querying is a production control |
| Layered authentication | APIM and every service validate the JWT | In PoV |

## Data

| Control | Detail | Status |
| --- | --- | --- |
| Synthetic data only | No real customer, bank or personal data | In PoV |
| Medallion with reconciliation gate | Bronze, Silver, Gold with a gate between layers (ADR 0002) | In PoV |
| Freshness | Unavailable Gold reference data blocks execution. `MAX_DATA_AGE_HOURS=0` disables age-only rejection in the PoV; production targets a 36-hour maximum | In PoV (age check disabled), mandatory in production |
| Pseudonymisation | Ledger and evidence store pseudonyms | In PoV |
| Purview | Catalogue, lineage, sensitivity labels | Production design |
| Encryption | Platform-managed keys at rest, TLS in transit; no customer-managed keys | In PoV |
| Secrets | Key Vault with RBAC and purge protection; services use managed identity; credentials never committed | In PoV |

## Logging and monitoring

| Control | Detail | Status |
| --- | --- | --- |
| Central logs | Log Analytics and Application Insights, local auth disabled | In PoV |
| Run telemetry | Tokens, latency and estimated cost per agent run | In PoV |
| Long-term evidence | Immutable archive outlives Log Analytics retention | In PoV |
| Threat detection | Defender for Cloud plans and Sentinel alerts (Key Vault, policy changes, break-glass) | Production design |

## Residual risk

The PoV uses a public Developer-tier APIM in front of the portal and omits the firewall, WAF, Defender and Sentinel, so it must not be used with real data.
