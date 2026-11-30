# Production cost forecast (draft)

This is the first consolidated monthly cost forecast for the production design. It brings together the figures that were previously scattered across [ADR 0006](../decisions/0006-per-agent-model-selection.md), [ADR 0012](../decisions/0012-production-zone-resilience-and-backups.md), [ADR 0014](../decisions/0014-production-edge-and-security-hardening.md) and the [zone-resilience assessment](production-zone-resilience-assessment.md), and adds the components that had no estimate.

**Status: draft planning estimate, not a quote.** Prices are Azure public retail list prices in USD for Sweden Central, retrieved on 16 November 2026. They exclude enterprise agreements, reservations negotiated with Microsoft, VAT and currency effects. Lines marked *assumed* are engineering assumptions and must be replaced with measurements from load testing and the pilot.

## 1. Sizing assumptions

| Driver | Assumption | Basis |
|---|---|---|
| Treasury users | 20 | Given by the customer |
| Legal entities, banks, currencies | 60, 40, 24 non-SEK | Case study |
| Revenue | About SEK 90 billion (about USD 8–9 billion) | Case study |
| OTC FX trades | About 800 a month (about 9,600 a year) | Planning case in ADR 0006 |
| Intercompany loan and sweep proposals | About 150 a month | ADR 0006 |
| Cost-observability telemetry | Replaces these assumptions once pilot data exists | [Agent request cost runbook](../runbooks/agent-request-cost-observability.md) |

### Peer benchmark for a group of this size

An indicative web-based benchmark for a multinational with about USD 8 billion revenue and about 60 legal entities (sources to verify: PwC Global Treasury Survey 2025, AFP Treasury Benchmarking Survey) gives these ranges. They are directional, not audited, and should be confirmed against the customer's own treasury data before the forecast is relied on.

| Activity | Typical range | Relevance to agent volume |
|---|---|---|
| Outgoing payments | 200–1,000 a day | Payment execution is deterministic and outside the agents; it affects only storage and events |
| FX trades | 2,500–10,000 a year | The planning case of about 9,600 a year sits at the **top** of the range, so the AI forecast is conservative |
| Bank accounts | 150–400 | Drives statement and Bronze/Silver volume |
| Active intercompany loans | 100–300 | Consistent with about 150 proposals a month |

Daily agent activity follows from these: one morning batch (07:00–09:00), one exposure review across 24 currencies, one liquidity review across 60 entities, and 3–4 times normal volume on month-end and quarter-end days.

## 2. Monthly forecast by component

Scenarios for the Sweden Central primary: **Low** is right-sized after load testing, with reservations. **Expected** is the primary as designed. **High** is pay-as-you-go, busier logging and 3 times agent volume.

| # | Component | Basis | Low | Expected | High | Source |
|---|---|---|---:|---:|---:|---|
| 1 | Microsoft Fabric | Power BI is not used in this baseline, so capacity is sized for batch, ML and Warehouse only. Expected: F16 one-year reservation (about 41% below pay-as-you-go, *assumed*). Low: F8 reserved. High: F32 pay-as-you-go, 32 CU × $0.19 × 730 h | 655 | 1,310 | 4,438 | Retail meter; ADR trade-offs §9 |
| 2 | API Management (two gateways) | Standard v2, two units each; low = one unit each | 1,825 | 3,124 | 3,124 | Zone-resilience assessment |
| 3 | AI Search | S1; low 2 replicas, otherwise 3 | 490 | 736 | 736 | Zone-resilience assessment |
| 4 | Container Apps | Eight apps, three minimum replicas, plus active use (*assumed*) | 248 | 400 | 700 | Zone-resilience assessment |
| 5 | Azure SQL | Business Critical, 2 vCores, storage and long-term backup | 489 | 560 | 700 | Zone-resilience assessment |
| 6 | Service Bus Premium | One messaging unit, $0.9275 × 730 h | 677 | 677 | 677 | Retail meter |
| 7 | Azure Firewall Standard | $1.25 × 730 h plus data processed at $0.016 per GB. Premium (TLS inspection, IDPS) would add about $390 a month | 924 | 934 | 1,034 | Retail meter |
| 8 | Container Registry Premium | $1.6666 per day | 50 | 50 | 50 | Retail meter |
| 9 | Edge and security | WAF, Defender plans, private endpoints | 550 | 650 | 850 | ADR 0014 |
| 10 | Monitoring and Sentinel | 5 / 10 / 20 GB a day at $2.99 per GB, plus Sentinel at $5.59 per GB on about 30% of volume (*assumed*) | 701 | 1,400 | 2,800 | Retail meters |
| 11 | Microsoft Purview | Data Map capacity unit, scans and governance units | 320 | 350 | 375 | Retail meters, 16 November 2026 |
| 12 | Storage, OneLake, Key Vault and egress | ZRS and GZRS audit storage, HSM keys (*assumed*) | 100 | 200 | 400 | Assumed |
| 13 | AI inference and Document Intelligence | Pay-as-you-go; 0.5 × / 1 × / 3 × the planning case | 115 | 231 | 700 | ADR 0006 |
| 14 | Microsoft Entra ID P2 (PIM) for 20 users | About $9 per user (*assumed*) | 180 | 180 | 180 | Assumed |
| | **Primary-region production subtotal** | | **7,324** | **10,802** | **16,764** | |
| | **Per month (primary region only)** | | **about 7,300** | **about 10,800** | **about 16,800** | |
| | **Per year (primary region only)** | | **about 88,000** | **about 130,000** | **about 201,000** | |

### Non-production environment

The totals above are production only. Non-production environments (development, test and pre-production) are not priced line by line. Their cost depends on how closely they mirror production and how much load testing runs in them. As a planning allowance, non-production could cost **15%, 25% or 35% of the production cost excluding AI inference**, for a low, medium or heavy load profile. On the expected case that is about $1,600, $2,600 or $3,700 a month on top of the production figure. Pausing Fabric out of hours and using smaller SKUs keeps it toward the low end.

### Not included in the primary-region subtotal

| Item | Monthly | Notes |
|---|---:|---|
| [Sweden South regional DR](../architecture/treasury-agent-azure-architecture.md#sweden-south-regional-recovery): SQL failover replica $489, Service Bus geo-replica $677, ACR replica $50 | about 1,216 | Partial planning allowance only, not verified Sweden South prices or availability. Excludes secondary compute, private networking and gateways, additional evidence and analytics recovery, and exercises. Does not demonstrate the 4 hours RTO / 1 hour RPO objectives |
| Planned intraday streaming path (ADR 0010) | Not yet costed | Eventhouse/Eventstream and real-time dashboard CU load require separate sizing; Event Hubs adds a charge if used. The F16 estimate does not demonstrate headroom for this path |
| Azure support plan | About 1,000 | Professional Direct list price (*assumed*); likely already covered by the customer's enterprise agreement |
| GitHub Advanced Security | 0–49 per committer | ADR 0014 |
| TMS, bank and SWIFT connectivity fees | Not Azure | Customer-specific |
| Implementation and operations staff | Not Azure | Usually the largest cost of all |

## 3. What drives the cost

- **Fixed platform charges are about 97–99% of the bill.** Fabric, API Management, the firewall, Search, SQL and logging are paid whether or not an agent runs. Agent inference is **about 1–2%**, so agent volume is not the main cost lever.
- **The three largest lines are API Management, Azure Firewall and monitoring.** Together they are about half of the expected production subtotal, and each is a design decision (ADR 0012, ADR 0014). Fabric fell to about 12% once Power BI was dropped and capacity was sized at F16.
- **AI volume has a very large safety margin.** At ten times the planning volume, inference would be about $2,300 a month, still below the $3,000 threshold at which provisioned throughput should be reviewed (ADR 0006).

## 4. Where to save, and what it costs

| Lever | Saving | Trade-off |
|---|---|---|
| Right-size Fabric from F16 to F8 after load testing | About $655 a month reserved | Capacity must still meet the month-end Spark and Warehouse peak |
| One-year Fabric reservation instead of pay-as-you-go | About $910 a month at F16 | Commitment; discount percentage to be confirmed |
| Pause the non-production Fabric capacity out of hours | Up to about 65% of its cost | Needs the existing pause schedule pattern |
| Use auxiliary or basic log tiers for high-volume, low-value logs | $0.07–$0.645 per GB instead of $2.99 | Reduced query capability |
| One API Management unit per gateway | About $1,300 a month | Lower throughput headroom and weaker resilience |

## 5. Open items before this forecast is final

1. Confirm the one-year Fabric reservation discount and any enterprise agreement discount.
2. Replace the log volume assumption with a measured daily ingestion from the PoV and load test.
3. Replace the AI volume with the production cost telemetry from the pilot.
4. Confirm the Purview scope, since it is not deployed in the PoV and is the one new line (about $350 a month).
5. Confirm Sweden South access and the supported recovery topology, then price and approve the full standby. Confirm the support plan separately.
6. Validate the peer benchmark against the customer's treasury data.
7. Fabric is sized at F16 without Power BI. Confirm with load testing, and re-size to F64 or higher if Power BI is later adopted for viewers without Pro licences (about +$4,000 a month reserved).
8. Complete the planned intraday-path sizing before calling this a complete production estimate. The diagrams retain that target capability but distinguish it from the priced batch/ML/Warehouse baseline.

All costs in this document are in US dollars.
