# Change control and supply chain

**Concern:** can a malicious or careless change to code, rules, prompts, infrastructure or dependencies weaken a control unnoticed?

## Current state and target

| Control | Detail | Status |
| --- | --- | --- |
| Repository tests | `validate.yml` runs unit tests and builds Bicep on pull requests and pushes to `main` | In PoV |
| Control tests | Cover production fail-closed behaviour, execution checks, evidence and fencing | In PoV |
| Agent evaluation gate | Monthly and on-demand; PR trigger disabled for the demo | In PoV (partial) |
| PR template | Requires tests, no secrets, ADR or plan updates | In PoV |
| Secret hygiene | Credentials and generated `infra/*.json` artefacts are not committed | In PoV (convention) |
| CODEOWNERS | Risk and Compliance own policy paths; Platform owns `infra/` | **Gap** |
| Branch protection | Two reviews including a code owner, required checks, no force push, admins included | **Gap** (not evidenced) |
| Signed commits and releases | Signed policy bundle and images | Production design |
| Image provenance | Pipeline-only builds, recorded digests, deploy by digest | Production design. PoV images are sometimes built and rolled out manually, which drifts from Bicep |
| Dependency and image scanning | Dependabot, Defender for ACR, SBOM in CI | Production design |
| Secret scanning | GitHub secret scanning and push protection | Production design |
| Infrastructure drift | Azure Policy denies out-of-band changes | Production design |
| Prompt and model promotion | Evaluation gate in `enforce` mode plus red teaming | Production design |

## Recommended release flow

1. Pull request passes tests, Bicep build, secret scan and dependency checks.
2. A code owner and a second reviewer approve; authors cannot approve their own change.
3. The pipeline builds the image in ACR, records its digest, signs it and publishes the signed policy bundle to immutable storage.
4. Deployment uses the pipeline identity, deploys by digest and records the bundle hash.
5. Services verify the bundle signature at startup and refuse to run on mismatch.
6. Drift detection alerts if the running image or settings differ from the release record.

## Known PoV drift

Portal images have been rolled out by hand during demos, so the deployed tag can differ from `imageTag` in `infra/apps.bicep`. Production must deploy only through the pipeline.
