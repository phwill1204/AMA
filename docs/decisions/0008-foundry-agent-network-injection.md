# 0008. Foundry Agent Service network injection (Standard agent setup)

- Status: Accepted
- Date: 2026-10-06

## Context

The six treasury agents (forecast, funding, FX, covenant and fee, regulatory, supervisor) run on Foundry Agent Service in the `proj-treasury-agents` project. While they run, agents call tools such as AI Search policy indexes, the Control API through the internal APIM gateway, and file search. Foundry retains the transient response chain required for an invocation, but the application starts a fresh chain for every run and does not use conversation threads as durable business state.

The platform design is private by default: no public endpoints, Entra-only authentication, all traffic over private endpoints in Sweden Central (ADR 0004 and ADR 0005). DORA ICT risk and NIS2 expectations mean we must be able to show where agent traffic flows and where agent data is stored.

Foundry Agent Service has three ways to handle this:

1. **Basic setup with client-side tools.** The Foundry account is private (private endpoint, public access disabled). Agents return tool calls to a caller, the "agent runner" Container App inside our VNet, which runs them and posts the results back. Microsoft stores the threads and files.
2. **Standard setup with network injection.** The account is created with `networkInjections` (scenario `agent`) pointing at a subnet we own, delegated to `Microsoft.App/environments`. The agent runtime runs inside our VNet and reaches private endpoints directly. Threads, files and vectors go to our own Cosmos DB, Storage and AI Search, connected to the project through a capability host. This is Microsoft's baseline and the Well-Architected recommendation for enterprise agents.
3. **Deploy as-is.** A private account with no agent network design. Agents could not reach private tools from the server side.

Points to note about network injection:

- It can only be set when the account is created. Changing it later means deleting and purging the account.
- The agent subnet is backed by Container Apps infrastructure. In October 2026, Sweden Central had no Container Apps capacity for our environment (support ticket 2610060040001075, deployment plan §6.5.1). That made the agent subnet a capacity risk.
- The subnet must be in the same region as the Foundry account. The account stays in Sweden Central because the Data Zone models we chose (ADR 0006) are not offered as Data Zone in Norway East.

## Decision

The production default is **option 2: Standard agent setup with network injection** in Sweden Central.

- **Agent subnet.** `snet-foundry-agents` (10.41.6.0/24) in the spoke VNet:
  - delegated to `Microsoft.App/environments` and used only by this Foundry account;
  - has its own NSG;
  - egress goes through the spoke route table (via Azure Firewall in production).
- **Account.** `aif-treasury-pov-*` is created with `networkInjections: [{ scenario: 'agent', subnetArmId, useMicrosoftManagedNetwork: false }]`. It also keeps a private endpoint, public network access disabled and local auth disabled. The platform creates the account capability host itself.
- **Agent data stores we own (all in `rg-treasury-ai-pov-swc`).** Each is Entra-only, has no public access, and has a private endpoint:
  - Cosmos DB `cosmos-treasury-pov-*` for threads: zone-redundant, continuous backup, and a `privatelink.documents.azure.com` zone added to the network module.
  - Storage `sttrsyagt*` (ZRS, no shared keys) for agent files.
  - The existing AI Search service for vector stores.
- **Connections and capability host.** The project gets AAD-authenticated connections to Cosmos DB, Storage and AI Search, and the `caphostproj` capability host binds them.
- **Least-privilege roles for the project identity**, in Microsoft's order:
  - Before the capability host: Cosmos DB Operator, Storage Blob Data Contributor, Search Index Data Contributor and Search Service Contributor.
  - After it: Storage Blob Data Owner, limited by a condition to this project's `*-azureml-agent` containers; and Cosmos DB Built-in Data Contributor on the `enterprise_memory` database only.
- **Fallback, as a parameter.** Setting `agentNetworkInjection=false` in `ai-services.bicep` deploys option 1 instead: no Cosmos DB, agent storage or capability host. Tool calls then run in the agent runner Container App. The PoV may use this only if Sweden Central capacity blocks the agent subnet, and it must be recorded in deployment plan §6.5.1. Production keeps option 2.

## Alternatives considered

| Option | Why it was not chosen as the default |
|---|---|
| 1. Basic setup with client-side tools (agent runner) | Fully private and avoids the agent subnet's Container Apps capacity dependency. However, threads and files are stored by Microsoft rather than in our own stores, which weakens the data residency and evidence story under DORA. Every tool call has to be relayed through our code, which adds latency and code to maintain. Server-side tools (file search, AI Search) cannot reach private endpoints. Kept as the parameterised fallback. |
| 2. Standard setup with network injection | **Chosen.** Microsoft baseline and WAF recommendation. Agent traffic stays in our VNet, data stays in stores we own and audit, and server-side tools reach private endpoints. The costs are extra resources (Cosmos DB, Storage), a dedicated /24, and a dependency on Container Apps capacity in the region. |
| 3. Deploy as-is (private account, no agent network design) | Agents could not reach private tools from the server side, and the network path and data location would be undocumented. Not acceptable for a regulated treasury workload. |
| Managed virtual network (`useMicrosoftManagedNetwork: true`) | Microsoft runs the network and outbound rules. It was in preview for Agent Service and gives less control over egress inspection and NSG evidence than a subnet we own. Revisit at GA. |

## Consequences

- `snet-foundry-agents` is reserved for one Foundry account. A second account, for example one per environment, needs its own subnet.
- To tear down, purge the Foundry account first and then delete the VNet. A subnet still linked to the account cannot be deleted.
- Cosmos DB adds a running cost. The Agent Service creates the `enterprise_memory` containers, and their throughput follows Microsoft's defaults.
- If Container Apps capacity is constrained, account creation can fail at the capability host step. In that case: purge the account, then redeploy with `agentNetworkInjection=false` and record the deviation.
- The architecture document (§6) and deployment plan (§6.2, §6.5, §6.6) describe the Standard setup as the production design.
