# Threat model summary

| # | Threat | Primary controls | Residual risk |
| --- | --- | --- | --- |
| 1 | Attacker edits policy rules or delegated limits | CODEOWNERS, protected branch, signed release, rules baked into image, no runtime write path | Compromised pipeline or colluding reviewers. See [Policy and rule integrity](policy-and-rule-integrity.md) |
| 2 | Prompt injection via remittance text, invoices or documents | `<untrusted>` fencing, tool allowlists, deterministic engine, no approval role, Prompt Shields (production) | Misleading proposals possible but must pass checks and approval |
| 3 | Agent approves or executes its own action | No approval or execution role, distinct approver | Identity compromise only |
| 4 | Stolen approver credentials | Phishing-resistant MFA, Conditional Access, PIM, access reviews | Tenant config must be evidenced; not enforced in the PoV |
| 5 | Approved instruction altered | Instruction SHA-256 re-checked by validator and adapter | None known |
| 6 | Evidence or audit trail altered | WORM archive, hash recomputed from archive | SQL ledger rows lack database-level tamper-proofing (Gap) |
| 7 | Stale or poisoned reference data | Freshness watermark, reconciliation gate, `PX-GOLD-01` | Upstream source compromise out of PoV scope |
| 8 | Replay or duplicate execution | Duplicate detection, idempotent writes, dead-lettering | None known |
| 9 | Bypassing the gateway | Every service re-validates the JWT, private endpoints | PoV uses a public Developer APIM |
| 10 | Leaked secrets | Managed identity, no shared keys, Key Vault RBAC | Pipeline secrets should move to federated credentials |
| 11 | Malicious dependency or image | Scanning, SBOM, signed images, deploy by digest (production) | Not implemented in the PoV |
| 12 | Insider with admin rights | PIM, Azure Policy, immutable logs | Break-glass is a deliberate, alerted exception |
| 13 | Model change reduces safety | Evaluation gate in enforce mode, red teaming | Warn-only in the PoV; some metrics below threshold |
| 14 | Denial of service or cost abuse | WAF and APIM rate limits, cost telemetry, queued runs | No WAF in the PoV |

## Key assurances

- **No single point of override:** rule change, approval and execution are done by different identities and each is recorded.
- **Fail closed:** unverifiable data or a mismatched hash blocks; production refuses to start with controls weakened.
- **Provable afterwards:** decisions reference the policy version and immutable evidence.

## Priority gaps

1. Add `CODEOWNERS` and enable branch protection on `main`.
2. Hash policy files at startup and record the hash as `policy_version`; later a signed bundle in immutable storage.
3. Enable SQL ledger tables for approvals and policy decisions.
4. Re-enable the evaluation gate on pull requests and fix failing prompt-injection metrics.
5. Deploy only through the pipeline, by image digest.
