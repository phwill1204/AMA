# Identity and access

**Concern:** can a stolen or over-privileged identity approve, execute or reconfigure something it should not?

## Controls

| Area | Control | Status |
| --- | --- | --- |
| Authentication | Entra ID bearer tokens. APIM validates the JWT at the edge and every service validates it again (`auth.py`) | In PoV |
| Authorisation | App roles `Treasury.Viewer`, `Treasury.Approver`, `Treasury.Agent` checked in code | In PoV |
| Privacy | Ledger and evidence store a pseudonym (`USR-` or `SVC-` plus a hash), not names | In PoV |
| Segregation of duties | Requester and approver must differ (`PX-4EYES-01`, `REQUIRE_DISTINCT_APPROVER`) | In PoV (relaxable via `pov` profile), mandatory in production |
| Separate service identities | One managed identity per component with only its own roles | In PoV |
| No keys | Managed identity everywhere. Cosmos, Foundry and Log Analytics local auth disabled. ACR admin user disabled. Workflow router keyless (ADR 0009) | In PoV |
| Key Vault | RBAC authorisation, purge protection, public access disabled | In PoV |
| Conditional Access | Phishing-resistant MFA, compliant device, block legacy auth, sign-in risk | Production design (ADR 0014; tenant configuration) |
| Privileged access | PIM eligible-only, time-bound, approved and alerted | Production design |
| Break-glass | Two cloud-only accounts, alerted on every sign-in | Production design |
| Access reviews | Quarterly for Treasurer, Dealer and Model Risk groups | Production design |

## Who can do what

| Actor | Can | Cannot |
| --- | --- | --- |
| Approver | Approve a proposal someone else requested | Approve their own, change rules, execute directly |
| Viewer | Read dashboards and proposals | Approve |
| Agent identity | Read allowlisted Gold products, submit typed proposals | Approve, execute, edit rules or evidence |
| Pipeline identity | Deploy images and infrastructure | Approve or execute proposals |
| Execution identity | Call the execution APIM for a validated instruction | Create or approve proposals |
| Platform operator | Operate infrastructure through PIM | Approve proposals or change rules without review |

## Residual risk

The PoV profile relaxes four-eyes and data-age so one demo user can complete the flow. It is labelled, and production refuses to start with them off. Conditional Access, PIM and access reviews are tenant configuration that must be set up and evidenced separately.
