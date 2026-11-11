# Policy and rule integrity

**Concern:** could someone maliciously change the policy engine rules, delegated-authority limits or mandate limits so an unsafe action is approved?

## What the rules are and where they live

| Rule set | Location | Enforced by |
| --- | --- | --- |
| Regulatory check catalogue | `control-plane/policy/regulatory-checks.json` | Policy engine |
| Policy calculations (transfer pricing) | `src/services/treasury_services/policy.py` | Policy engine |
| Pre-execution checks (`PX-*`) | `src/services/treasury_services/execution.py` | Pre-execution validator |
| Delegated authority (`DA-LIMIT-01`) | `src/services/treasury_services/delegated_authority.py` | Delegated-authority service |
| Mandate limits, entity buffers, counterparty limits | Fabric Gold tables | Read at decision time |
| Agent instructions (soft guidance only) | `src/agents/**/instructions.md` | The model; never relied on for control |

The rules are code and configuration baked into the container image. They are not read from a store at runtime and no agent has a write path to them. **In PoV.**

## How the rules are protected

1. **Agents cannot touch them (In PoV).** Agent identities have no approval or execution role. The validator trusts nothing the agent wrote and re-runs the policy at execution time (`PX-POLICY-01`).
2. **A change needs a code change and deployment (In PoV).** There is no admin screen, API or file share that edits a rule, so the attack surface is the change pipeline.
3. **Every decision records the policy version (In PoV, with a gap).** `treasury.policy_decisions` stores `policy_version`. **Gap:** it comes from the `POLICY_VERSION` environment variable, a label rather than a measurement. A rule file could change without the label changing. **Fix:** hash the rule files at startup and record the hash.
4. **Production controls fail closed (In PoV).** With `TREASURY_ENV=production`, `config.py` refuses to start if four-eyes or the data-age check is off. Tested in `tests/test_services.py`.
5. **Unverifiable data blocks (In PoV).** Missing reference data, evidence hash or approval returns `BLOCK`.

## Should the rules live in immutable storage?

Immutable storage stops a stored file being edited but does not decide who may publish a new version. Use it for proof, not authorisation.

| Need | Right control |
| --- | --- |
| Stop unauthorised changes | Protected branch, mandatory CODEOWNERS review, signed release |
| Prove which rules applied on a date | Signed policy bundle and hash in WORM Blob, referenced by each decision |
| Detect tampering at runtime | Signature and hash verification at startup, fail closed |
| Detect out-of-band changes | Alerts on new image or changed app settings, scheduled hash drift check |

## Production design

1. **Ownership.** Treasury Risk and Compliance own the policy paths via CODEOWNERS. **Gap:** no `CODEOWNERS` file today.
2. **Protected branch.** Two approvals including a code owner, no direct or force pushes, admins not exempt. **Gap:** not evidenced.
3. **Signed policy bundle.** The release pipeline hashes and signs the rule files with a Key Vault key and writes them to a WORM container.
4. **Verify at startup.** Services refuse to start on signature mismatch.
5. **Record the hash** in `treasury.policy_decisions` in place of the free-text label.
6. **Limits as governed configuration.** Delegated limits change only through an approved change with dual approval, recorded in the evidence archive.
7. **Runtime lock-down.** Read-only container file system. Only the pipeline identity can change images or Container Apps settings. Azure Policy denies out-of-band changes. Privileged access via PIM.
8. **Drift detection.** Alert on new image digests or changed settings.
9. **Segregation of duties.** The author of a rule change cannot be its only approver, and the pipeline identity cannot approve or execute proposals.

## Residual risk

A compromised release pipeline or colluding code owner and developer could publish a malicious rule. Two-person review, signed releases, drift alerts and the recorded bundle hash make misuse detectable and attributable, not impossible.
