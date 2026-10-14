# ADR 0010: Cost-optimised PoV runtime

**Status:** Accepted for the PoV

## Context

The production-shaped deployment proved private networking, workload identities, trust-separated API gateways and a Foundry capability-host design. October cost data showed that two APIM Standard v2 gateways, AI Search and Cosmos DB dominated spend despite low or zero PoV use. Service Bus Premium remains necessary for the approved private-link-only messaging design, and Container Apps remain warm for reliable demonstrations.

## Decision

- Run two APIM Developer gateways, preserving the agent/control and execution trust boundary, policies, Entra validation and VNet backend reachability. Deploy them beside the Standard v2 gateways on dedicated classic APIM subnets before cutover. VNet-injected classic APIM does not support Private Link. The browser-facing agent gateway therefore uses External mode. Its static portal files are public because Global Secure Access egress addresses rotate, while every `/treasury` request requires an Entra token, including managed-agent callbacks, and the control API revalidates roles. The execution gateway uses Internal mode and resolves to its private VIP through linked private DNS. Because that `azure-api.net` zone shadows public Azure DNS inside linked VNets, it also contains the agent gateway's public address.
- Keep the production defaults in Bicep, but parameterise Search and the Foundry capability-host stores. The live Foundry account retains `agentNetworkInjection=true`, which was fixed at account creation, while the current PoV uses the Container Apps agent runner with `deployAgentCapabilityHost=false` and `deploySearch=false`; AI Search and Cosmos DB are therefore omitted without mutating the account network setting.
- Reduce Log Analytics interactive retention from 90 to 30 days for the PoV. Keep full diagnostics for APIM, Container Apps, Service Bus, SQL, Foundry and immutable audit Storage; keep only metrics for runtime Storage and ACR.
- Do not change Service Bus Premium or `minReplicas=1`. The Fabric schedule remains independent; it was subsequently moved from 23:00 to 18:00 UK time by user request.

## Consequences

The PoV retains the complete portal-to-agent-to-approval-to-execution demonstration and the visible separation between recommendations and execution. Developer APIM has no production SLA, zone redundancy or scale guarantee, so it is not the production recommendation. The PoV also does not demonstrate Foundry-hosted threads, vector stores or server-side Search tools; those remain available through production-default parameters.

Deleting the old gateways, AI Search, Cosmos DB and their private endpoints is a separate destructive step after replacement validation and explicit confirmation.
