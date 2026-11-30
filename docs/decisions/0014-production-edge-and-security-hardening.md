# 0014. Production edge and security hardening

- Status: Accepted
- Date: 2026-10-22

## Context

A security review of the proof of value (PoV) found these gaps. The production architecture must close them, and the architecture diagrams always depict production.

1. The portal entry point has no web application firewall (WAF). The PoV uses an External-mode Developer API Management (APIM) gateway because the subscription blocks public IPs (ADR 0010).
2. The Fabric workspace and the Log Analytics / Application Insights query paths are public. Only Entra ID and roles protect them.
3. The PoV weakens two controls: four-eyes approval and the data-age check.
4. The agents read untrusted text, so prompt injection is the main AI-specific threat.

## Decision

### 1. Edge: Application Gateway WAF_v2 (non-negotiable)

- All user traffic enters through **Azure Application Gateway WAF_v2**, zone-redundant (zones 1, 2, 3), in **Prevention** mode.
- Rule sets: Default Rule Set (Microsoft DRS, OWASP-based) and Bot Manager. Add custom rules for rate limiting and an IP or geo allow-list (Sweden and the corporate egress ranges).
- TLS 1.2 or later, with end-to-end TLS to the origin. Entra ID authenticates the user and Conditional Access applies at sign-in.
- **Private frontend by default**: users reach the gateway over the corporate WAN (ExpressRoute or VPN), as already designed. Add a public frontend only if remote access without a VPN is required. If so, add DDoS IP Protection on that IP and tighten the WAF custom rules.
- The production APIM tier is Standard v2 with an inbound private endpoint and public access disabled. Only the gateway can reach it. APIM keeps its rate limits and JWT validation.
- **Why not Front Door.** Users reach the portal over the corporate WAN, so a global public edge adds little. Sweden South recovery must preserve private ingress and the separate execution boundary ([ADR 0012](0012-production-zone-resilience-and-backups.md)). Front Door Premium remains an option only if a public or global ingress requirement is separately approved.

### 2. Private access to Fabric and monitoring

- **Fabric:** workspace-level private link with public access blocked on the Gold and Bronze/Silver workspaces. Prefer workspace-level over tenant-level because tenant-level private link slows Spark starter pools.
- **Caveats (verified against Microsoft Learn, 2026-10):**
  - **Revised baseline:** production uses native portal charts, not Power BI, so a separate reporting workspace is not required. If Power BI is reintroduced, revisit the documented semantic-model/private-link limitation and use a separate reporting workspace protected by Conditional Access, workspace roles and sensitivity labels where necessary. The existing PoV report is not evidence that private production reporting has been implemented.
  - Deployment pipelines and item sharing are unsupported. Use Git integration and CI for promotion.
  - Container Apps, the Data API and operators need DNS zones, private endpoints and a private route (ExpressRoute, VPN or Global Secure Access).
- **Monitoring:** Azure Monitor Private Link Scope (AMPLS) query mode `PrivateOnly`, with ingestion already private.
- **Impact:** the Azure portal, CLI and API queries fail from outside the VNet. Operators need a VPN, Bastion or Global Secure Access. Third-party integrations such as Grafana must run inside the network.

### 3. Production controls are mandatory, not defaults

- `REQUIRE_DISTINCT_APPROVER=true` and `MAX_DATA_AGE_HOURS=36`.
- New setting `TREASURY_ENV=production` (Bicep `treasuryProfile`, default `production`). The services **refuse to start** if four-eyes is off or the data-age check is disabled. The PoV passes `treasuryProfile=pov`, which is the only way to relax them.
- **Entra, configured in the tenant (not Bicep):**

| Control | Specification |
| --- | --- |
| Conditional Access for approvers | Phishing-resistant MFA (passkey or FIDO2), compliant device, block legacy authentication, sign-in risk policy |
| Conditional Access for admins | As above, plus a trusted location or Global Secure Access |
| PIM | Eligible-only assignment for Platform Operations, Treasury Operations admin and subscription Owner or Contributor. Time-bound, justification and approval required, alerts on activation |
| Break-glass | Two cloud-only accounts, excluded from policies, alerted on every sign-in |
| Access reviews | Quarterly for the Treasurer, Dealer and Model Risk groups |

### 4. AI protection layers

| Layer | Control |
| --- | --- |
| Model input and output | Custom Foundry guardrail policy on every model deployment. **Prompt Shields** for user prompt attacks and document (indirect) attacks, harm-category filters, protected-material and groundedness checks. Replaces `Microsoft.DefaultV2` in `foundry.bicep` |
| Control API pre-screen | Content Safety `shieldPrompt` call on the user `task` text before a run is queued. Needs a Content Safety resource and a managed identity with its own role |
| Retrieved content | Existing fencing of external narrative fields and policy documents as untrusted data |
| Actions | Tool allowlist per agent, JSON-schema validation, deterministic policy engine, no approval or execution role on the agent identity |
| Threat detection | Microsoft Defender for AI Services (prompt-injection and jailbreak alerts, into Defender XDR) |
| Assurance | AI red teaming (PyRIT or the Foundry AI Red Teaming agent) and an evaluation gate in CI before any prompt or model promotion (RC-AI-01) |

Prompt Shields reduces the chance of a successful injection but is not a guarantee. The deterministic policy engine and the missing approval role are the real stop.

### 5. Other hardening gaps

- Defender for Cloud plans: Resource Manager, Key Vault, Storage (with malware scanning), Azure SQL, Container Registry and AI Services. Defender for APIs is optional.
- Key Vault diagnostic alerts, and immutable log retention (already required by section 10).
- Image and dependency scanning, plus an SBOM, in CI.
- Production APIM is Standard v2 (the Developer tier has no SLA).

## Estimated cost of the hardening gaps (item 5 above, plus the WAF)

Estimates from Azure retail list prices (USD, Sweden Central, 730 hours a month). They exclude VAT and any discounts. Check them in the Azure pricing calculator before quoting them.

| Item | Basis | Monthly estimate |
| --- | --- | --- |
| Application Gateway WAF_v2 | Fixed $0.468/h plus about 2 capacity units at $0.0144/h | about $365 per gateway |
| DDoS IP Protection (only with a public frontend) | $0.2726/h per public IP | about $200 per IP |
| DDoS Network Protection (alternative) | about $4.03/h plan | about $2,900 |
| Defender for SQL | about $15 per server | about $15 |
| Defender for Storage | per account plus transactions | about $30–60 |
| Defender for Key Vault and Resource Manager | per subscription and operations | about $10–25 |
| Defender for AI Services | $0.0008 per 1K tokens | usage-based, about $40 at 50M tokens |
| Private endpoints and DNS (Fabric, AMPLS, Content Safety) | about $7.30 each | about $30–50 |
| Content Safety and Prompt Shields | per text record | small, usage-based |
| CI scanning | GitHub Advanced Security per active committer | $0 to $49 per committer |
| **Typical total** | WAF, Defender plans, private endpoints | **about $550–650** |
| With public frontend | plus DDoS IP Protection | **about $750–850** |

APIM Standard v2 is already costed in ADR 0012. Sentinel is optional and priced by ingestion volume, so it is not included. A second region for DR doubles the WAF line.

## Consequences

- The internet-facing surface in production is zero by default, and at most one WAF-protected gateway if a public frontend is chosen.
- The Fabric lock-down needs a workspace split and operator network access. This is the largest operational change.
- The production profile fails safe, so a mis-deployment cannot silently run without four-eyes.
- Prompt injection is mitigated in layers, but never removed. Keep the human approval step for every non-delegated action.
- The PoV stays on the External Developer APIM. Its diagram is labelled PoV. It is not production.
