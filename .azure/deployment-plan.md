# Azure Deployment Plan

> **Status:** Deployed — Treasury Pulse black sidebar release, 2026-11-25

Generated: 2026-09-30

## Submission release record

The 2026-11-25 portal rollout used the shared image tag `d4d4f06-treasury-pulse-black-20261125`
(ACR run `dt2a`, digest `sha256:39c208089e772606a201639c5270e240c46b18ee7fac99f659c33a70eedb19e0`).
The 2026-11-30 inventory found all nine Norway East Container Apps running that tag. The rollout included
Treasury Pulse branding and authenticated, simulation-only EMIR preparation and XML export. The submission
integrates the rollout's source from `e937aa3` and the forecast promotion changes from `024f51f`, while retaining
newer briefing and forecast presentation changes. The deployed image was built from scoped overlays, not from
the submission tree; no new Azure deployment or live transaction was performed for this repository update.

## Treasury Pulse black sidebar release

Recipe: Azure CLI / existing private ACR task, static HTML and CSS only. Match the sidebar
to the logo, use a red selection accent and anchor the Valeron lockup in the sidebar footer.

All validation checks pass:
- [x] Core validation: verified the approved target and compared both assets to the live baseline. No ARM template changes.
- [x] Docker build: built the two-file overlay using the existing private ACR task.
- [x] Azure Policy and RBAC: verified private registry settings and all nine AcrPull assignments.

### 7. Validation Proof — Treasury Pulse black sidebar

- 25 November 2026: `python -m unittest discover -s tests -p test_services.py` passed all 83
  tests. Browser preview confirmed the edge-to-edge logo, red selection accent and footer order.
  APIM `GET` confirmed the live `dt29` baseline; the staged diff was limited to sidebar HTML and CSS.
- `az acr task show-run` verified the running `dt29` base digest. Private build `dt2a` produced
  `treasury-services:d4d4f06-treasury-pulse-black-20261125`
  (`sha256:39c208089e772606a201639c5270e240c46b18ee7fac99f659c33a70eedb19e0`).
- `az account show`, `az containerapp list`, `az acr show` and `az role assignment list`
  confirmed the approved subscription, nine ready apps, registry Disabled/Deny and AcrPull.

### Deployment evidence — Treasury Pulse black sidebar

- At 15:05 UTC, all nine Container Apps were Running/Succeeded on
  `d4d4f06-treasury-pulse-black-20261125` with their latest revisions ready. The portal revision
  was `ca-treasury-portal--0000067`. Registry policy, AcrPull and the Gold endpoint were unchanged.
- APIM served the staged HTML and CSS byte for byte; the logo PNG and `app.js` hashes were unchanged.

## Treasury Pulse sidebar release

Recipe: Azure CLI / existing private ACR task, static assets only. Put Treasury Pulse at the top
of the sidebar and move the Valeron Group Treasury lockup below the environment label.

All validation checks pass:
- [x] Core validation: approved Azure target and exact live HTML/CSS baseline verified. No ARM template changes.
- [x] Docker build: private ACR build on the running image digest succeeded.
- [x] Azure Policy and RBAC: registry Disabled/Deny; existing AcrPull verified for all nine apps.

### 7. Validation Proof — Treasury Pulse sidebar

- 25 November 2026: `python -m unittest discover -s tests -p test_services.py` passed all 83
  tests. APIM `GET` confirmed that the live HTML and CSS matched the Git baseline, and the
  staged HTML placed Treasury Pulse above the environment and Valeron below it.
- `az acr task show-run` confirmed base run `dt28`. Private ACR task run `dt29` built the
  three-file overlay as `treasury-services:d4d4f06-treasury-pulse-20261125`
  (`sha256:d8a929e46ff68c797f700074ace518782d06773df487d72f4bbbd24dab2e439a`).
- `az containerapp env show`, `az acr show` and `az role assignment list` confirmed the
  existing Norway East environment, private registry policy and all nine AcrPull assignments.

### Deployment evidence — Treasury Pulse sidebar

- At 13:58 UTC, all nine Container Apps were Running/Succeeded on
  `d4d4f06-treasury-pulse-20261125`, with latest revisions ready. The portal revision was
  `ca-treasury-portal--0000066`. Registry policy, AcrPull assignments and the policy engine's
  Gold SQL endpoint were unchanged.
- APIM served the staged HTML, CSS and PNG byte for byte. The live `app.js` hash remained
  identical to the ISO 20022 EMIR release.

## ISO 20022 EMIR download release

Recipe: Azure CLI / existing private ACR task, image only. Export schema-validated simulation XML
for eligible new and historical bank-simulator fills. No ledger rewrite, trade replay or filing.

All validation checks pass:
- [x] Core validation: approved Azure target; execution and portal checks passed. No ARM changes.
- [x] Docker build: legacy fill passed official schema and attachment checks inside the release build.
- [x] Azure Policy and RBAC: registry Disabled/Deny; existing AcrPull verified for all nine apps.

### 7. Validation Proof — ISO 20022 EMIR download

- 25 November 2026: `python -m unittest discover -s tests -p test_execution.py` passed all 45 tests
  with the official ESMA schema; `node --check` passed on the scoped portal overlay.
- Private ACR run `dt28` succeeded, including its legacy-fill smoke test, with image
  `treasury-services:d4d4f06-emir-xml-20261125` and digest
  `sha256:0d569174456946c68b1010db4690adef21ee1a9bcf1f0c4312b48f19601c1891`.
- Expected portal SHA-256: `8f4a53ee19211c27b9ab29ebc89c17fd3dcf22b163faa419902ea5c3c831ae6d`.

### Deployment evidence — ISO 20022 EMIR download

- At 08:58 UTC, all nine Container Apps were Running/Succeeded on `d4d4f06-emir-xml-20261125`
  with their latest revisions ready. The portal served the expected JavaScript through APIM.
  The Gold setting and private registry firewall were unchanged. No trade was replayed, no
  ledger record was changed, and no signed-in download from the live ledger was attempted.

## Confirmed-fill EMIR preparation release (2026-11-24)

Recipe: Azure CLI / existing private ACR task, image only. Project internal EMIR T+1 preparation
records from existing execution ledger rows and display linked audit evidence. No schema migration,
execution changes, Fabric refresh or repository integration.

All validation checks pass:
- [x] Core validation: verified the approved target and passed execution, API and portal checks.
- [x] Docker build: verified private build and portal artifact checksum.
- [x] Azure Policy and RBAC: verified all nine existing AcrPull identities; no policy, role or template changes.

### 7. Validation Proof — confirmed-fill EMIR preparation

- 22:32–22:34 UTC: `python -m unittest discover -s tests -p test_execution.py` (43 passed),
  `python -m unittest discover -s tests -p test_services.py` (83 passed), `node --check` and the
  exact-release portal fixture passed. The fixture covered a confirmed partial fill, linked audit
  evidence, reconciliation breaks, and loading live cases independently of seeded Gold reports.
- Private ACR run `dt27` succeeded for `treasury-services:d4d4f06-emir-confirmed-fills-20261124`,
  digest `sha256:cf6ecfd7d0f1acc70f67c2a7ab95ca447c10cad27677071f2e6d5eda2be5d513`.
  The served-asset candidate SHA-256 matched the tested overlay:
  `41c3217096f8cadb6d4dfd64691dfafeadff50e48de6d59f20620fe603528fb8`.

### Deployment evidence — confirmed-fill EMIR preparation

- At 22:41 UTC all nine apps were Running/Succeeded with latest revisions ready on
  `d4d4f06-emir-confirmed-fills-20261124`. The portal revision `ca-treasury-portal--0000064`
  served the exact tested JavaScript through APIM. The policy Gold setting and private registry
  firewall were unchanged. No hedge was replayed and no authenticated live fill was checked.

## EMIR report drill-down release (2026-11-24)

Recipe: Azure CLI / existing private ACR task, image only. Add read-only report details and label validation
accurately in the portal. Preserve the running funding-order image contents outside the portal script.
No Fabric refresh, report filing, or changes to the execution pathway.

All validation checks pass:
- [x] Core validation: verified the approved target and validated the scoped portal change. No ARM change.
- [x] Docker build: verified private build tag and digest.
- [x] Azure Policy and RBAC: verified existing image-pull access; no policy, role, or template changes.

### 7. Validation Proof — EMIR report drill-down

- 22:12–22:15 UTC: `node --check` and the EMIR fixture checks passed. The fixture covered report selection,
  escaped trade values, missing fields, and cases where legacy submission status is not backed by validation.
- `az account show`, `az containerapp list`, `az containerapp env show` and registry-scope role queries
  confirmed the approved subscription, nine ready apps, existing AcrPull roles, and the Norway East environment.
- `az acr task run` succeeded as `dt26`; image `treasury-services:d4d4f06-emir-drilldown-20261124`,
  digest `sha256:e7cb4f0c5e8a29d83d09ebb3eeb998e64578d2439c48e95b67177e5be54e9b49`.
  The image layers one portal asset onto the previous image pinned by digest. The asset SHA-256
  `0d21a49fd850ab5be597705acc0e53bed7ae6fd374c05e247ef1596ef15324d1` matched the verified local output.

### Deployment evidence — EMIR report drill-down

- At 22:21 UTC, all nine apps were Running/Succeeded on the new tag with their latest revision ready
  (`scripts\deploy_image.ps1 -SkipBuild -Tag d4d4f06-emir-drilldown-20261124`). The portal
  (`ca-treasury-portal--0000063`) served the verified asset through APIM. The policy Gold endpoint
  remained unchanged and registry access remained Disabled/Deny.

## Funding party-order release (2026-11-24)

Recipe: Azure CLI / existing private ACR task, image only. Preserve the running Cash Forecast release and the
policy engine's restored Gold connection. Reject reversed or unevidenced funding parties at submission;
do not replay blocked or pending proposals.

All validation checks pass:
- [x] Core validation: verified the approved target and validated the scoped image source and funding tests.
  ARM build, validation, and what-if do not apply to this image-only update.
- [x] Docker build: verified the existing private build task's image tag and digest.
- [x] Azure Policy and RBAC: verified existing image-pull access; no policy, role, or template changes.

### 7. Validation Proof — funding party order

- At 21:24 UTC, `python -m unittest test_services.AgentRunnerTests test_services.ContractTests test_guardrails test_execution -q`
  with `PYTHONPATH=tests`: 74 passed on the staged image source. Compared the context with the known release
  archive and recovered live overlays; only the funding runner, instructions, and schema differ from the live release.
- `az account show`, `az containerapp list`, and `az role assignment list --scope <registry> --include-inherited`:
  approved subscription enabled; all nine baseline revisions ready with AcrPull and the policy engine Gold endpoint.
- `az acr task run` succeeded as `dt24` for `treasury-services:d4d4f06-funding-order-20261124-2124`,
  digest `sha256:ce40ece5b67f4ce7c2d1b421e65c2abf1cf6675e6a3c41b342ec4112ea0a6cd0`. No registry firewall change.

### Deployment evidence — funding party order

- `scripts\deploy_image.ps1 -SkipBuild -Tag d4d4f06-funding-order-20261124-2124`: all nine apps Running/Succeeded,
  latest revisions ready at 21:34 UTC. The policy engine retained its Gold endpoint; ACR remained Disabled/Deny.
- The live runner, funding instructions, proposal schema, Gold access code, and portal JavaScript matched the staged
  hashes. No Fabric refresh, live agent run, or proposal replay was performed.

## Policy engine Gold connection repair (2026-11-24)

Recipe: Azure CLI, single Container App configuration update. Restore only `GOLD_SQL_SERVER` on the policy
engine using the existing Control API endpoint in the same PoV. `infra\apps.bicep` already declares the
setting. Preserve the running image, managed identity, and approval settings. No proposal replay or execution.

All validation checks pass:
- [x] Core validation: confirmed the approved subscription, current revision, configuration drift, and Gold endpoint.
  ARM build, validation, and what-if do not apply to this targeted environment-variable update.
- [x] Docker build: not applicable; preserve the current shared image.
- [x] Azure Policy and RBAC: preserve existing managed identity and role assignments.

### 7. Validation Proof — policy engine Gold connection

- `az account show`, `az containerapp env list`, and `az containerapp list`: confirmed the existing enabled PoV
  subscription, the ready Norway East environment, all nine apps on one image, and ready policy revision `0000040`.
  The Control API has one valid Fabric Gold endpoint and the policy engine has none.
- `az policy assignment list`: no assignments returned at the target group scope. `infra\apps.bicep` already
  declares `GOLD_SQL_SERVER` and the existing policy-engine managed identity; no role or image change is planned.

### Deployment evidence — policy engine Gold connection

- `az containerapp update --set-env-vars GOLD_SQL_SERVER=<existing Fabric endpoint>` restored only the missing
  setting. Policy engine revision `ca-treasury-policy-engine--0000041` is Running and Healthy.
- Read-only probes from that revision under its managed identity successfully read all eight Gold reference
  views used by funding checks, including `fx_rate_latest`. No proposal was replayed, approved, or executed.

## Cash Forecast aggregate payroll release (2026-11-24)

Recipe: Azure CLI / existing private ACR task, image only. Preserve the running `dt22` baseline, including
non-payroll FX grounding and the counterparty portal fix. Permit only Cash Forecast to read approved aggregate
Payroll in its Gold forecast and backtest products; no source payroll, Fabric or infrastructure changes.

All validation checks pass:
- [x] Core validation: verified the approved subscription and nine current app revisions and tested the staged source.
  ARM build, validation and what-if do not apply to this image-only update.
- [x] Docker build: verified the private ACR task succeeded on the reviewed release context.
- [x] Azure Policy and RBAC: reviewed existing assignments and confirmed all nine identities retain image pull access.

### 7. Validation Proof — Cash Forecast aggregate payroll (2026-11-24 UTC)

- 20:36: `python -m unittest test_services.GoldTests test_services.ControlApiTests test_services.AgentRunnerTests test_services.PolicyTests -q`
  with `PYTHONPATH=tests`: 53 passed on the staged release. `node --check` passed on the staged portal script,
  which matched the running release and prior counterparty artifact SHA256.
- 20:36: `az account show`, `az containerapp list`, `az role assignment list --scope <registry> --include-inherited`:
  approved subscription and nine ready baseline revisions verified; AcrPull confirmed for all nine identities.
  Reviewed the existing Bicep registry roles; no role or infrastructure changes.
- `az acr task run` succeeded as `dt23` for `treasury-services:d4d4f06-cash-payroll-20261124-2036`,
  digest `sha256:0d42826f3a38111a780d5344762d138b6ae0abb24b4d600e7a92b1b5c4b420e2`. Public access was
  Disabled/Deny at build submission; no firewall change was made.

### Deployment evidence — Cash Forecast aggregate payroll

- `scripts\deploy_image.ps1 -SkipBuild -Tag d4d4f06-cash-payroll-20261124-2036` rolled out the private build.
  At 20:45 UTC all nine apps reported Running/Succeeded with their latest revision ready and the same tag.
  Registry public access and default action remained Disabled/Deny.
- Running Control API and Agent Runner files matched the staged SQL, access control, and Cash Forecast prompt hashes.
  The portal returned HTTP 200 and served the unchanged counterparty script.
- No live Gold query, Fabric refresh, or end-to-end agent run was performed.

## Counterparty limit utilisation release (2026-11-24)

Approved scope: update the existing PoV Gold notebook and portal, then refresh the synthetic medallion and
affected Power BI reporting. Preserve the running application and notebook changes outside the counterparty fix.
No new infrastructure, role changes, commit or push. The user confirmed the existing subscription and authorised
temporary registry opening only if the private task cannot build; restore Disabled/Deny before rollout.

Recipe: Azure CLI / existing Fabric scripts; application and definition updates only.

All validation checks pass:
- [x] 1. Core Validation (CLI, auth, build, validate, what-if): existing deployment and authenticated access confirmed; ARM template checks are out of scope for this image and Fabric definition update.
- [x] 2. Docker Build (if containerized): existing private ACR task produced the scoped image.
- [x] 3. Azure Policy Validation: existing Defender assignments inspected; no infrastructure or role changes.

### 7. Validation Proof — counterparty utilisation (2026-11-24 UTC)

- 13:55: `python -m unittest test_repository_artifacts.FabricArtefactTests test_services.PortalTests test_execution test_daily_batch -q` with `PYTHONPATH=tests`: 55 passed; `node --check` and `git diff --check` passed.
- 13:56–13:58: `az account show`, `az containerapp list`, `az role assignment list --include-inherited --fill-principal-name false`: approved subscription enabled; nine apps Running/Succeeded on `d4d4f06`, with AcrPull confirmed for all nine. Reviewed the existing Bicep role assignments.
- 13:58: `az acr task show-run --run-id dt21`: succeeded for `treasury-services:d4d4f06-counterparty-20261124`, digest `sha256:d59659b678da5ea811bca43d6cb239164ff6f2bce464ea1fc9400e52b7d252ce`. Context was `d4d4f06` with only the four counterparty portal hunks; staged JavaScript SHA256 `d7fbc67727d60ee90643ab4b586245297594537a77a9f777562c81b981812890`. `az acr show` confirmed Disabled/Deny throughout; no opening was required.
- Fabric API confirmed capacity Active, no orchestrator in flight, and exactly one live match for each notebook patch block.

### Deployment evidence — counterparty utilisation

- Updated existing `nb_gold_products` (`67c856af-64e3-4f0a-884c-8c5b80bb31f2`) in place and read it back;
  verified every cell source and the lakehouse attachment. Only the two counterparty calculation blocks changed.
- Landed the `2026-11-24` synthetic batch with `scripts\land_daily_batch.py --as-of 2026-11-24 --no-trigger`.
  The single orchestrator run `095e3a2c-d2e0-457a-9b3c-fb2b304e18b6` completed at 14:38 UTC and published
  `gold-20261124T143420Z-9fd93c07`. All 27 Warehouse views matched the Gold tables.
- Rolled out the verified image to all nine existing PoV apps using `az containerapp update --image`.
  Each reported Running/Succeeded with its latest revision ready. The portal (`ca-treasury-portal--0000059`)
  and its configuration returned HTTP 200; the served JavaScript SHA256 matched the reviewed artifact.
- The Warehouse exposes `limit_sek` as a 19-digit integer. All 40 bank utilisation rows matched exposure divided by
  limit, and the SEK 2.5bn limits are positive in both Gold products. Lion City Treasury Bank's genuine synthetic
  breach remained visible at 106.01%; no negative utilisation remained.
- Updated the utilisation measure and the **Banks needing review** card in both existing Power BI reports. Direct Lake
  framing and the report-only Import refresh completed at 14:41 UTC. Verified both original report bindings, saved card
  definitions and all 40 bank-level DAX results. Independent visual extraction was unavailable to the Power BI MCP
  connection; interactive rendering was not verified there.

## Proposal expiry release (2026-11-23)

Approved scope: use the existing Azure CLI/script recipe to build the shared service image and roll all nine
existing Container Apps to the same unique release tag. The runner assigns expiry 24 hours after submission in UTC,
independently of the source watermark. Data-age settings remain unchanged; policy details distinguish watermark
consistency from age enforcement. Existing rejected proposals are not renewed.

The user confirmed subscription `374a14f9-ffda-4eb9-a628-8ae60a2de9d0` and temporary public registry access for the
build, restoring both public access Disabled and default action Deny. No infrastructure, roles, Fabric definition,
Gold refresh, agent execution, commit, push or merge is requested. Existing environment `cae-treasury-pov-noe`
in Norway East is reused; no azd provisioning is needed for an image-only update.

Preflight found all nine apps on a newer image `187a928` (ACR run `dt1t`), rather than the earlier `024f51f`.
The additional runtime change in that Git release is the Bank-feed status column label. Preserve it in this build
alongside the current branch's forecast-promotion and headroom changes; do not revert that label during rollout.

All validation checks pass:
- [x] 1. Core Validation (CLI, auth, build, validate, what-if): authenticated user, confirmed Enabled subscription,
  nine existing Running/Succeeded apps and existing Succeeded environment. ARM build/validate/what-if are not
  applicable: no infrastructure templates or parameters are changing.
- [x] 2. Docker Build (if containerized): Dockerfile and `src` context reviewed, offline tests and syntax checks pass.
  Local Docker unavailable; approved remote ACR build `dt1u` succeeded before any app update.
- [x] 3. Azure Policy Validation: existing three Defender assignments inspected; no infrastructure policy changes.
  All nine workload identities have existing AcrPull at the registry; no new roles or propagation gate required.

### 7. Validation proof - proposal expiry (2026-11-23 UTC)

| Check | Command / evidence | Result |
|---|---|---|
| Regression and contracts, 17:22 UTC | `$env:PYTHONPATH = 'tests'; python -m unittest test_services test_execution test_repository_artifacts -q` | Passed: 140 tests; includes server expiry override/omission, independent stale-data block, exact 24-hour expiry rejection, pre-execution and delegated-approval checks |
| Python and patch, 17:22 UTC | `python -m compileall -q src\services\treasury_services`; `git diff --check` | Passed |
| Azure targets, 17:21 UTC | `az account show`; `az containerapp list -g rg-treasury-control-pov-swc`; `az containerapp env show -n cae-treasury-pov-noe -g rg-treasury-control-pov-swc` | Confirmed approved subscription, all nine apps Running/Succeeded; existing Norway East environment Succeeded |
| Roles and policies, 17:22 UTC | `az role assignment list --scope <registry-id> --include-inherited`; `az policy assignment list --disable-scope-strict-match` | All nine AcrPull identities present; existing three Defender assignments; no RBAC changes |
| Registry baseline, 17:21 UTC | `az acr show -n crtreasurypovicxcj5t6` | Public access Disabled, default action Deny; restore both in outer finally |
| Retained portal behavior, 17:25 UTC | `$env:PYTHONPATH = 'tests'; python -m unittest test_services.PortalTests test_cash_forecast_promotion -q`; `node --check src\services\treasury_services\portal\app.js`; `git diff --check` | Passed: 15 tests, JavaScript syntax and patch checks; Bank-feed status label preserved |
| Container build, 17:25 UTC | `az acr build --registry crtreasurypovicxcj5t6 --image treasury-services:e02551f-expiry-20261123-1725 --file services\Dockerfile . --no-logs` (from `src`) | Succeeded: `dt1u`; digest `sha256:e8053f8f730947648f173a446b6c90dfb570c262621b8cc95dacef1018e6d1a2` |
| Registry restoration, 17:25 UTC | `az acr update -n crtreasurypovicxcj5t6 --public-network-enabled false --default-action Deny`; `az acr show` | Restored and read back Disabled/Deny in outer finally |
| Static and live roles, 17:26 UTC | Review `infra\apps.bicep`, `infra\modules\app-role-assignments.bicep`; `az role assignment list --assignee-object-id <runner-principal> --all` | Existing ServicePrincipal-scoped AcrPull unchanged; runner retains Foundry User, proposal/result queue Sender, run queue Receiver, Blob Reader and telemetry publisher |

### Deployment proof (2026-11-23 UTC)

- ACR build `dt1u` succeeded for `treasury-services:e02551f-expiry-20261123-1725`; digest
  `sha256:e8053f8f730947648f173a446b6c90dfb570c262621b8cc95dacef1018e6d1a2`.
  This unique tag includes the local expiry fix; no new Git commit was requested or created.
- `scripts\deploy_image.ps1 -Tag e02551f-expiry-20261123-1725 -SkipBuild` completed successfully for all nine apps.
  Final `az containerapp list` assertions confirmed the expected image, Running/Succeeded and latest-ready revision
  equal to latest revision on every app. No infrastructure or identity changes were made.
- Registry public access and firewall default action were restored in outer finally and read back as Disabled/Deny.
  Live AcrPull assignments remained present for all nine workload identities.
- Read-only `az containerapp exec` inspected the deployed runner and policy source, confirming prompt version
  `2026.11-pov.3`, 24-hour validity, submission-clock stamping and separate age-policy explanations.
  `sha256sum` output in the running container matched local runner, policy and schema bytes exactly.
- Policy engine and regulatory validator both retain `MAX_DATA_AGE_HOURS=0`, unchanged for static PoV data.
- Portal, configuration and JavaScript returned HTTP 200; anonymous `/treasury/me` returned 401.
  Served portal JavaScript matched local source SHA256
  `a09a08c4da0b6a7b784c5f6ef12c3c0a1ed75797ce8a4074cebab5cfb06a2991`, including the existing Bank-feed status label.
- No Gold query, data refresh, agent execution or live business-workflow test was performed.
  Existing rejected records are unchanged. Use **Run a fresh analysis** if a cached briefing is returned, so the
  runner creates a new proposal with the corrected expiry rather than reusing a previous result.

## Cash forecast promotion and headroom release (2026-11-23)

Approved scope: publish only `nb_cash_forecast_ml`, build the shared service image and roll all nine existing
Container Apps to the same immutable tag. No infrastructure, APIM SKU, roles, data refresh or model run is requested.
The user approved temporary registry public access for the build and restoration afterwards, and confirmed the
existing PoV subscription `374a14f9-ffda-4eb9-a628-8ae60a2de9d0`. Commit on the current branch; do not push or merge.

The notebook gate retains the incumbent unless a candidate improves portfolio WAPE on a common unseen holdout.
The 30-point legacy uplift remains a reported business target. The portal uses active-model accuracy and labels
headroom with its configured projection horizon and calculation. Existing full-history models will continue serving
until 13 unseen actual weeks are available; publishing this notebook does not itself retrain or promote a model.

All validation checks pass:
- [x] Core validation: verify Azure identity, existing targets and notebook rendering; no ARM deployment/what-if
  because this release does not provision infrastructure.
- [x] Build verification: focused offline promotion/artifact tests, Python compilation and JavaScript syntax.
  Docker is not installed locally; the approved ACR build must succeed before any app rollout.
- [x] Azure Policy and role verification: inspect existing assignments and the image-pull managed identity;
  no policy, network topology or role changes.
- [x] Deployment verification: read back notebook source; confirm all nine apps use the release image and are
  healthy; fetch the served portal script and verify the title/formula and active-model reporting.

### Validation proof (2026-11-23 UTC)

| Check | Command / evidence | Result |
|---|---|---|
| Promotion logic | `python -m unittest discover -s tests -p test_cash_forecast_promotion.py -q` | Passed: 10 tests, including acceptance, rejection, initial activation, unseen holdout, active-artifact failure and portal model selection |
| Repository artifacts | `python -m unittest discover -s tests -p test_repository_artifacts.py -q` | Passed: 19 tests |
| Build/syntax | `python -m compileall -q src scripts fabric\notebooks`; `node --check src\services\treasury_services\portal\app.js`; `git diff --check` | Passed; remote container build remains a deployment prerequisite before rollout |
| Notebook render and target | Render using manifest IDs and `deploy_fabric_medallion.render/to_ipynb`; compile Python, parse notebook JSON; Fabric GET existing notebook | Passed: `nb_cash_forecast_ml` is accessible; no unresolved placeholders |
| Subscription and target apps | `az account show`; `az containerapp list -g rg-treasury-control-pov-swc` | Enabled confirmed subscription; nine existing apps Running/Succeeded on prior tag `47a90c2`, an ancestor of this release |
| Policies and RBAC | `az policy assignment list --disable-scope-strict-match`; `az role assignment list --scope <registry-id> --include-inherited` | Existing three Defender assignments; AcrPull present for all nine workload identities; no role or infrastructure changes |
| Registry baseline | `az acr show -n crtreasurypovicxcj5t6` | Public access Disabled, default action Deny; restore both after the approved build |

### Deployment proof (2026-11-23 UTC)

- Release commit/image tag: `024f51f`; ACR build `dt1s` succeeded, digest
  `sha256:42e381a69df44953ab1fc857850f56542186520ecc8611298cf53d74a1b150b8`.
- `scripts\deploy_image.ps1 -Tag 024f51f` built successfully but an Azure CLI connection reset interrupted
  polling after the second app update. Live inspection confirmed those two apps had succeeded.
  `scripts\deploy_image.ps1 -Tag 024f51f -SkipBuild` completed the rollout without rebuilding.
- All nine apps are `Running`/`Succeeded`, share `treasury-services:024f51f`, and have their latest revision ready.
- Both registry settings were restored and read back: public network access `Disabled`, default action `Deny`.
- Published only notebook `50fc6705-a58b-4c86-8ff4-be7f168e61df` in Treasury-Gold-PoV, using the existing
  manifest and deployment rendering helpers. Fabric `getDefinition` readback matched every source cell.
  A pre-release definition backup is retained outside the repository in the session artifacts.
- `https://apim-treasury-agent-dev-pov-swc.azure-api.net/portal/` and `/portal/config.json` returned 200.
  Served `/portal/app.js` matched the local release byte-for-byte, SHA256
  `0941e6f9ad59fa2c4c01e2d5f687cda92c68cd991fc4121643fef319c9c97041`.
  Unauthenticated `/treasury/me` still returned 401.
- Additional portal regression validation:
  `$env:PYTHONPATH = 'tests'; python -m unittest test_cash_forecast_promotion test_repository_artifacts test_services.PortalTests -q`
  passed all 34 tests. The existing portal assertion now allows WAPE in the technical performance section,
  where its calculation is explained.
- No Gold data refresh, notebook execution, agent run, model retraining or promotion was performed. The gate
  is published for the next eligible run; no live end-to-end ML execution is claimed.

## Current architecture baseline clarification (design only, 2026-11-20)

The maintained diagrams distinguish the **production target** from the **documented PoV**.
The production cost baseline is Fabric F16 without Power BI, native portal charts through the Control API,
Azure Firewall Standard, two Standard v2 APIM gateways and eight application roles (no bank simulator).
Purview is planned and priced for production, not deployed in the PoV.

The PoV retains F2 and the existing Power BI Advanced Analytics page; no portal or infrastructure change is made by
this documentation correction. Its nine apps include the bank simulator and run in Norway East. The OneLake
upload-complete event drives Activator; the deleted Storage Event Grid topic is not a deployed trigger.
Signed-image admission, mandatory agent evaluations and the full private production perimeter remain target controls.
The planned ADR 0010 streaming path still needs sizing and pricing beyond the batch/ML/Warehouse estimate.

See the [component comparison](../docs/architecture/README.md#component-alignment-and-deliberate-differences).
The dated deployment records below remain historical evidence, not an assertion that all target controls are live.

## 0a. Funding guardrails (2026-11-11)

Nine deterministic `GR-*` rules (credit headroom, sanctions and jurisdiction, Gold-backed transfer pricing, thin capitalisation, solvency, payables anomalies, FX VaR, SEK 10m daily cap, fail-closed data) run in the policy engine and again before execution, with a SEK 2.5m Treasury alert tier. Three new Gold products need the Fabric deploy, a Gold refresh and the warehouse views script (F2 running). Thresholds are illustrative; see [ADR 0015](../docs/decisions/0015-deterministic-funding-guardrails.md).

## 0. Delegated auto-approval (2026-10-20) - deployed and verified

In-limit Funding (<= SEK 5m, POL-FUND-001) and Hedge (<= SEK 100m, POL-FX-003) proposals that pass every policy rule are approved by the policy engine as `SVC-DELEGATED-AUTHORITY` (rule `DA-LIMIT-01`), then follow the normal validation, execution and reconciliation path. Above-limit or doubtful cases stay with the Treasurer. The validator re-checks the limit (`PX-AUTH-01`). Kill switch: `AUTO_APPROVE_ENABLED`. See ADR 0001.

**Deployment proof (2026-10-20):**

- Gold refresh (`scripts/refresh_gold.py --resume --redeploy --views`, run `391fd697-da91-4cc8-9a71-db6ade392368`) published `treasury.treasury_policy` (9 rows, 17 views).
- Image `treasury-services:aaaa05c` (ACR run `dtp`; earlier iterations 4c01824 and d032bee) is live on all nine apps via `infra/apps.bicep`. The SQL migrator job re-ran and applied `GRANT SELECT, INSERT ON treasury.approvals TO treasury_policy_engine`. The first rollout failed on a missing `asdict` import and then on that missing grant; both were fixed and re-tested.
- Manual step, not in IaC: `id-treasury-policy-engine-pov-swc` (objectId `983091e1-37e4-446f-a6f1-ff51ef6ace13`) was given **Viewer** on the Fabric `Treasury-Gold-PoV` workspace through the Fabric roleAssignments API.
- In-limit test: Hedge EUR 2,000,000 (SEK 22.5m) became `Approved` by `SVC-DELEGATED-AUTHORITY`, passed validation including `PX-AUTH-01` ("within delegated authority (SEK 100,000,000)") and reached `Executed`.
- Above-limit test: Hedge EUR 10,000,000 (SEK 112.5m) stayed `PendingApproval` ("exceeds the delegated limit SEK 100,000,000; the Treasurer approves").

**Before deploying (done):** the policy-engine identity needs read access to the Fabric Gold warehouse (it now receives `GOLD_SQL_SERVER`); without it the rule fails safe and every proposal goes to the Treasurer. Build a new immutable image, deploy `infra/apps.bicep`, and run the end-to-end runbook (section 10) with an in-limit and an above-limit proposal.

## 0. AI capacity hardening (2026-10-20)

### Confirmed scope

- Increase the existing `gpt-5.4-mini` Data Zone Standard deployment from 30K to 100K TPM, within the verified
  1,000K TPM Sweden Central subscription quota.
- Use the existing private Premium Service Bus namespace to queue agent runs so bursts wait instead of sending
  simultaneous model requests directly.
- Preserve the synchronous portal experience: the Control API waits for the correlated queued result and returns
  the same response shape. A bounded timeout returns an explicit service-unavailable response.
- Add dedicated `agent-run-requests` and session-enabled `agent-run-results` queues with queue-scoped managed
  identity sender/receiver roles only for the Control API and Agent Runner.
- Limit model-facing Gold queries to 40 rows per tool call, with a default of 25, while preserving the existing
  product and filter allowlists, watermarks and deterministic proposal workflow.
- Include the already validated JSON-safe Azure OpenAI rate-limit handling in the same immutable service release.
- Preserve portal authentication, APIM boundaries, all approval/execution controls, existing model selections,
  Fabric products, private networking and unrelated RBAC.

### Planned implementation

1. Parameterise the `gpt-5.4-mini` deployment at 100 capacity units in `infra/ai-services.bicep`.
2. Extend the Service Bus module with per-queue session and lock-duration settings, then create the two agent-run
   queues and least-privilege role assignments in `infra/data-services.bicep`.
3. Add request/reply helpers to the Service Bus client. The Control API enqueues a run with a correlation ID and
   waits only for that result session.
4. Move Agent Runner execution into a reusable function and start one Service Bus consumer per replica. Each
   consumer completes the request only after its correlated result has been sent.
5. Cap the `query_gold` tool contract and runtime enforcement at 40 rows, defaulting to 25.
6. Add tests for queue correlation, timeout/error propagation, queued execution and Gold row caps.
7. Run service tests, Python/JavaScript checks, Bicep lint/build, subscription validation, what-if, policy and RBAC
   review through the mandatory validation workflow.
8. Build an immutable image, deploy AI capacity, data services and applications in dependency order, then verify
   model capacity, queue health, all nine Container Apps, authentication boundaries and one live queued run.

### Cost and safety

- Standard model capacity and the two queues add no expected fixed monthly charge; model billing remains based on
  tokens actually consumed and the existing Premium Service Bus messaging unit is reused.
- No resource deletion, public-network change, credential change, Fabric refresh or destructive action is planned.
- User approved implementation and deployment to subscription `ME-MngEnvMCAP778902-phwill-1`
  (`374a14f9-ffda-4eb9-a628-8ae60a2de9d0`) in Sweden Central on 2026-10-20.

---

## 0. Agent rate-limit error handling (2026-10-20)

### Confirmed scope

- Convert Azure OpenAI `429 rate_limit_exceeded` failures into a clear JSON response telling the user to retry after one minute.
- Make the Control API safely handle non-JSON downstream failures instead of raising a second JSON-decoding exception.
- Make the portal display a safe service-unavailable message when an upstream response is not JSON.
- Preserve agent tools, model selection, proposals, approvals, execution, networking, identities and RBAC.

### Deployment plan

1. Run the treasury service tests, Python compilation and portal JavaScript syntax check.
2. Build and validate `infra/apps.bicep` with a new immutable service image tag.
3. Build the current `src` tree through the trusted ACR task.
4. Deploy the existing application template without infrastructure changes.
5. Verify all Container Apps are healthy and rate-limit failures produce JSON rather than an unhandled server error.

---

## 0. Advanced Analytics portal page (2026-10-20)

### Confirmed scope

- Remove the embedded Power BI control-tower report from the Liquidity Cockpit.
- Add a dedicated **Advanced Analytics** page directly below Regulatory Reporting in the portal navigation.
- Keep Power BI read-only and clearly separate from proposals, approvals and execution.
- Preserve the existing report, reporting workspace, semantic model, portal authentication and API boundaries.

### Deployment plan

1. Run the portal tests and JavaScript syntax check.
2. Build and validate `infra/apps.bicep` with a new immutable service image tag.
3. Build the current `src` tree through the existing trusted ACR task.
4. Deploy the application template without changing networking, identities, RBAC or data services.
5. Verify the live navigation order, dedicated report route, authentication boundary and Container App health.

---

## 0. Temporary shared-browser egress range (2026-10-19)

### Confirmed scope

- Allow the bounded range `20.236.10.0`–`20.236.11.255` through the Agent APIM `/portal` API.
- Preserve the private `10.0.0.0/8` range and the five existing approved public addresses.
- Do not change `/treasury` authentication, the private Execution APIM, Container Apps, identities or RBAC.
- Gateway logs showed one page load distributed across `20.236.10.120`, `20.236.10.163` and `20.236.11.42`, causing the HTML to load while JavaScript assets failed with `403`.

### Deployment plan

1. Rebuild and lint `infra/apps.bicep`.
2. Validate and preview the current application deployment with the shared-browser range supplied through `apimAllowedClientIpRanges`.
3. Reapply the subscription-level application deployment without creating or deleting resources.
4. Verify the live portal policy, authentication boundary, APIM topology and Container App health.

---

## 0. Per-request agent cost observability (2026-10-16)

### Confirmed scope

- Aggregate model-reported usage across every Responses API call in one agent run.
- Return input, cached input, uncached input, output and total tokens with the agent response.
- Estimate request cost from a dated Azure retail price card and fail visibly when a model price is unavailable.
- Emit one privacy-safe Application Insights event plus token, cost and duration metrics per run.
- Exclude prompts, completions, entity data, account data and user identifiers from cost telemetry.
- Update both maintained architecture diagrams and their editable Excalidraw sources.

### Deployment plan

1. Run the repository tests and Python compilation.
2. Compile and lint `infra/apps.bicep`; validate and preview the existing application deployment with only a new
   immutable image tag.
3. Build the current `src` tree through the existing trusted ACR task.
4. Update the Container Apps to the new image through the existing `infra/apps.bicep` deployment, preserving APIM,
   networking, identities, role assignments and the GSA allow-list.
5. Verify the agent-runner revision is healthy, still has `AcrPull` and Application Insights publisher access, and
   returns a usage envelope on an authenticated agent request.
6. Query Application Insights for the correlated `TreasuryAgentRequestCost` event.

No database migration, data refresh, resource deletion, RBAC change or Fabric capacity action is required.

---

## 0. PoV cost-optimisation change (2026-10-14)

### Confirmed scope

- Preserve Service Bus Premium, its private endpoint and queue-scoped managed-identity roles.
- Change the Fabric F2 daily pause from 23:00 to 18:00 UK time, as approved on 2026-10-14; keep its timezone handling, capacity-only identity scope and conditional suspend behavior unchanged.
- Preserve `minReplicas=1` for every Container App to avoid cold starts or event-scaling risk during demonstrations.
- Keep the portal, agent runs, approvals, deterministic policy checks, execution simulation, reconciliation and governance views demonstrable end to end.

### Planned changes

1. **Stage replacement APIM gateways on the Developer tier.**
   - Create separate Developer-tier agent/control and execution gateways so the logical and identity boundaries remain visible in the demo.
   - Use classic VNet injection to reach the internal Container Apps environment; create dedicated APIM subnets because the existing Standard v2 integration subnet is delegated to `Microsoft.Web/serverFarms`.
   - Reapply the current APIs, policies, Entra audiences, managed identities and diagnostics.
   - Use External VNet mode for the browser-facing agent gateway. Serve only the static `/portal` files publicly because Global Secure Access egress addresses rotate; keep `/treasury` available only to valid Entra tokens so the managed agent identity can call it.
   - Use Internal VNet mode for the execution gateway. Resolve its default hostname to the private VIP through a linked `azure-api.net` private DNS zone; add the agent gateway's public address to the same zone because it shadows public Azure DNS inside linked VNets. Azure rejected Private Link on VNet-injected classic APIM with `PrivateEndpointNotSupportedForVnetInjectedService`.
   - Add the replacement portal URL to the SPA registration before cutover.
   - Verify portal sign-in, agent Gold reads, approval, execution and reconciliation on the replacement gateways before removing either Standard v2 instance.
   - The final APIM hostname will change because Standard v2 cannot be converted in place to the classic Developer tier; update portal links and documentation accordingly.
2. **Make the unused Foundry capability-host data services optional and disable them for the PoV.**
   - Stop deploying Azure AI Search, Cosmos DB and their private endpoints when `agentNetworkInjection=false`.
   - Remove the associated Search and Cosmos role assignments and Foundry connections in that mode.
   - Preserve the current Container Apps agent runner, Foundry project and model deployments.
   - Delete Search and Cosmos only after Bicep what-if shows those resources and their private endpoints as the intentional delete set and live metrics still show zero application use.
3. **Reduce observability retention and ingestion.**
   - Change Log Analytics retention from 90 to 30 days.
   - Retain Container Apps, APIM, Service Bus, SQL and application failure/error diagnostics required for the demo.
   - Disable low-value verbose diagnostic categories only where the portal's Governance & Audit evidence does not depend on them.
4. **Validate and deploy in stages.**
   - Run repository tests, Bicep lint/build/validate and what-if.
   - Deploy non-destructive prerequisites and replacement gateways first.
   - Run the end-to-end demo path against the replacement gateways.
   - Obtain a final destructive-action confirmation immediately before deleting the two Standard v2 APIM instances, Search, Cosmos and their private endpoints.

### Expected result

- Estimated steady-state saving: approximately **$44–45/day** from APIM tier reduction and removal of unused Search/Cosmos, plus a smaller Log Analytics reduction.
- Service Bus networking, Fabric scheduling and always-warm Container Apps remain unchanged.
- Recorded PoV deviations: Developer APIM has no SLA or availability zones; Search/Cosmos capability-host storage is omitted while the PoV uses the Container Apps runner.

### Approval and implementation

- User approved the staged plan on 2026-10-14.
- Bicep now supports side-by-side Developer gateways on dedicated non-delegated subnets while retaining Standard v2 as the production default.
- Search deployment and all dependent roles/connections are conditional; the PoV uses `deploySearch=false`.
- The live Foundry account retains its creation-time `agentNetworkInjection=true` setting. Cosmos, agent Storage, capability-host connections and roles are separately conditional on `deployAgentCapabilityHost`; the PoV sets that false.
- Log Analytics retention is parameterised to 30 days for the PoV. Runtime Storage and ACR keep metrics but stop verbose resource-log ingestion; diagnostics needed for the demo remain enabled.
- Service Bus, Fabric scheduling and Container App replica settings are unchanged.
- Initial Developer APIM deployment created both VNet-injected services but failed only on the unsupported private endpoints. The approved recovery removes those endpoint modules for Developer, adds private DNS for the services' private VIPs and retains Standard v2 private endpoints as the production-default path.

---

## 0. Current change — restrict public portal access (2026-10-13)

The Container Apps portal is healthy but intentionally private. The supported browser path is the public Agent APIM route:

`https://apim-treasury-agent-dev-pov-swc.azure-api.net/portal/`

Apply the existing service-level APIM `ip-filter` with this allow-list:

- private Azure callers: `10.0.0.0`–`10.255.255.255`;
- approved direct public IPv4 address: `5.80.211.152`;
- temporarily observed Global Secure Access egress addresses: `20.107.5.167`, `20.107.46.209`, `108.142.230.59`, and `172.201.77.43`.

The change applies to both `/portal/` and `/treasury`, so the browser can load the static portal and call the Control API from the same approved address. Existing Entra JWT validation, app-role enforcement and rate limiting on `/treasury` remain unchanged. The execution APIM remains private and is not modified.

Deployment scope: update only the policy on `apim-treasury-agent-dev-pov-swc`, using the policy already defined by `infra/apps.bicep` (`agentApimPublicNetworkAccess=Enabled`, `agentApimIpFilterEnabled=true`). The temporary public allow-list is `['5.80.211.152', '20.107.5.167', '20.107.46.209', '108.142.230.59', '172.201.77.43']`. No resources are created or deleted. The GSA addresses can rotate, so this is a temporary PoV workaround rather than a durable identity or network boundary.

Verification:

1. Through the currently observed GSA path, `GET /portal/` returns `200`.
2. The live Agent APIM service policy contains only the private `10.0.0.0/8` range and the five approved public addresses above.
3. `/treasury` without a valid Entra token continues to return `401`.
4. The execution APIM remains `publicNetworkAccess=Disabled`.

---

### Guided walkthrough image deployment (2026-10-13)

Diagnosis: the guided walkthrough is merged in source, but the live portal still serves `treasury-services:c93f0af`, which predates the feature. Live `/portal/` HTML does not contain `id="guided-tour"` and live `app.js` does not contain `TOUR_STEPS`.

Plan:

1. Build the current `src` tree through the existing trusted ACR task as image `treasury-services:a923384`.
2. Validate `infra/apps.bicep` with the successful temporary-GSA deployment parameters and `imageTag=a923384`.
3. Deploy the apps template without changing the current Agent APIM allow-list or execution boundary.
4. Verify the portal revision uses `a923384`, `/portal/` contains the guided-tour control, `/portal/app.js` contains the route-aware agent tour, and portal/config requests return 200.

No resource deletion, data migration, database migration or Fabric operation is required.

---

### City-based entity names and portal labels (2026-10-13)

Replace generated numeric legal names such as `Valeron Germany 02 Ltd` and `Valeron Germany 38 Ltd` with unique country-and-city names such as `Valeron Germany Stuttgart Ltd` and `Valeron Germany Berlin Ltd`. Keep the stable `ENT###` keys in the data model for joins, evidence and deterministic execution, but resolve those keys to legal names in all normal portal labels, tables, alerts, proposal summaries and displayed audit text.

Deployment plan:

1. Regenerate the committed clean packages, regional workbooks, compliance evidence and degraded landing extracts.
2. Land the next dated synthetic batch through Bronze, Silver, Governance and Gold, then verify the city names in `treasury.dim_entity`.
3. Build the current `src` tree as `treasury-services:bdb3286`.
4. Deploy `infra/apps.bicep` with the existing APIM, identity, networking and GSA allow-list parameters unchanged.
5. Verify the portal revision uses `bdb3286`, the live JavaScript resolves `dim_entity`, portal requests return 200, and the execution APIM remains private.

No resource deletion, RBAC change, database migration or change to the stable entity identifiers is required.

---

### Navigation-focused guided tour (2026-10-14)

Replace the prior agent-card walkthrough with a nine-step tour covering every left-navigation experience: Liquidity Cockpit, Approvals, Cash Forecast, Intercompany Funding, FX Hedging, Covenants & Fees, Regulatory Reporting, Agent Console and Governance & Audit. Each step opens its page and explains the problem solved, the important calculations or limits, how to interpret the result and the user's control responsibilities. Increment the account-scoped tour preference to v3 so existing users see the materially changed onboarding once.

Deployment plan:

1. Build the current `src` tree as `treasury-services:d77460e`.
2. Validate and deploy `infra/apps.bicep` with existing APIM, identity, networking and GSA allow-list parameters unchanged.
3. Verify the portal revision uses `d77460e`, live JavaScript contains the v3 nine-option tour, portal requests return 200, execution APIM remains private and portal AcrPull remains assigned.

No data refresh, resource deletion, RBAC change or database migration is required.

---

## 1. Project Overview

**Goal:** Deploy a functional proof of value for the agentic treasury platform into one Azure subscription. The PoV will demonstrate synthetic treasury ingestion, Bronze/Silver/Gold processing, grounded treasury agents, deterministic policy and approval controls, simulated RFQ/execution, reconciliation, monitoring, and audit evidence.

**Path:** New Project

**Safety boundary:** The PoV uses synthetic data and simulated TMS, bank, SWIFT, RFQ, and trade-repository endpoints. It will not connect to, instruct, or execute against a real financial institution.

### Approved deployment scope for this run

The user has approved creation of the following **eight empty resource groups only**:

1. `rg-treasury-data-pov-swc`
2. `rg-treasury-ai-pov-swc`
3. `rg-treasury-control-pov-swc`
4. `rg-treasury-integration-pov-swc`
5. `rg-treasury-security-pov-swc`
6. `rg-treasury-network-pov-swc`
7. `rg-treasury-governance-pov-swc`
8. `rg-treasury-observability-pov-swc`

No Fabric capacity, network, storage, AI, control, integration, governance, monitoring, role assignment, budget, lock, or other child resource is approved for this run. The remaining sections document the deferred target architecture and are not active deployment scope.

---

## 2. Confirmed Azure Context and Requirements

| Attribute | Value |
|-----------|-------|
| Classification | Proof of value / POC |
| Scale | Small: 60 synthetic entities, 40 fictional banks, 25 currencies |
| Budget | Balanced SKUs with private networking where practical |
| Azure account | `admin@mngenvmcap778902.onmicrosoft.com` |
| Tenant | `6babaf34-dfd2-4514-ab78-d55a01f08bdc` |
| Subscription | `ME-MngEnvMCAP778902-phwill-1` |
| Subscription ID | `374a14f9-ffda-4eb9-a628-8ae60a2de9d0` |
| Primary location | Sweden Central |
| Data | Repository synthetic data only |
| Availability | Sweden Central is the zone-resilient production primary (Section 6.6); Sweden South is the selected production DR target (Section 6.7). No regional failover or production RTO/RPO is claimed for the PoV. |

### Permissions and policy

- The selected account has **Owner** at subscription scope and **User Access Administrator** through the management group.
- Existing subscription policy assignments are Microsoft Defender/data-protection deployments only. No deny policy or allowed-region policy was found.
- The subscription currently contains only the managed-environment governance Log Analytics workspace and activity-log action group.
- Required resource providers will be registered during execution. `Microsoft.Quota`, `Microsoft.CognitiveServices`, `Microsoft.App`, and `Microsoft.Network` were registered during planning to verify capacity.

### Resolved blocker

The earlier Fabric API `401 UserNotLicensed` response was resolved by the user. The user then created Fabric capacity `fctreasurypovswc` (F2, Sweden Central, Fabric capacity ID `6cd78c58-bde0-4c24-a2a9-7aeeb98ea6e6`) in `rg-treasury-data-pov-swc`. The Fabric medallion structure is now deployed on that capacity (see Section 14). **No data has been moved yet**, by user direction.

---

## 3. Components Detected

| Component | Type | Technology | Path |
|-----------|------|------------|------|
| Treasury synthetic data generator | Data generator | Python | `scripts/generate_treasury_synthetic_data.py` |
| Regulatory classification generator | Data generator | Python | `scripts/generate_regulatory_classification.py` |
| Group and geographic datasets | Synthetic source data | CSV, JSON and Excel | `data/synthetic_treasury/` |
| Azure architecture specification | Design | Markdown | `docs/architecture/treasury-agent-azure-architecture.md` |
| Machine-readable architecture draft | Design | JSON | `.azure/infrastructure-plan.json` |
| Architecture diagrams | Design | SVG and Excalidraw | `docs/architecture/` |

No application source, `azure.yaml`, Bicep, Terraform, Dockerfiles, or deployed application currently exists.

---

## 4. Recipe Selection

**Selected for this run:** Standalone subscription-scoped Bicep

**Rationale:**

- The PoV is Azure-first and contains many related Azure services.
- Bicep supports modular subscription- and resource-group-scoped deployments.
- Direct Bicep provides the smallest auditable deployment for eight resource groups.
- The workspace is nonempty, so no `azd init -t` template command will be used.
- Azure Developer CLI and the `microsoft.foundry` extension are installed locally.

The confirmed subscription and Sweden Central location are explicit deployment parameters. No deployment may rely on an implicit CLI default.

---

## 5. Resource Group Design

All resource groups are deployed into the single confirmed subscription.

| Resource group | Responsibility |
|----------------|----------------|
| `rg-treasury-data-pov-swc` | Fabric capacity and data-platform integration resources |
| `rg-treasury-ai-pov-swc` | Foundry account/project, model deployments and AI Search |
| `rg-treasury-control-pov-swc` | Container Apps (including the workflow router), Service Bus and Azure SQL |
| `rg-treasury-integration-pov-swc` | Agent-tool and execution API Management gateways |
| `rg-treasury-security-pov-swc` | Key Vault, Container Registry and managed identities |
| `rg-treasury-network-pov-swc` | Hub/spoke networking, Firewall, WAF, private endpoints and DNS |
| `rg-treasury-governance-pov-swc` | Microsoft Purview |
| `rg-treasury-observability-pov-swc` | PoV Log Analytics, Application Insights, alerts and dashboards |

Resources will be tagged with `solution=treasury-agent`, `environment=pov`, `dataClassification=synthetic`, `owner=phwill`, and `managedBy=azd-bicep`.

---

## 6. Architecture and Service Mapping

### 6.1 Data and Microsoft Fabric

| Component | Azure service | PoV SKU/configuration |
|-----------|---------------|-----------------------|
| Fabric capacity | Microsoft Fabric capacity | F2 in Sweden Central; pausable when not in use; platform zone-redundant (OneLake ZRS, no configuration) |
| Bronze storage | Fabric Lakehouse | Regional/source-aligned raw files plus ingestion metadata |
| Silver storage | Fabric Lakehouse | Typed, deduplicated and enriched Delta tables |
| Gold analytics | Fabric Lakehouse `lh_treasury_gold` + Warehouse `wh_treasury_gold` | Spark-published curated liquidity, forecast, FX, counterparty, covenant, fee, guarantee and EMIR products; Warehouse exposes governed `treasury.*` T-SQL views |
| Ingestion | Fabric Data Factory | Pipelines for Europe, MEA and Asia synthetic source packages |
| Transformations | Fabric notebooks/Dataflow Gen2 | Bronze-to-Silver and Silver-to-Gold |
| Reporting | Fabric semantic model and Power BI | Liquidity, forecast accuracy and exception views |

Planned Fabric workspaces:

1. `Treasury-Bronze-PoV`
2. `Treasury-Silver-PoV`
3. `Treasury-Gold-PoV`
4. `Treasury-Governance-PoV`

The regional packages are the ingestion sources. `Group_Wide` is used for reconciliation only and is not loaded as another raw source, preventing double counting.

### 6.2 Agentic intelligence

| Component | Azure service | PoV SKU/configuration |
|-----------|---------------|-----------------------|
| Agent project | Microsoft Foundry | One S0 AIServices account and one project |
| Reasoning model (FX Hedging, Intercompany Funding) | Foundry model deployment | `gpt-6-sol` 2026-09-22, Data Zone Standard, initial 50 capacity units |
| Reasoning model (Cash Forecast, Regulatory Reporting, Supervisor, Covenant reasoning) | Foundry model deployment | `gpt-5.4-mini` 2026-03-17, Data Zone Standard, 100 capacity units |
| Document extraction (Covenant and Fee) | Foundry model deployment | `mistral-document-ai-2512` v1, Data Zone Standard, initial 10 capacity units |
| Embeddings | Foundry model deployment | `text-embedding-3-small`, Data Zone Standard, initial 10 capacity units |
| Policy retrieval | Azure AI Search | S1, one partition, **three replicas** (one per zone; required for zone spread and the read/write SLA) |
| Treasury agents | Foundry prompt agents | Forecast, funding, FX, covenant/fee, regulatory and supervisor |
| Agent runtime networking | Foundry Agent Service, **Standard setup with network injection** ([ADR 0008](../docs/decisions/0008-foundry-agent-network-injection.md)) | Runtime injected into `snet-foundry-agents` (10.41.6.0/24, delegated to `Microsoft.App/environments`; set at account creation). Project capability host `caphostproj` binds the connections below. Fallback `agentNetworkInjection=false` (client-side tools via the agent runner Container App) is a recorded deviation only. |
| Agent thread storage | Azure Cosmos DB for NoSQL | Provisioned, **zone-redundant**, continuous 7-day backup, Entra-only, no public access, private endpoint (`privatelink.documents.azure.com`); the service creates the `enterprise_memory` database |
| Agent file storage | Storage account | ZRS, no shared keys, blob private endpoint; the service creates per-project `*-azureml-agent` containers |

Agents remain stateless per invocation. Durable business state is stored in SQL, Fabric and immutable Storage. Agent identities cannot access the execution gateway.

### 6.3 Deterministic control plane

| Component | Azure service | PoV SKU/configuration |
|-----------|---------------|-----------------------|
| Runtime | Azure Container Apps | One VNet-integrated, **zone-redundant** consumption environment (/23 subnet; set at creation); critical apps run a minimum of 3 replicas |
| Treasurer portal | Container App (`treasury-portal`) | Custom web front end built from the 8 wireframes. Presentation only: no approval state. Calls the Control API through the internal APIM gateway with the user's Entra token. Embeds Power BI (user-owns-data) for analytics. Minimum 3 replicas. Rayfin / Fabric Apps deferred while in preview ([ADR 0007](../docs/decisions/0007-treasurer-portal-front-end.md)). |
| Control API | Container App (`control-api`) | Proposal and status API; the only path for approve or reject. Applies the approval matrix and segregation of duties, binds the approval to the request, quote, expiry and policy version, writes the SQL ledger and immutable evidence, then publishes to Service Bus. |
| Policy engine | Container App | Deterministic limits, thresholds and segregation-of-duties checks |
| RFQ/execution simulator | Container App | Synthetic multi-bank quotes and synthetic fills only |
| Reconciliation worker | Container App | Confirmation, partial-fill and break simulation |
| Regulatory validator | Container App | Runs `src/control-plane/policy/regulatory-checks.json`: EMIR scope and entity-LEI checks, REFIT completeness, bank-report reconciliation, IFRS 9 designation-before-execution, arm's-length pricing, MAR routing and AI provenance (ADR 0005) |
| Durable workflow | Container App `ca-treasury-workflow-router` | Stateless, keyless queue router (approval → pre-execution check → execution; scheduled reconciliation re-checks) on the zone-redundant Container Apps environment with ≥ 2 replicas. State lives in the SQL ledger and Service Bus. It replaced Logic Apps Standard on 2026-10-08, because the Logic Apps host needs shared-key storage and the tenant enforces `allowSharedKeyAccess=false` |
| Messaging | Service Bus Premium | One messaging unit (zone-redundant by default); queues/topics with dead-letter handling |
| Workflow ledger | Azure SQL Database | General Purpose serverless, **zone-redundant** (`zoneRedundant: true`) with zone-redundant backup storage; Entra-only authentication. If `what-if` rejects zone redundancy for serverless, fall back to provisioned General Purpose 2 vCore. Auto-pause still applies. |

The SQL server will not contain `administratorLogin` or a SQL administrator password. Managed identities and Entra-only authentication are mandatory.

### 6.4 Integration and execution boundary

| Component | Azure service | PoV SKU/configuration |
|-----------|---------------|-----------------------|
| Agent/control API gateway | API Management | Standard v2, one unit, **zone-redundant (creation-time only)** |
| Isolated execution API gateway | API Management | Standard v2, one unit, **zone-redundant (creation-time only)** |
| External integrations | Simulated APIs | No real TMS, bank, SWIFT or repository endpoint |

The execution APIM allows the execution adapter to submit instructions and the reconciliation identity to read confirmations. Foundry agent identities have neither role.

### 6.5 Security, networking and governance

| Component | Azure service | PoV SKU/configuration |
|-----------|---------------|-----------------------|
| Network topology | Virtual Network | One hub and one treasury spoke |
| Egress control | Azure Firewall | **Not deployed in the PoV.** The production design uses Firewall Standard across zones 1, 2 and 3. The PoV template's optional `deployFirewall=true` provisions Basic, not the production firewall. |
| Portal ingress | Application Gateway | Production: WAF_v2 across zones 1, 2 and 3, autoscale minimum 2 instances, zone-redundant public IP. **PoV: not deployable** (public IPs are blocked); the portal is exposed through Container Apps ingress or APIM instead (see 6.5.1). |
| Storage | Storage accounts | ZRS for runtime/staging; **GZRS** with version-level immutability for the audit/evidence archive (retention = later of BFL 7 years and EMIR 5 years after termination; secondary in Sweden South) |
| Private connectivity | Private Endpoints/Private DNS | SQL, Storage, Key Vault, Service Bus, Search, Cosmos DB, ACR, Foundry and Azure Monitor (AMPLS) where supported (20 private DNS zones). Every deployed data-plane resource has public network access disabled. |
| Secrets/certificates | Key Vault | Standard; RBAC authorization; purge protection; zone-redundant and paired-region replicated by the platform |
| Images | Container Registry | Premium with a private endpoint and public network access disabled; admin user and anonymous pull disabled; pulls use AcrPull on managed identities. Images are pushed from inside the network. `registryAllowedIpRanges` (default empty) may temporarily allow an operator IP for pushes; any use is recorded in 6.5.1 |
| Workload identities | User-assigned managed identities | Separate identities by role |
| Governance | Microsoft Purview | One account; synthetic classifications and lineage |
| Monitoring | Log Analytics/Application Insights | Pay-as-you-go. Azure Monitor Private Link Scope `ampls-treasury-pov-swc` with a private endpoint in the spoke: ingestion private only, queries private only over the corporate network, local (key) auth disabled. Resource logs from diagnostic settings use the Azure backbone. |
| Security operations | Existing managed-environment workspace plus alerts | No duplicate Sentinel commitment tier |

Fabric is SaaS and does not sit inside the solution VNet. In production the treasury workspace uses workspace-level inbound private link with public internet access blocked, reached over the corporate network, and managed private endpoints for outbound access to Azure data stores. Access is also controlled with Entra, Fabric workspace roles, tenant settings and sensitivity labels.

#### 6.5.1 PoV deviations from the production architecture

The [production architecture](../docs/architecture/treasury-agent-azure-architecture.md) is a target, not a description of the Bicep defaults. The checked-in templates provision the PoV and implement some production-shaped controls; see [infrastructure scope](../infra/README.md). Historical rollout details below describe the dates and configurations recorded, not the present inventory. Key reasons for the PoV differences include:

- **Subscription constraint.** The PoV subscription blocks public IP creation (`Microsoft.Network/AllowBringYourOwnPublicIpAddress` is not registered).
- **Demo budget.** The PoV subscription has a fixed budget, so cost-heavy redundancy is reduced through deployment parameters. The Bicep is unchanged.

These production controls are designed but not deployed, or deployed at reduced scale, in the PoV:

| Production control | Why production needs it | PoV substitute | Residual PoV gap |
|---|---|---|---|
| Azure Firewall Standard in the hub (zones 1/2/3), default route from the Container Apps subnets | FQDN egress allow-list, which contains a compromised or prompt-injected workload; fixed egress IPs for bank and SWIFT allow-listing; egress logs as NIS2/DORA evidence | Private endpoints for all data services, NSGs, per-workload managed identities, and the two APIM boundaries (agents cannot reach the execution APIM) | Egress to the internet is not FQDN-filtered or logged; there are no fixed egress IPs. Acceptable only because the PoV uses synthetic data and simulated counterparties. |
| Application Gateway WAF_v2 (zones 1/2/3) for the Treasurer portal (`treasury-portal` Container App, ADR 0007) | OWASP WAF, TLS termination and a private corporate entry point | Container Apps internal ingress with Entra ID authentication, reached over private connectivity | No WAF in front of the portal |
| AI Search S1 with **3 replicas** | Governed policy retrieval with a production read/write SLA | The PoV removed Search and the Cosmos-backed capability-host resources. The runner uses allowlisted Gold and policy tools through the Control API. | The production document-retrieval path is not demonstrated. Search is not the authority for proposal approval. |
| Container Apps environment in **Sweden Central**, zone-redundant, in the spoke's `snet-container-apps`. *Reason: regional capacity.* | Keeps all compute in the primary region next to its data, APIM and Foundry, under one regional and residency boundary | Zone-redundant, internal, VNet-integrated environment `cae-treasury-pov-noe` in **Norway East** (`containerAppsLocation=norwayeast` in `infra/foundation.bicep` and `infra/data-services.bicep`; default `swedencentral`). It runs in its own VNet, `vnet-treasury-aca-pov-noe` (10.42.0.0/23), peered directly to the hub and the spoke, with links to all the private DNS zones. Sweden Central rejected 9 creates, zonal and non-zonal, with `AKSCapacityHeavyUsage` (support ticket 2610060040001075). Customers can't reserve capacity. | Calls from the apps to Sweden Central services cross regions over the peering, adding about 10 ms. Norway is in the EEA but not the EU, so container compute is outside the EU boundary; the stored data, models and Fabric stay in Sweden Central. Foundry and Purview can't move: the embedding and document-AI models are Global-only in Norway East, and Purview isn't available there. To return to production, redeploy with `containerAppsLocation=swedencentral` when capacity allows. The environment is created once, so its apps must be redeployed. |

| Private operator access to Log Analytics and Application Insights queries (AMPLS query mode PrivateOnly, public query disabled) | Telemetry can contain operational detail about payments and controls; production operators query over ExpressRoute/VPN | Ingestion is private only through AMPLS; queries stay public but require Entra ID, and local auth is disabled (`monitorPublicQuery=true` in `infra/foundation.bicep`, default `false`) | Queries are reachable from the internet with an Entra token. The PoV has no ExpressRoute, VPN or Bastion because public IPs are blocked. |
| Fabric workspace inbound private link with public internet access blocked | Keeps the treasury Lakehouse and semantic model off the internet | Entra ID sign-in, workspace roles and tenant settings; synthetic data only | The Fabric workspace is reachable from the internet with Entra ID. Blocking public access would lock out operators, because the PoV has no private network path. |
| Fabric Real-Time Intelligence hot path (Eventstream → Eventhouse → Activator) for intraday balances, FX quotes and feed freshness; live re-check at dequeue (architecture section 4.4, ADR 0010) | Intraday decisions need data that is seconds old; the batch medallion takes minutes | Not deployed. A daily batch (`land_daily_batch.py`) flows Bronze → Silver → Gold in about 30 minutes. `PX-GOLD-01` blocks execution if required Gold reference data is unavailable. | No intraday feed or live quote/balance check at dequeue; age alone does not block the PoV. The Bronze upload Activator triggers the batch pipeline, not freshness alerts. |
| Agent APIM `apim-treasury-agent-dev-pov-swc` reachable only through its private endpoint (`agentApimPublicNetworkAccess=Disabled`) and fronted by Application Gateway WAF | Treasury API and portal are not on the internet | Developer APIM uses External VNet mode with `agentApimPublicNetworkAccess=Enabled` and `agentApimIpFilterEnabled=false`. Global Secure Access egress addresses rotate, so only the static `/portal` files are public. `/treasury` requires Entra JWT validation and rate limiting, and the control API re-checks app roles. | No WAF or network restriction protects the static SPA files. They contain no secrets or treasury data. Every data request requires a valid token, and agents still cannot reach the Internal execution APIM. |
| Execution APIM private from creation | Agents and the internet can never reach the money-movement boundary | Standard v2 can't disable public access at creation, so `apps.bicep` runs twice: first with `executionApimPublicNetworkAccess=Enabled` (with a private-range-only `ip-filter`), then `Disabled` once the private endpoint exists. Production does the same two passes. | Between the two passes, the gateway answers only private source IPs and requires the `Treasury.Execute` role. |
| Both APIM instances at **2 units**, zone-redundant Standard v2 | Survives a zone loss with capacity headroom | The PoV uses separate Developer gateways: External VNet mode for agents and the portal, Internal for execution. | Developer has no production SLA or zone redundancy. |
| Eight application roles at **3 minimum replicas**, a 36-hour Gold freshness check and a distinct approver | Zone-spread replicas; stale positions block proposals; segregation of duties | The PoV has nine apps including the simulator, with `minReplicas=1`, `maxDataAgeHours=0`, `requireDistinctApprover=false` and `treasuryProfile=pov`. | An individual app cannot spread one replica across zones. The demo has no data-age gate or distinct-approver requirement; it still enforces role permissions and records who approved. |
| Real TMS / bank connectivity behind the execution APIM (SWIFT, bank APIs, TMS) | Approved instructions reach a real settlement system with real confirmations | `ca-treasury-bank-simulator` (VNet-only ingress) is the execution APIM backend. It accepts each instruction once per `Idempotency-Key`, confirms after `CONFIRM_DELAY_SECONDS`, fills FX forwards of SEK 50m or more only 80% and rolls value dates past holidays, so reconciliation has real breaks to find. State is in the runtime storage container `bank-simulator`. | No money moves and no external connectivity is tested. The adapter, gateway policy, idempotency and reconciliation contract are the production ones; only the APIM backend URL changes. |
| ~~Logic Apps Standard on a zone-redundant WS1 plan~~ **Retired 2026-10-08.** *Reason: the tenant's governance process enforces `allowSharedKeyAccess=false` on storage accounts (outside Azure Policy), and the Logic Apps Standard host cannot start without shared-key host storage, so zip deploy returned 504 and the runtime APIs timed out.* | Durable, keyless orchestration | Replaced by `ca-treasury-workflow-router` (`apps.bicep`, `SERVICE=workflow_router`), which is used in production as well. It runs on the workflow managed identity, with Service Bus peek-lock, dead-lettering for malformed messages, deterministic `MessageId`s with duplicate detection, and `scheduled_enqueue_time` instead of the Logic Apps "Wait". The Logic App, its WS1 plan, the runtime storage account and its four private endpoints were deleted. `snet-logic-apps` is kept but unused. | No visual run history in a designer. Each hand-off is logged to Application Insights instead, and the authoritative state is in the SQL ledger and WORM evidence. |
| SQL workflow ledger on provisioned Business Critical compute, with transient-error retry (backoff up to 90 s) in the services and a "reconnecting" state in the portal (architecture section 12). *Reason: demo budget.* | The ledger serves every approval and portal read, so it must never be unavailable because it is idle | General Purpose serverless `GP_S_Gen5_2`, auto-pause after 60 minutes, min 0.5 vCore. The services open one connection per request and do not retry. | The first request after an idle hour fails while the database resumes (about 1 minute), with `40613 Database ... is not currently available`. Seen 2026-10-08 13:36Z: the portal showed errors, then recovered on its own with no data loss. Refresh after a minute, or warm the ledger before a demo. Retry is designed but not built in the PoV. |
| Signed, immutable policy bundles and agent catalogue, dual-approved by Treasury Risk/Compliance and Engineering; dedicated policy evaluator; image signature admission; SQL-enforced state transitions (architecture section 6.1) | A compromised image, unauthorised rule change or bypassed application check must not expand an agent's authority or put an unchecked proposal into approval | Rules, catalogue and evaluator are version-controlled and tested but built into the shared application image. Git review is the change control; there is no independent signed bundle or runtime signature admission. | Someone able to replace the deployed image could change both the rules and the code that enforces them. Acceptable only for a synthetic PoV with simulated execution. Production publishes signed policy bundles to immutable private Storage, deploys signed images by digest and requires dual ownership. |
| Images built by agents inside the network | No public path into the registry | `registryAllowTrustedTasks=true` on `infra/data-services.bicep` (default `false`): the ACR task `build-treasury-services` uses a system-assigned identity with AcrPush and the trusted-tasks bypass. The registry still has public access disabled. | ACR Tasks run on Microsoft-hosted agents. |

The hub subnets, route table and `snet-appgw` are reusable. Production still requires the Standard firewall, WAF and other hardening specified in the architecture.

### 6.6 Reliability: zone redundancy in Sweden Central

Design goal: **losing any one of the three Sweden Central availability zones causes no data loss and no manual failover.** At most, in-flight requests are retried. Settings marked "creation-time" cannot be changed later without recreating the resource, so they must be in the Bicep before first deployment.

| Component | Zone-redundant setting | Creation-time? | Zone-loss behaviour |
|-----------|------------------------|:--------------:|---------------------|
| Fabric F2 / OneLake | Platform-managed; OneLake is ZRS | n/a | Self-heals; running Spark jobs or Warehouse queries on the lost zone fail and are resubmitted by pipeline retry |
| Foundry models | Data Zone Standard (EU routing) | n/a | Requests route to healthy EU capacity |
| Foundry Agent Service runtime | Network-injected into `snet-foundry-agents` (platform-managed, zone-spread Container Apps infrastructure) | **Yes** (injection) | Agent runs on the lost zone fail and are retried by the Supervisor and workflow router cycle |
| Cosmos DB (agent threads) | `isZoneRedundant: true` | **Yes** | Automatic; no data loss |
| AI Search | S1 × 3 replicas (PoV runs 1 for budget, see 6.5.1) | No (replica count) | Two replicas keep serving queries and indexing |
| Container Apps | Zone-redundant VNet-integrated environment; min 3 replicas | **Yes** | Replicas in healthy zones serve traffic; the platform reschedules lost replicas |
| Workflow router (Container App) | Zone-redundant Container Apps environment, ≥ 2 replicas | **Yes** | Stateless; unsettled Service Bus messages are redelivered to surviving replicas, and state lives in zone-redundant SQL |
| Service Bus Premium | Zone-redundant by default | n/a | Messages and DLQ preserved; clients reconnect |
| Azure SQL | General Purpose zone-redundant + ZRS backups | No (online change) | Automatic failover inside the region; connection retry needed |
| API Management × 2 | Standard v2 zone-redundant | **Yes** | Gateway compute in the surviving zone keeps serving (99.95% SLA) |
| Application Gateway WAF_v2 | Zones 1/2/3, minimum 2 instances | **Yes** | Instances in healthy zones serve; autoscale backfills |
| Azure Firewall (Premium in production; not deployed in the PoV, see 6.5.1) | Zones 1/2/3 | **Yes** | Egress continues through healthy zones |
| Public IPs | Standard, zone-redundant | **Yes** | Unaffected |
| Storage | ZRS (runtime); GZRS + immutability (audit evidence) | Changeable via conversion | No data loss; GZRS adds a paired-region copy |
| Key Vault | Platform zone-redundant | n/a | Read/write continues |
| Container Registry | Zone-redundant by default | n/a | Image pulls continue |
| Purview / Log Analytics / App Insights | Platform-managed | n/a | Governance and telemetry may lag briefly; no execution dependency |

**Fail-closed rule:** if the policy engine, SQL ledger, execution APIM or approval workflow is unavailable, no proposal can be approved or executed. Agents may keep producing proposals, which queue in Service Bus until the control plane recovers. Zone redundancy removes the most likely cause of such a stop.

### 6.7 Production regional DR: Sweden South

Sweden South is the selected recovery target for Sweden Central, not just the location of a paired storage copy. This is a **production reference design, not deployed**. The PoV remains unchanged: its Norway East Container Apps are a capacity workaround, not a standby.

The [production recovery design](../docs/architecture/treasury-agent-azure-architecture.md#sweden-south-regional-recovery) uses warm standby for approved data, pilot-light compute and fail-closed execution. The following gates apply before production use:

- Confirm restricted-region access, available SKUs and quota for the production subscription. Verify SQL failover, Service Bus **message** replication, ACR image pulls, and independently readable immutable evidence and reconstruction inputs.
- Prove private WAN, DNS, ingress, egress, certificates and identity paths without Sweden Central. Standard v2 APIM is not listed in Sweden South; approve and test a supported equivalent that preserves both trust boundaries. Confirm Container Apps, Foundry and Search support before sizing the pilot light.
- Do not assume Fabric capacity or automatic OneLake recovery in Sweden South. Exercise rebuild from independent source data and definitions in a supported, approved location. Validate the degraded mode as well.
- Price the complete design and demonstrate the **4 hours RTO / 1 hour RPO** objectives for priority control workflows. Analytics is separately measured, and the [cost forecast](../docs/production/production-cost-forecast.md) is only a partial allowance.

**Failover exercise (once provisioned):**

1. Declare the incident, stop approvals and release, and verify the former writer cannot send instructions.
2. Promote SQL and Service Bus, confirm recovery points and access to immutable evidence, and restore private control services from approved configuration and signed images.
3. Reconcile SQL, queued and dead-lettered messages, and all in-flight instructions against the TMS and banks. Hold ambiguous outcomes for manual resolution; do not replay them automatically.
4. Verify private routing and access before cutover. Keep analytics unavailable or clearly labelled as stale until rebuilt and reconciled; do not use stale data for approval or release.
5. Reopen approvals and enable a single release writer only after Treasury sign-off and successful normal policy, freshness and pre-execution checks. Repeat the fencing and reconciliation controls on failback.

---

## 7. Provisioning Limit Checklist

### Verified subscription and regional capacity

| Resource type | Planned | Current in Sweden Central | Verified limit/availability | Result/source |
|---------------|--------:|--------------------------:|-----------------------------|---------------|
| Resource groups | 8 | 2 subscription-wide | 980 per subscription | Pass; official ARM limits |
| Virtual networks | 2 | 0 | 1,000 | Pass; `az network list-usages` |
| Standard public IPv4 addresses | 2 | 0 | 1,000 | Pass; `az network list-usages` |
| Fabric capacities F2 | 1 | 0 | F2 SKU returned for Sweden Central | Capacity SKU available; Fabric user license blocked |
| Foundry AIServices accounts | 1 | 0 | 30 S0 accounts | Pass; Cognitive Services regional usage |
| `gpt-6-sol` Data Zone Standard | 50 capacity units | 0 | 333 available units | Pass; Cognitive Services regional usage |
| `gpt-5.4-mini` Data Zone Standard | 100 capacity units | 0 | 1,000 available units | Pass; Cognitive Services regional usage |
| `mistral-document-ai-2512` Data Zone Standard | 10 capacity units | 0 | 40 available units | Pass; Cognitive Services regional usage (AIServices) |
| `text-embedding-3-small` Data Zone Standard | 10 capacity units | 0 | 1,000 available units | Pass; Cognitive Services regional usage |
| Container Apps managed environments | 1 | 0 | Subscription-specific quota; quota API returned no numeric limit | One environment is the minimum deployment; recheck in portal/what-if before provision |
| Container Apps | 5 | 0 | Managed-environment service limit applies | Low PoV count; pass subject to environment creation |
| Storage accounts | 4 | 0 | 250 default per region | Pass; official Storage limits |
| API Management services | 2 | 0 | Standard v2 is available in Sweden Central | Pass; official regional availability; provision serially |
| Service Bus Premium namespaces | 1 | 0 | 100 namespaces per subscription | Pass; official Service Bus limits |
| Azure SQL logical servers | 1 | 0 | 250 logical servers per subscription/region | Pass; official SQL limits |
| Azure AI Search services | 1 | 0 | 16 services per subscription/region by default | Pass; official Search limits |
| App Service plans | 0 (the Logic Apps WS1 plan was retired on 2026-10-08) | 0 | 100 paid plans per resource group | Pass; official App Service limits |
| Key Vaults | 1 | 0 | Within subscription service limits | Pass |
| Container registries | 1 | 0 | Within subscription service limits | Pass |
| Purview accounts | 1 | 0 | One planned | Pass subject to provider registration |
| Application Gateway WAF | 1 | 0 | Within network regional quota | Pass |
| Azure Firewall | 1 | 0 | Within network regional quota | Pass |
| Private endpoints | Approximately 10 | 0 | Within VNet/private-endpoint limits | Pass |

**Capacity status:** Azure resource capacity is suitable for the PoV. The only confirmed blocker is the selected account’s missing Fabric/Power BI license. Container Apps exposes a subscription-specific environment quota through the portal rather than a numeric value in the quota CLI; this will be checked again during validation before resource creation.

---

## 8. Files and Application Assets to Generate After Approval

| File/path | Purpose |
|-----------|---------|
| `infra/resource-groups.bicep` | Approved subscription-level resource-group deployment |
| `infra/modules/*.bicep` | Network, security, data, AI, control, integration, governance and monitoring modules |
| `infra/main.parameters.json` | PoV-safe parameter defaults without secrets |
| `src/control-api/` | Proposal, approval and status API |
| `src/policy-engine/` | Deterministic policy and limit service |
| `src/execution-simulator/` | Synthetic RFQ, execution and confirmation service |
| `src/reconciliation-worker/` | Synthetic reconciliation and break processing |
| `src/regulatory-validator/` | EMIR draft validation service |
| `src/*/Dockerfile` | Container images |
| `fabric/notebooks/` | Bronze ingest, Silver transform/quarantine, Gold products and Governance reconciliation notebooks (generated) |
| `fabric/pipelines/` | Layer pipelines and the end-to-end orchestrator (generated) |
| `fabric/sql/` | Warehouse `treasury.*` views, applied after the first load |
| `scripts/deploy_fabric_medallion.py` | Idempotent Fabric deployer and verifier (generated) |
| `foundry/agents/` | Six versioned prompt-agent definitions and tool contracts |
| `api/` | OpenAPI specifications and APIM policies |
| `tests/` | Unit, contract, security and end-to-end synthetic journey tests |

No secrets, access tokens or live financial endpoints will be committed.

---

## 9. Execution Sequence

1. Build and lint `infra/resource-groups.bicep`.
2. Run a subscription-scoped Azure `what-if`.
3. Validate that the change set contains exactly the eight approved resource groups and no deletes.
4. Deploy the eight resource groups.
5. Verify each group exists in Sweden Central and contains zero resources.

The following original target-platform sequence is deferred and not approved for this run:

1. Register the remaining required Azure resource providers.
2. Create and configure the full deployment environment.
3. Generate modular workload Bicep and run subscription/resource-group `what-if`. **Foundation layer written and what-if passed (2026-10-05):** `infra/foundation.bicep` with `infra/modules/{observability,network,identities,keyvault}.bicep`.
4. Deploy network, observability, identities and Key Vault.
5. Deploy Storage, SQL, Service Bus, the Container Apps environment and Registry. Omit Search and optional Foundry capability-host dependencies in the PoV.
6. Deploy Foundry account/project and the four quota-verified Data Zone model deployments (`gpt-6-sol`, `gpt-5.4-mini`, `mistral-document-ai-2512`, `text-embedding-3-small`; see ADR 0006).
7. Build, test and push the PoV container images.
8. Deploy Container Apps and the two APIM boundaries. **Task 5 written (execution lane):** `apps.bicep` adds `regulatory-validator`, `execution-adapter`, `reconciliation` and `bank-simulator` and points the execution APIM at the simulator; `apps.bicep` also hosts `ca-treasury-workflow-router`, which routes approval → pre-execution check → execution and schedules reconciliation re-checks. It replaced the original Logic Apps workflows on 2026-10-08 (see 6.5.1 and ADR 0009). The SQL migration `002_execution.sql` adds the validation, execution and reconciliation tables.
9. Configure synthetic agent tools, policy rules, approvals, RFQ simulation and reconciliation.
10. Deploy the Fabric F2 capacity.
11. **Done:** create Fabric workspaces and medallion items (`scripts/deploy_fabric_medallion.py`), land regional synthetic data, run `pl_treasury_medallion_orchestrator`, apply `fabric/sql/wh_treasury_gold_views.sql` (`scripts/apply_gold_warehouse_views.py`), and publish the semantic model and report (`scripts/deploy_fabric_semantic_layer.py`).
12. Deploy Purview classifications/lineage and monitoring alerts.
13. Run functional and security validation.

---

## 10. Functional Verification

The PoV is complete only when these synthetic journeys pass:

1. Regional files land in Bronze with source and ingestion metadata.
2. Silver rejects/quarantines the duplicate payable and flags the missing bank feed.
3. Gold produces a group liquidity view without double-counting `Group_Wide`.
4. Forecast results compare legacy and ensemble accuracy.
5. The funding agent creates a typed proposal but cannot approve or execute it.
6. The FX agent reads allowlisted evidence and policy through the Control API and submits a typed proposal.
7. The deterministic policy service independently recalculates limits.
8. Above-threshold simulated trades require the configured human approval.
9. The execution simulator binds the approved quote and returns a synthetic confirmation.
10. Reconciliation records the final state and immutable evidence.
11. Agent identities cannot call the execution APIM.
12. Public network access is disabled or explicitly documented where the PoV service does not support the intended private pattern.

Fabric-dependent tests require an authorised account and an active F2 capacity. The historical licensing blocker was resolved; the [deployment proof](#14-deployment-proof) records completed synthetic journeys. For checks without Azure access, use the [offline quick start](../docs/getting-started.md#validate-offline).

### End-to-end test runbook

> **Step 0, always: resume the Fabric F2 capacity `fctreasurypovswc` first.** It auto-pauses at 18:00 UK. While it is paused, Gold queries fail and the pre-execution validator fails closed (`PX-GOLD-01` Block), and any Bronze trigger that fires does not run.
>
> `az resource invoke-action --action resume --ids /subscriptions/374a14f9-ffda-4eb9-a628-8ae60a2de9d0/resourceGroups/rg-treasury-data-pov-swc/providers/Microsoft.Fabric/capacities/fctreasurypovswc`
>
> Confirm `properties.state` is `Active` before continuing.

1. Resume F2 (above). After notebook or pipeline changes, run `python scripts\refresh_gold.py --redeploy` first.
2. Land today's batch: `python scripts\land_daily_batch.py` (about 30 minutes; `--dry-run` previews it). It generates the synthetic data for the new as-of date (weekends roll back to Friday) into `data/daily_batches/{as_of}/` (git-ignored). It then degrades the data into raw regional extracts and uploads them to Bronze `Files/landing/{region}/{as_of}/` along with that batch's Group_Wide control files. Bronze → Silver (DQ and quarantine) → reconciliation gate → Gold then run through the Activator, or are joined or started by `refresh_gold.py`. Gold's `as_of_date` moves to the new date. Every planted scenario recurs for that date: missing feeds, duplicate payable, approvals, covenant breach, fee exception and expiring guarantee.
3. Check that all nine Service Bus queues, including `agent-run-requests` and `agent-run-results`, show zero dead-lettered messages.
4. Run the Funding or FX agent from the portal. For a human approval demo, select an eligible proposal above the delegated limit; an in-limit proposal may already be auto-approved.
5. Check that an account without the Treasurer role cannot approve, then approve with an authorised Treasurer. The PoV does not require the approver to differ from the requester.
6. Trace validator → execution adapter → bank simulator → reconciliation, and check the portal's Governance → Executions & reconciliation page.
7. For an eligible reconciled simulated FX forward fill, inspect Regulatory Reporting → EMIR T+1 preparation and its **NOT FOR FILING** XML. No trade repository is called.
8. Afterwards, ask the operator whether to pause F2 again if no further demos are planned that day.

---

## 11. Cost and Operational Controls

- Fabric F2 will be pausable and should be suspended outside demonstrations.
- Gold refresh is event-driven. The Bronze landing Activator starts one full orchestrator run (about 30 minutes on F2) per upload. With a few test uploads a week, the cost is negligible, and the flat F2 hourly charge is unchanged. Activator itself consumes a little CU only while F2 is Active. Events while F2 is paused are dropped, and `scripts/refresh_gold.py --resume` is the catch-up path, so no idle schedule is needed.
- Container Apps use consumption compute and may scale to zero where safe.
- SQL uses serverless compute with auto-pause for the PoV.
- Azure Firewall, Application Gateway, two APIM Standard v2 services, Service Bus Premium and Purview incur continuing cost while deployed.
- Zone redundancy adds cost in four places: AI Search goes from 1 to 3 replicas (about 3× Search cost), Container Apps critical apps (including the workflow router) keep at least 3 replicas (no scale-to-zero for those apps), and Application Gateway keeps at least 2 instances. ZRS storage carries a small premium over LRS. Zone redundancy for APIM Standard v2, Service Bus Premium, Key Vault, ACR and Fabric carries no extra SKU charge.
- Sweden South is the production DR target (Section 6.7), not deployed in the PoV. The complete secondary cost is not included in the primary-region estimate.
- A budget and cost alert will be created before or with the workload resources.
- Teardown is not automatic. Any later deletion requires explicit user confirmation.

---

## 12. Execution Checklist

### Phase 1: Planning

- [x] Analyze workspace
- [x] Confirm account, tenant, subscription and region
- [x] Confirm classification, scale and budget posture
- [x] Check permissions and policy assignments
- [x] Prepare resource inventory
- [x] Check quotas and regional SKU availability
- [x] Select AZD with Bicep
- [x] Plan architecture
- [x] User approved resource-group-only scope

### Phase 2: Preparation

- [x] Generate the resource-group-only Bicep artifact
- [x] Run Bicep lint/build and subscription deployment what-if
- [x] Set plan status to `Ready for Validation`

### Phase 3: Validation

- [x] Invoke `azure-validate`
- [x] All validation checks pass
  - [x] Core validation: Azure CLI, authentication, Bicep build, subscription validation and what-if
  - [x] Bicep lint
  - [x] Azure Policy validation
  - [x] PoV cost optimisation: core validation (CLI, authentication, Bicep build, subscription validation and what-if)
  - [x] PoV cost optimisation: Bicep lint
  - [x] PoV cost optimisation: Azure Policy validation
  - [x] Developer APIM recovery: core validation (CLI, authentication, Bicep build, subscription validation and what-if)
  - [x] Developer APIM recovery: Bicep lint
  - [x] Developer APIM recovery: Azure Policy validation
- [x] Record validation evidence
- [x] Set plan status to `Validated`
- [x] Agent APIM IP restriction validation (2026-10-13)
  - [x] 1. Core validation: authenticate, compile `infra/apps.bicep`, validate the deployment and preview the policy update
  - [x] 2. Bicep lint
  - [x] 3. Azure Policy validation
  - [x] Record validation evidence
- [x] Temporary GSA allow-list validation (2026-10-13)
  - [x] 1. Core validation: validate and preview the five-address Agent APIM policy
  - [x] 2. Bicep lint
  - [x] 3. Azure Policy validation
  - [x] Record validation evidence
- [x] Guided walkthrough image validation (2026-10-13)
  - [x] 1. Core validation: validate and preview `imageTag=a923384` with the deployed GSA allow-list retained
  - [x] 2. Bicep lint
  - [x] 3. Azure Policy validation
  - [x] Build and static RBAC verification
  - [x] Record validation evidence
- [x] Task 5 (execution lane) validation, 2026-10-08: all validation checks pass
  - [x] 1. Core Validation (CLI, auth, build, validate, what-if) for `infra/data-services.bicep`, `infra/apps.bicep` and `infra/workflows.bicep`
  - [x] 2. Linting
  - [x] 3. Azure Policy Validation
- [x] Per-request agent cost observability validation, 2026-10-16
  - [x] 1. Core validation: Azure CLI authentication, `infra/apps.bicep` build, subscription validation and what-if
  - [x] 2. Bicep lint
  - [x] 3. Repository tests and Python compilation
  - [x] 4. Azure Policy validation
  - [x] 5. Static RBAC review
  - [x] 6. Record validation evidence
- [x] Portal allow-list reapplication validation, 2026-10-19
  - [x] 1. Core validation: Azure CLI authentication, Bicep build, subscription validation and what-if
  - [x] 2. Confirm the five-address allow-list is retained with no resource creation or deletion
  - [x] 3. Bicep lint
  - [x] 4. Azure Policy and static RBAC review
  - [x] 5. Record validation evidence
- [x] Shared-browser egress allow-list validation, 2026-10-19
  - [x] 1. Core validation: Azure CLI authentication, Bicep build, subscription validation and what-if
  - [x] 2. Confirm `20.236.11.42` is appended with no resource creation or deletion
  - [x] 3. Azure Policy and static RBAC review
  - [x] 4. Record validation evidence
- [x] Shared-browser egress range validation, 2026-10-19
  - [x] 1. Core validation: Bicep build/lint, subscription validation and what-if
  - [x] 2. Confirm `20.236.10.0`–`20.236.11.255` is added with no resource creation or deletion
  - [x] 3. Azure Policy and static RBAC review
  - [x] 4. Record validation evidence
- [x] Advanced Analytics portal validation, 2026-10-20
  - [x] 1. Portal tests and JavaScript syntax check
  - [x] 2. Bicep build/lint, subscription validation and what-if
  - [x] 3. Azure Policy and static RBAC review
  - [x] 4. Record validation evidence
- [x] Agent rate-limit handling validation, 2026-10-20
  - [x] 1. Treasury service tests, Python compilation and JavaScript syntax check
  - [x] 2. Bicep build/lint, subscription validation and what-if
  - [x] 3. Azure Policy and static RBAC review
  - [x] 4. Record validation evidence
- [x] AI capacity hardening validation, 2026-10-20
  - [x] 1. Core Validation (CLI, auth, build, validate, what-if) for `infra/ai-services.bicep`,
    `infra/data-services.bicep` and `infra/apps.bicep`
  - [x] 2. Bicep linting
  - [x] 3. Azure Policy validation
  - [x] 4. Repository tests, source compilation and generated architecture consistency
  - [x] 5. Static least-privilege RBAC review for the two new queues
  - [x] 6. Record validation evidence

### Phase 4: Deployment

- [x] Invoke `azure-deploy`
- [x] Deploy the approved eight empty resource groups
- [x] Verify all eight groups, locations, tags and zero child resources
- [ ] Deploy/test application services and synthetic journeys (deferred; not approved in this run)
- [x] Configure Fabric medallion structure on `fctreasurypovswc` (4 workspaces, 4 lakehouses, 1 warehouse, 4 notebooks, 4 pipelines)
- [x] Land synthetic data and run the medallion pipelines (2026-10-05; 25/25 reconciliation passed)
- [x] Record deployment result and blocked/deferred items
- [x] Set plan status to `Deployed` after the agreed resource-group-only scope was verified
- [x] AI capacity hardening deployment, 2026-10-20
  - [x] Build immutable image `treasury-services:110f03c`
  - [x] Deploy `gpt-5.4-mini` at 100K TPM
  - [x] Deploy the two private agent-run queues and queue-scoped RBAC
  - [x] Deploy all nine Container Apps on image `110f03c`
  - [x] Verify Container App health, portal availability, API authentication and empty dead-letter queues
  - [x] Record deployment and live RBAC evidence

---

## 13. Validation Proof

This section must be populated by the `azure-validate` workflow before deployment.

| Check | Command | Result | Timestamp |
|-------|---------|--------|-----------|
| AI capacity hardening core validation | `validate-deployment.ps1` for `infra\ai-services.bicep`, `infra\data-services.bicep` and `infra\apps.bicep` with the approved live PoV parameters | Pass: Azure CLI, authentication, Bicep build and subscription validation succeeded for all three entrypoints | 2026-10-20 11:17 BST |
| AI capacity hardening resource preview | `az deployment sub what-if --result-format ResourceIdOnly --no-pretty-print` for all three entrypoints | Pass: AI 9 Deploy, 2 Ignore, 1 Unsupported; data 2 Create, 40 Deploy, 37 Ignore, 42 Unsupported; apps 40 Deploy, 106 Ignore, 15 Unsupported; zero Deletes. The only Creates are `agent-run-requests` and `agent-run-results` | 2026-10-20 11:19 BST |
| AI capacity hardening tests and diagrams | `python -m unittest discover -s tests -q`; `python -m compileall -q src scripts`; `node --check src\services\treasury_services\portal\app.js`; `python scripts\generate_architecture_diagrams.py`; `git diff --check` | Pass: 121 tests, Python/JavaScript compilation, whitespace validation and synchronized SVG/Excalidraw labels for 100K TPM and queued agent runs | 2026-10-20 11:22 BST |
| AI capacity hardening policy review | `az policy assignment list --disable-scope-strict-match true`; `az policy state summarize` | Pass: the same three Defender/data-protection assignments; no reported non-compliant policies or resources | 2026-10-20 11:20 BST |
| AI capacity hardening static RBAC review | Review `infra\data-services.bicep` and `infra\modules\servicebus.bicep` against the runtime send/receive operations | Pass: Control API is Data Sender on `agent-run-requests` and Data Receiver on `agent-run-results`; Agent Runner has the inverse roles; every assignment is scoped to one queue and no generic management role is added | 2026-10-20 11:20 BST |
| Agent rate-limit handling | `python -m unittest tests.test_services -q`; `python -m compileall -q src\services\treasury_services`; `node --check src\services\treasury_services\portal\app.js`; `az bicep lint/build`; `az deployment sub validate/what-if` with `imageTag=96ce54c` | Pass: 48 tests, Python/JavaScript syntax, Bicep lint/build and subscription validation; what-if 40 Deploy, 106 Ignore, 15 Unsupported and zero Create/Delete changes | 2026-10-20 10:39 BST |
| Agent rate-limit policy/RBAC review | `az policy state summarize`; `git diff 96ce54c^ 96ce54c -- infra` | Pass: no reported non-compliant policies/resources and no infrastructure or RBAC change | 2026-10-20 10:39 BST |
| Advanced Analytics portal | `python -m unittest tests.test_services.PortalTests -q`; `node --check src\services\treasury_services\portal\app.js`; `az bicep lint/build`; `az deployment sub validate/what-if` with `imageTag=0d31025` | Pass: 5 portal tests, JavaScript syntax, Bicep lint/build and subscription validation; what-if 40 Deploy, 106 Ignore, 15 Unsupported and zero Create/Delete changes | 2026-10-20 10:02 BST |
| Advanced Analytics policy/RBAC review | `az policy state summarize`; `git diff 0d31025^ 0d31025 -- infra` | Pass: no reported non-compliant policies/resources and no infrastructure or RBAC change | 2026-10-20 10:02 BST |
| Shared-browser egress range | `az bicep lint/build --file infra\apps.bicep`; `az deployment sub validate/what-if` with `apimAllowedClientIpRanges=[{from:'20.236.10.0',to:'20.236.11.255'}]` | Pass: validation `Succeeded`; what-if 40 Deploy, 106 Ignore, 15 Unsupported and zero Create/Delete changes | 2026-10-19 17:57 BST |
| Shared-browser range policy/RBAC review | `az policy state summarize`; review `infra/apps.bicep` range-only policy change | Pass: no reported non-compliant policies/resources and no RBAC change | 2026-10-19 17:57 BST |
| Shared-browser egress allow-list | `az bicep lint/build --file infra\apps.bicep`; `az deployment sub validate/what-if` with `20.236.11.42` appended to the live parameters | Pass: validation `Succeeded`; what-if 40 Deploy, 106 Ignore, 15 Unsupported and zero Create/Delete changes | 2026-10-19 17:35 BST |
| Shared-browser policy/RBAC review | `az policy state summarize`; `git diff -- infra` | Pass: no reported non-compliant policies/resources and no infrastructure or RBAC source change | 2026-10-19 17:35 BST |
| Portal allow-list reapplication | `az bicep lint/build --file infra\apps.bicep`; `az deployment sub validate/what-if` using the successful `treasury-apps-agent-cost-20261016` parameters | Pass: validation `Succeeded`; five approved addresses retained including `5.80.211.152`; what-if 40 Deploy, 106 Ignore, 15 Unsupported and zero Create/Delete changes | 2026-10-19 17:16 BST |
| Portal allow-list policy/RBAC review | `az policy state summarize`; `git diff -- infra` | Pass: no reported non-compliant policies/resources and no infrastructure or RBAC source change | 2026-10-19 17:17 BST |
| Agent cost observability core validation | `az account show`; `az bicep lint/build --file infra\apps.bicep`; `az deployment sub validate/what-if` using the latest successful application parameters, the live Developer APIM names/settings and `imageTag=f959df5` | Pass: correct enabled subscription; Bicep lint and build clean; validation `Succeeded`; what-if 40 Deploy, 106 Ignore, 15 Unsupported and zero Create/Delete changes | 2026-10-16 15:43 BST |
| Agent cost observability build | `python -m unittest discover -s tests -q`; `python -m compileall -q src scripts`; `git diff --check` | Pass: 115 tests, Python compilation and whitespace validation | 2026-10-16 15:45 BST |
| Agent cost observability policy review | `az policy assignment list --disable-scope-strict-match true`; `az policy state summarize` | Pass: the same three Defender/data-protection assignments and no reported non-compliant policies or resources | 2026-10-16 15:44 BST |
| Agent cost observability static RBAC review | `git diff f959df5^ f959df5 -- infra`; review `infra/apps.bicep` and `modules/app-role-assignments.bicep` | Pass: no infrastructure or role-assignment change. The existing agent identity retains AcrPull and resource-scoped Monitoring Metrics Publisher on Application Insights | 2026-10-16 15:44 BST |
| Developer APIM recovery core validation | `validate-deployment.ps1` for `foundation.bicep` and `apps.bicep` with the planned PoV parameters | Pass for both: Azure CLI, authentication, Bicep compilation, subscription validation and what-if | 2026-10-14 12:40 BST |
| Developer APIM recovery resource preview | `az deployment sub what-if ... --result-format ResourceIdOnly --no-pretty-print` for `foundation.bicep` and `apps.bicep` | Pass: foundation 99 Deploy, 17 Ignore, 2 Unsupported; apps 21 Create, 19 Deploy, 112 Ignore, 15 Unsupported; zero Delete changes in both | 2026-10-14 12:40 BST |
| Developer APIM recovery lint and tests | `az bicep lint` on `foundation.bicep` and `apps.bicep`; `python -m compileall -q src scripts`; `python -m unittest discover -s tests` | Pass: both Bicep entrypoints lint clean, Python compiles, and all 109 tests pass | 2026-10-14 12:40 BST |
| Developer APIM recovery policy and RBAC review | `az policy assignment list --disable-scope-strict-match`; `az policy state summarize`; review changed Bicep for role assignments | Pass: the same three non-conflicting Defender/data-protection assignments, no reported non-compliant policies/resources, and no RBAC changes | 2026-10-14 12:40 BST |
| PoV cost optimisation core validation | `validate-deployment.ps1` for `foundation.bicep`, `data-services.bicep`, `ai-services.bicep` and `apps.bicep` with the planned PoV parameters | Pass for all four: Azure CLI, authentication, Bicep compilation, subscription validation and what-if | 2026-10-14 11:42 BST |
| PoV cost optimisation resource preview | `az deployment sub what-if ... --result-format ResourceIdOnly --no-pretty-print` for all four templates | Pass: incremental previews contain no Delete changes. Foundation adds two Developer APIM NSGs/subnets; apps creates the two replacement gateways, APIs, policies, diagnostics and private endpoints. Existing Standard v2 APIM, Search and Cosmos are Ignore until the separately confirmed removal step. | 2026-10-14 11:46 BST |
| PoV cost optimisation lint and tests | `az bicep lint` on all four entrypoints; `python -m unittest discover -s tests` | Pass: all Bicep entrypoints lint clean; 109 tests passed | 2026-10-14 11:46 BST |
| PoV cost optimisation policy and naming review | `az policy assignment list --disable-scope-strict-match`; `az policy state summarize`; `az apim check-name` for both replacement names | Pass: only three non-conflicting Defender/data-protection assignments, no reported non-compliant policies/resources, and both APIM names are available | 2026-10-14 11:47 BST |
| PoV cost optimisation static RBAC review | Review conditional role assignments in `data-services.bicep` and `modules/foundry.bicep`, plus unchanged workload roles in `apps.bicep` | Pass: only unused Search and capability-host roles are omitted. Runtime blob, audit blob, Service Bus queue, SQL, ACR, Foundry inference and monitoring roles remain least-privilege and unchanged. Replacement APIM gateways use system identities but require no Azure data-plane roles. | 2026-10-14 11:48 BST |
| Fabric 18:00 pause validation | `az bicep lint --file infra\fabric-capacity-pause-schedule.bicep`; `az deployment group validate/what-if -g rg-treasury-data-pov-swc ... pauseHour=18` | Pending | 2026-10-14 |
| Standard validation helper | `validate-deployment.ps1 -Scope sub -Location swedencentral -Template .\infra\resource-groups.bicep -Subscription 374a14f9-ffda-4eb9-a628-8ae60a2de9d0` | Pass: Azure CLI, authentication, Bicep compilation, subscription-scope template validation and what-if | 2026-09-30 |
| Bicep lint | `az bicep lint --file infra\resource-groups.bicep` | Pass: no diagnostics | 2026-09-30 |
| Bicep compile | `az bicep build --file infra\resource-groups.bicep --stdout` | Pass | 2026-09-30 |
| Subscription what-if | `az deployment sub what-if --location swedencentral --template-file infra\resource-groups.bicep --result-format ResourceIdOnly` | Pass: exactly eight resource-group creates, no modifications or deletions | 2026-09-30 |
| Azure Policy review | `az policy assignment list --subscription 374a14f9-ffda-4eb9-a628-8ae60a2de9d0 --disable-scope-strict-match true` | Pass: three Defender/data-protection initiatives only; no deny, region, tag or resource-type conflict | 2026-09-30 |
| Static RBAC review | Review `infra/resource-groups.bicep` | Pass: no role assignments are included or required for the approved empty-resource-group scope | 2026-09-30 |
| Task 5 core validation | `validate-deployment.ps1 -Scope sub -Location swedencentral` for `data-services.bicep`, `apps.bicep` (imageTag `041e9e7`) and `workflows.bicep` (`planCapacity=1 zoneRedundant=false sitePublicNetworkAccess=Enabled`) | Pass for all three: CLI, auth, build, sub validate and what-if | 2026-10-08 |
| Task 5 what-if detail | `az deployment sub what-if ... -o json`, grouped by changeType | No deletes. data-services: 1 create (`bank-simulator` blob container). apps: 5 creates (`ca-treasury-{bank-simulator,execution-adapter,reconciliation,regulatory-validator}`, `id-treasury-bank-simulator-pov-swc`). workflows: 17 creates. The helper's "Delete" count was unmodified (Ignore) resources | 2026-10-08 |
| Task 5 lint | `az bicep lint` on the three templates | Pass. One warning, BCP334, on the length of a derived name in `modules/logic-app.bicep`; it is not an error | 2026-10-08 |
| Task 5 policy review | `az policy assignment list --disable-scope-strict-match true` | Pass: the same three Defender/data-protection initiatives, with no deny conflicts | 2026-10-08 |
| Task 5 build | `python -m pytest tests -q` and `python -m compileall -q src scripts` | Pass: 96 tests, 379 subtests; compiles cleanly | 2026-10-08 |
| Task 5 static RBAC review | Review the role assignments in `infra/*.bicep` and `infra/modules/*.bicep` | Pass: least privilege. Service Bus Sender/Receiver per queue; blob Reader/Contributor at account or single-container scope; AcrPull; Search Index Reader/Contributor. No Owner or Contributor for any workload identity | 2026-10-08 |
| Workflow router build | `python -m pytest tests -q`; `az bicep build --file infra\apps.bicep` | Pass: 99 tests (the Logic App definition tests are replaced by 6 router tests); the template compiles. The router reuses `id-treasury-workflow-pov-swc` and its existing queue roles, plus AcrPull | 2026-10-08 |
| Agent APIM access core validation | `az account show`; `az bicep build --file infra\apps.bicep --stdout`; `az deployment sub validate ... agentApimIpFilterEnabled=true apimAllowedClientIps=['5.80.211.152']` | Pass: correct enabled subscription, Bicep compiled and deployment validation returned `Succeeded` | 2026-10-13 14:02 BST |
| Agent APIM access what-if | `az deployment sub what-if ... --result-format ResourceIdOnly` with the previous successful `treasury-apps` parameters plus the new allow-list | Pass: no Delete changes; the Agent APIM and its service policy are included in the deployment | 2026-10-13 14:02 BST |
| Agent APIM access lint | `az bicep lint --file infra\apps.bicep` | Pass: no diagnostics | 2026-10-13 14:03 BST |
| Agent APIM access policy review | `az policy assignment list --subscription 374a14f9-ffda-4eb9-a628-8ae60a2de9d0 --disable-scope-strict-match true` | Pass: three Defender/data-protection initiatives only; no deny conflict with the APIM policy update | 2026-10-13 14:02 BST |
| Agent APIM access build | `node --check src\services\treasury_services\portal\app.js`; `python -m unittest discover -s tests` | Pass: JavaScript syntax valid; 106 tests passed | 2026-10-13 14:03 BST |
| Agent APIM access static RBAC review | Review `infra/apps.bicep` | Pass: the change updates an APIM inbound policy only and adds no role assignments or identities | 2026-10-13 14:04 BST |
| Temporary GSA allow-list validation | `az deployment sub validate` and `az deployment sub what-if` using the successful deployment parameters with `apimAllowedClientIps=['5.80.211.152','20.107.5.167','20.107.46.209','108.142.230.59','172.201.77.43']` | Pass: deployment validation returned `Succeeded`; what-if includes the Agent APIM service policy and no Delete changes | 2026-10-13 14:13 BST |
| Temporary GSA allow-list lint and policy review | `az bicep lint --file infra\apps.bicep`; `az policy assignment list --disable-scope-strict-match true` | Pass: no Bicep diagnostics; the same three non-conflicting Defender/data-protection assignments | 2026-10-13 14:13 BST |
| Temporary GSA allow-list build and RBAC review | `node --check src\services\treasury_services\portal\app.js`; review `infra/apps.bicep` role assignments | Pass: JavaScript valid; no RBAC or identity changes | 2026-10-13 14:14 BST |
| Guided walkthrough image core validation | `az deployment sub validate` and `az deployment sub what-if` using the deployed GSA allow-list parameters with `imageTag=a923384` | Pass: validation returned `Succeeded`; what-if includes the portal Container App and no Delete changes | 2026-10-13 14:41 BST |
| Guided walkthrough lint and policy review | `az bicep lint --file infra\apps.bicep`; `az policy assignment list --disable-scope-strict-match true` | Pass: no Bicep diagnostics; the same three non-conflicting Defender/data-protection assignments | 2026-10-13 14:41 BST |
| Guided walkthrough build and RBAC review | `node --check src\services\treasury_services\portal\app.js`; `python -m unittest tests.test_services.PortalTests`; review `infra/apps.bicep` | Pass: JavaScript valid, both portal tests passed, and the image-only update adds no roles or identities | 2026-10-13 14:41 BST |
| City entity names core validation | `az bicep lint --file infra\apps.bicep`; `az bicep build --file infra\apps.bicep --stdout`; `az deployment sub validate ... imageTag=bdb3286` with the deployed GSA allow-list parameters | Pass: no lint diagnostics, Bicep compiled and deployment validation returned `Succeeded` | 2026-10-13 16:22 BST |
| City entity names what-if | `az deployment sub what-if ... imageTag=bdb3286 --result-format ResourceIdOnly` | Pass: 39 Deploy, 28 Ignore and 15 Unsupported changes; zero Delete changes | 2026-10-13 16:23 BST |
| City entity names build | `node --check src\services\treasury_services\portal\app.js`; `python -m unittest discover -s tests -v` | Pass: JavaScript syntax valid and 108 tests passed | 2026-10-13 16:20 BST |
| City entity names policy and RBAC review | `az policy assignment list --disable-scope-strict-match true`; compare changed paths with `origin/main` | Pass: the same three non-conflicting Defender/data-protection assignments; no infrastructure or role-assignment source changed | 2026-10-13 16:24 BST |
| Navigation tour core validation | `az bicep lint --file infra\apps.bicep`; `az bicep build --file infra\apps.bicep --stdout`; `az deployment sub validate ... imageTag=d77460e` with the deployed GSA allow-list parameters | Pass: no lint diagnostics, Bicep compiled and deployment validation returned `Succeeded` | 2026-10-14 10:23 BST |
| Navigation tour what-if | `az deployment sub what-if ... imageTag=d77460e --result-format ResourceIdOnly` | Pass: 39 Deploy, 28 Ignore and 15 Unsupported changes; zero Delete changes | 2026-10-14 10:24 BST |
| Navigation tour build | `node --check src\services\treasury_services\portal\app.js`; `python -m unittest discover -s tests -v` | Pass: JavaScript syntax valid and 108 tests passed | 2026-10-14 10:20 BST |
| Navigation tour policy and RBAC review | `az policy assignment list --disable-scope-strict-match true`; verify portal identity AcrPull; review changed paths | Pass: the same three non-conflicting Defender/data-protection assignments, AcrPull remains assigned, and no infrastructure or role-assignment source changed | 2026-10-14 10:23 BST |
| Treasurer-first UX core validation | `az bicep lint --file infra\apps.bicep`; `az bicep build --file infra\apps.bicep --stdout`; `az deployment sub validate ... imageTag=349180aa` with the deployed GSA allow-list parameters | Pass: no lint diagnostics, Bicep compiled and deployment validation returned `Succeeded` | 2026-10-14 10:57 BST |
| Treasurer-first UX what-if | `az deployment sub what-if ... imageTag=349180aa --result-format ResourceIdOnly` | Pass: 39 Deploy, 28 Ignore and 15 Unsupported changes; zero Delete changes | 2026-10-14 10:57 BST |
| Treasurer-first UX build | `node --check src\services\treasury_services\portal\app.js`; `python -m compileall -q src scripts`; `python -m unittest discover -s tests` | Pass: JavaScript and Python compile cleanly; 109 tests passed | 2026-10-14 10:58 BST |
| Treasurer-first UX policy and RBAC review | `az policy assignment list --disable-scope-strict-match true`; review changed paths | Pass: the same three non-conflicting Defender/data-protection assignments; no infrastructure or role-assignment source changed | 2026-10-14 10:58 BST |

---

## 14. Deployment Proof

| Check | Command/result | Outcome | Timestamp |
|-------|----------------|---------|-----------|
| Forecast band and SQL resume image | `az acr task run -r crtreasurypovicxcj5t6 -n build-treasury-services --set tag=4e880b6 -c src`, then `az containerapp update --image` on the nine apps and the migrator job | Succeeded as ACR task run `dtq`; image `treasury-services:4e880b6`; 130 tests pass | 2026-10-28 18:00 UTC |
| Capacity-hardening image | `az acr task run -r crtreasurypovicxcj5t6 -n build-treasury-services --set tag=110f03c -c src` | Succeeded as ACR task run `dtj`; image `treasury-services:110f03c` | 2026-10-20 11:29 BST |
| AI capacity deployment | `az deployment sub create --name treasury-ai-capacity-20261020 ...` | Succeeded; correlation ID `fb3d0e3f-9c7d-4d69-89c2-da15de13f037`. Live `gpt-5.4-mini` is DataZoneStandard capacity 100 with 100K TPM and 100 RPM | 2026-10-20 11:29 BST |
| Agent queue deployment | `az deployment sub create --name treasury-data-agent-queues-20261020 ...` | Succeeded; correlation ID `64d8dc81-8828-4114-893a-2ea16165eb8f`. `agent-run-requests` is active with a five-minute lock; session-enabled `agent-run-results` is active; both use a ten-minute TTL | 2026-10-20 11:29 BST |
| Capacity-hardening application deployment | `az deployment sub create --name treasury-apps-capacity-hardening-20261020 ...` | Succeeded; correlation ID `b59d509e-7467-462d-9ffd-11798cb1d304`. All nine Container Apps are Running/Succeeded on `treasury-services:110f03c`; Control API and Agent Runner revisions are Healthy | 2026-10-20 11:34 BST |
| Capacity-hardening live RBAC | `az role assignment list` at each new queue scope | Pass: Control API has Data Sender on requests and Data Receiver on results; Agent Runner has Data Receiver on requests and Data Sender on results; no broader role was added | 2026-10-20 11:31 BST |
| Capacity-hardening endpoint and queue health | Portal/API probes; queue runtime properties; Container App logs and revisions | Pass: portal HTTP 200; unauthenticated `/treasury` remains 401; request/result queues have zero active and zero dead-letter messages; health probes return 200. An automated delegated-user run was not attempted because Azure CLI requires interactive consent for the portal API scope | 2026-10-20 11:43 BST |
| Advanced Analytics portal image | `az acr task run -r crtreasurypovicxcj5t6 -n build-treasury-services --set tag=0d31025 -c src` | Succeeded as ACR task run `dtg`; image `treasury-services:0d31025` | 2026-10-20 10:05 BST |
| Advanced Analytics portal deployment | `az deployment sub create --name treasury-apps-advanced-analytics-20261020 --location swedencentral --template-file infra\apps.bicep --parameters <validated-parameters>` | Succeeded; correlation ID `252c67af-6a59-46fb-b3fa-112c337ddeb3`. The live navigation places Advanced Analytics directly below Regulatory Reporting; Power BI is absent from the Liquidity Cockpit and present only on the dedicated route. All nine Container Apps run image `0d31025` and remain healthy; unauthenticated `/treasury` remains `401`. | 2026-10-20 10:12 BST |
| Shared-browser egress range deployment | `az deployment sub create --name treasury-apps-portal-egress-range-20261019 --location swedencentral --template-file infra\apps.bicep --parameters <validated-parameters>` | Succeeded; correlation ID `bf661eee-1f5f-4423-9a0c-d983e15bc9c3`. The live portal policy contains `20.236.10.0`–`20.236.11.255`; the shared browser loaded the HTML, styles, application JavaScript and MSAL and reached the Entra sign-in screen without the previous `403`/`msal is not defined` failure. `/treasury` remains `401` without a token and all nine Container Apps remain Running/Succeeded. | 2026-10-19 18:02 BST |
| Portal allow-list reapplication | `az deployment sub create --name treasury-apps-portal-allowlist-20261019 --location swedencentral --template-file infra\apps.bicep --parameters <validated-parameters>` | Succeeded; correlation ID `ce29ed0f-b9f9-4ab2-8600-52e209e12c42`. The live `/portal` policy contains the private `10.0.0.0/8` range and exactly the five approved public addresses, including `5.80.211.152`. | 2026-10-19 17:19 BST |
| Portal allow-list post-deployment verification | ARM policy reads; unauthenticated `GET /treasury`; `az apim list`; `az containerapp list`; live `AcrPull` role query | Pass: `/treasury` remains `401`; the Agent and Execution gateways remain Developer tier in External/Internal VNet modes; all nine Container Apps are Running/Succeeded; the agent identity retains `AcrPull`. This runner receives the expected `403` for `/portal` because its egress IP is not in the approved list; browser verification must originate from `5.80.211.152`. | 2026-10-19 17:19 BST |
| Cost-retirement cleanup | User-approved targeted `az resource delete` and Foundry REST deletes, followed by live inventory, DNS, RBAC, APIM, Container Apps, Service Bus and endpoint checks | Deleted both old Standard v2 APIM gateways and private endpoints; Search, Cosmos, agent-state Storage and their private endpoints; the Storage Event Grid system topic; all three Foundry state connections; and the temporary E2E job. The platform-managed account capability host is deleting and has no Storage, thread Storage, vector Store or AI Services connections. No stale scoped roles, private-endpoint NICs or retired-service DNS records remain. Replacement portal returns 200, unauthenticated `/treasury` returns 401, both Developer gateways are Succeeded in the approved External/Internal modes, all nine treasury Container Apps are Running at `minReplicas=1`, and all seven queues have zero active and dead-lettered messages. | 2026-10-14 |
| Developer APIM network prerequisites | `az deployment sub create --name treasury-recovery-foundation-20261014 ...` | Succeeded; External-agent and Internal-execution Developer NSG rules deployed. Correlation ID `171bb500-2b83-40e6-a868-0efed1632eb3` | 2026-10-14 |
| Developer APIM recovery | `az deployment sub create --name treasury-recovery-apps-final-20261014 ...` | Succeeded after APIM completed its network reconfiguration. Agent gateway is Developer/External; execution gateway is Developer/Internal at `10.41.7.37`; linked private DNS records and APIs are deployed. Correlation ID `b53e81ab-7748-423e-be4d-3b50e22ac306` | 2026-10-14 |
| Replacement portal access policy | `az deployment sub create --name treasury-recovery-public-static-20261014 ...` | Succeeded. Static `/portal` returns 200; `/treasury` returns 401 without Entra; the SPA registration contains both old and replacement redirect URIs. Correlation ID `4e38779f-7315-491b-880c-39e1288cc1be` | 2026-10-14 |
| Fresh daily medallion batch | `python scripts\land_daily_batch.py` | Succeeded for `2026-10-14`: 99 files uploaded; orchestrator run `1846175a-f274-475b-be8b-6fd7bb84bec9` completed in 25 minutes; all 13 `treasury.*` views match Gold tables | 2026-10-14 |
| Replacement-gateway end-to-end journey | Inject `HEDGE-E2E130756-01`, human approval in replacement portal, then trace application and APIM telemetry | Pass: PendingApproval → Approved → pre-execution Pass → Internal execution APIM from `10.42.1.x` → bank accepted → AwaitingConfirmation → Matched. All seven queues returned to zero active and zero dead-lettered messages | 2026-10-14 |
| Replacement live RBAC verification | `az role assignment list --assignee-object-id ... --all` for agent, execution-adapter and reconciliation identities | Pass: required AcrPull, Foundry, Service Bus, monitoring, Key Vault and Storage data-plane roles are present at their existing scopes | 2026-10-14 |
| Subscription deployment | `az deployment sub create --name treasury-resource-groups-pov-20260930 --location swedencentral --template-file infra\resource-groups.bicep` | Succeeded; correlation ID `5004d677-b7cd-4f76-bbb3-93b69d4a7a11` | 2026-09-30 |
| Resource-group verification | `az group show` for each of the eight approved names | All exist in `swedencentral`, provisioning state `Succeeded`, with all five expected tags | 2026-09-30 |
| Empty-scope verification | `az resource list --resource-group <name>` for each group | Zero child resources in every group | 2026-09-30 |
| Live RBAC verification | `az role assignment list --scope <resource-group-id>` for each group | Zero explicit resource-group role assignments added | 2026-09-30 |
| Fabric capacity (user-created) | `az resource show` / Fabric `GET /v1/capacities` | `fctreasurypovswc`, F2, Sweden Central, Active | 2026-09-30 |
| Fabric medallion structure | `python scripts\deploy_fabric_medallion.py --capacity-id 6cd78c58-bde0-4c24-a2a9-7aeeb98ea6e6` | Created 4 workspaces, 4 lakehouses, `wh_treasury_gold`, 4 notebooks, 4 pipelines and empty landing/reference folders; IDs in `fabric/deployment-manifest.json` | 2026-09-30 |
| Fabric capacity binding | Fabric `GET /v1/workspaces/{id}` | All four workspaces report capacityId `6cd78c58-bde0-4c24-a2a9-7aeeb98ea6e6` | 2026-09-30 |
| No data movement | Fabric job instances and schedules for all pipelines | 0 runs, 0 schedules; no files uploaded | 2026-09-30 |
| Fabric nightly auto-pause | `az deployment group create -g rg-treasury-data-pov-swc --template-file infra\fabric-capacity-pause-schedule.bicep` (lint clean; what-if: 2 creates) | Succeeded; originally deployed at 23:00 and updated on 2026-10-14 to 18:00 `GMT Standard Time`. Logic App `logic-treasury-fabricpause-pov-swc` is Enabled and its identity has Contributor on the capacity only. | 2026-10-01 / 2026-10-14 |
| Workflow router image | `az acr task run -r crtreasurypovicxcj5t6 -n build-treasury-services --set tag=c93f0af -c src` | Succeeded (run `dt7`); image `treasury-services:c93f0af` | 2026-10-08 |
| Workflow router deploy | `az deployment sub create` for `infra\apps.bicep` (imageTag `c93f0af`; what-if: 1 create, 0 deletes) | Succeeded; correlation ID `ac87b72e-8856-4876-9c6d-f7b105e1fac3`. `ca-treasury-workflow-router` is Running, `/health` returns 200 with all three consumers up, and every queue has 0 active and 0 dead-lettered messages | 2026-10-08 |
| Logic App retirement | `az resource delete` (user-approved) | Deleted `logic-treasury-workflow-pov-icxcj5t6`, `asp-treasury-workflow-pov-swc`, storage `sttrsywficxcj5t6` and `pe-sttrsywficxcj5t6-{blob,file,queue,table}`; `az resource list` confirms none remain | 2026-10-08 |
| E2E attempt 1 (fail-closed) | Injected test proposal → policy → approval → validator | Blocked by `PX-GOLD-01`: the Gold view `treasury.fx_rate_latest` did not exist. Fixed by adding the view, redeploying the notebooks, running `pl_gold_publish` and reapplying the views (13 views verified). This shows the validator fails closed on missing Gold data | 2026-10-08 |
| E2E segregation of duties | Erik (viewer) attempts to approve `HEDGE-E2E113217-01` in the portal | Refused; only the approver role can decide | 2026-10-08 |
| E2E execution lane | Anna approves `HEDGE-E2E113217-01`; trace from `ca-treasury-*` logs (`--tail 300`) | 11:47:17 control API Approved (USR-D77CCBF264) → 11:47:23 regulatory validator Pass → 11:47:30 bank simulator accepted `EXE-HEDGE-E2E113217-01` (201) → 11:47:31 execution adapter Submitted, bank ref `BNK-7A9874D31EBF` → 11:47:36 reconciliation AwaitingConfirmation → 11:48:39 **Matched**. Every hop runs through the keyless workflow router | 2026-10-08 |
| Gold refresh command | `python scripts\refresh_gold.py` | Capacity Active → started orchestrator run `9a16fe21-67e2-47eb-81d4-aad2b5cd4e7a` → Completed in 29 min (Bronze 2×2 min, Silver 12.5 min, reconciliation 1.5 min, Gold about 5 min) → SQL endpoint metadata refreshed → all 13 `treasury.*` views match their Gold tables | 2026-10-08 |
| Temporary Agent APIM GSA allow-list | `az deployment sub create --name treasury-apps-gsa-allowlist-20261013 ...` | Succeeded; correlation ID `92966db9-49d5-4432-a8f1-edc583b1d5f2`. Live policy permits private `10.0.0.0/8`, direct IP `5.80.211.152` and four observed GSA egress addresses. Five repeated portal requests and `config.json` returned 200; unauthenticated `/treasury/me` returned 401; execution APIM remains public-network disabled; portal identity retains AcrPull. | 2026-10-13 14:17 BST |
| Guided walkthrough image build | `az acr task run -r crtreasurypovicxcj5t6 -n build-treasury-services --set tag=a923384 -c src` | ACR task run `dt8` succeeded; image digest `sha256:615c22468c54ab9cd1984657028f32c5d3f38734d0978913df6ea6d9b3ab50de` | 2026-10-13 14:44 BST |
| Guided walkthrough deployment | `az deployment sub create --name treasury-apps-guided-tour-20261013 ... imageTag=a923384` | Succeeded; correlation ID `b5eebe18-512f-45b9-94f1-89a711a41069`. Portal revision `ca-treasury-portal--0000007` is Running on `treasury-services:a923384`; live HTML contains `guided-tour` and `tour-card`; live JavaScript contains `TOUR_STEPS` and all agent walkthrough targets; repeated portal requests return 200; AcrPull remains assigned. | 2026-10-13 14:47 BST |
| City entity names image build | `az acr task run -r crtreasurypovicxcj5t6 -n build-treasury-services --set tag=bdb3286 -c src` | ACR task run `dt9` succeeded; image `treasury-services:bdb3286` | 2026-10-13 16:40 BST |
| City entity names deployment | `az deployment sub create --name treasury-apps-city-entities-20261013 ... imageTag=bdb3286` | Succeeded; correlation ID `f674890a-a0d1-4d97-99cb-1b85acca49e0`. Portal revision `ca-treasury-portal--0000008` is Running on `treasury-services:bdb3286`; repeated portal requests return 200; live JavaScript loads `dim_entity`, resolves displayed `ENT###` values through `friendlyEntityText`, and no longer suggests `ENT007`; execution APIM remains public-network disabled and portal AcrPull remains assigned. | 2026-10-13 16:44 BST |
| City entity names Gold batch | `python scripts\land_daily_batch.py --as-of 2026-10-14` | 99 files uploaded; orchestrator run `82d952c1-785f-4cb4-acaf-b90573558357` completed in 33 minutes; all 13 `treasury.*` views match Gold tables. `treasury.dim_entity` has 60 unique city-based names, zero numeric-suffix legal names, `ENT002` = `Valeron Germany Stuttgart Ltd` and `ENT038` = `Valeron Germany Berlin Ltd`. | 2026-10-13 16:58 BST |
| Navigation tour image build | `az acr task run -r crtreasurypovicxcj5t6 -n build-treasury-services --set tag=d77460e -c src` | ACR task run `dta` succeeded; image `treasury-services:d77460e` | 2026-10-14 10:27 BST |
| Navigation tour deployment | `az deployment sub create --name treasury-apps-navigation-tour-20261014 ... imageTag=d77460e` | Succeeded; correlation ID `ceb90562-225b-40d3-8a97-d3bfdb2e6a40`. Portal revision `ca-treasury-portal--0000009` is Running on `treasury-services:d77460e`; three portal requests returned 200; live JavaScript contains the v3 tour with exactly nine navigation steps and no agent-card steps; execution APIM remains public-network disabled and portal AcrPull remains assigned. | 2026-10-14 10:31 BST |
| Treasurer-first UX image build | `az acr task run -r crtreasurypovicxcj5t6 -n build-treasury-services --set tag=349180aa -c src` | ACR task run `dtb` succeeded; image `treasury-services:349180aa` | 2026-10-14 11:03 BST |
| Treasurer-first UX deployment | `az deployment sub create --name treasury-apps-human-ux-20261014 ... imageTag=349180aa` | Succeeded; correlation ID `e6940734-71b5-4512-b343-a6c01a6a080e`. Portal revision `ca-treasury-portal--0000010` and agent-runner revision `ca-treasury-agent-runner--0000007` are Running on `treasury-services:349180aa`; portal HTML, JavaScript and config return 200; live JavaScript contains suggested questions, treasury briefings and collapsed Data & controls and no longer contains `Run the agent`; execution APIM remains public-network disabled. Portal and agent identities retain AcrPull, and the agent identity retains its Foundry User, Service Bus sender, Search reader, Storage reader and monitoring roles. | 2026-10-14 11:10 BST |
| Fabric cash-forecast ML deployment | `python scripts\deploy_fabric_medallion.py ...`; `python scripts\land_daily_batch.py`; `python scripts\apply_gold_warehouse_views.py` | Fresh `2026-10-15` batch completed Bronze → Silver → 25/25 reconciliation gate → ML → Gold in 35 minutes. ML trained through `2026-10-05` on 15,599 rows, recursively backtested 3,900 rows and published 3,900 future rows for 13 weeks. Fabric ML WAPE is 8.21% versus 34.92% for the legacy spreadsheet: 26.71 percentage-point accuracy uplift. All 16 Warehouse views match Gold. | 2026-10-15 |
| Fabric cash-forecast measured cost | Fabric notebook job history for `nb_cash_forecast_ml` | First train, backtest, artifact save and scoring: 4m23s, approximately GBP 0.021 at the public F2 active-hour rate. Model-reuse scoring: 1m25s, approximately GBP 0.0068 if it extends active time and near-zero marginal cost inside the normal Fabric window. | 2026-10-15 |
| Cash-forecast semantic layer and portal | `python scripts\deploy_fabric_semantic_layer.py`; ACR task `dte`; Container Apps image `treasury-services:cashml2-20261015` | Direct Lake model and report now include the 13-week lower/central/upper SEK forecast and Fabric ML comparison. Portal revision `ca-treasury-portal--0000014` and agent-runner revision `ca-treasury-agent-runner--0000010` deployed; portal and JavaScript return 200, live JavaScript uses `forecast-13-week-group`, and unauthenticated treasury API remains 401. | 2026-10-15 |
| Agent request cost image build | `az acr task run -r crtreasurypovicxcj5t6 -n build-treasury-services --set tag=f959df5 -c src`; `az acr task show-run -r crtreasurypovicxcj5t6 --run-id dtf` | Trusted task `dtf` succeeded; image `treasury-services:f959df5`, digest `sha256:74d199587cad0d02b97b044510037b2f7b1a45ee2cf11fc3035e2d619b2efedd` | 2026-10-16 16:15 BST |
| Agent request cost deployment | `az deployment sub create --name treasury-apps-agent-cost-20261016 --location swedencentral --template-file infra\apps.bicep --parameters @treasury-apps-f959df5.parameters.json` | Succeeded; correlation ID `5ad88967-2a36-4e82-b368-b2a81edb6402`. All nine Container Apps are Running on `treasury-services:f959df5`; agent-runner revision is `ca-treasury-agent-runner--0000011`. Both APIM gateways remain Developer tier with agent External and execution Internal. | 2026-10-16 16:18 BST |
| Agent request cost live verification | Container App revision/log checks; APIM probes; live role queries; `az monitor log-analytics query` against `AppRequests` | Agent-runner health probes return 200 and 183 post-deployment requests reached Application Insights, latest 15:26 UTC. Unauthenticated `/treasury` returns 401. The agent identity retains resource-scoped AcrPull and Monitoring Metrics Publisher. `/portal/` returns the expected IP-filter 403 from this non-allowlisted runner. An authenticated cost event was not generated because Azure CLI lacks delegated consent for the treasury API; no auth or network control was bypassed, and no Gold-data agent run was started without the mandatory fresh Fabric batch. | 2026-10-16 16:27 BST |

---

## 15. Current Decision

**Current phase:** Resource groups deployed; Fabric medallion structure deployed on the user-created F2 capacity; synthetic data processed to Gold; Warehouse views, semantic model and report published.

Raw landing upload (2026-09-30): 75 files (about 4.8 MB) were uploaded to `lh_treasury_bronze/Files/landing/{Europe,MEA,Asia}/2026-09-18/`. The Group_Wide control totals were uploaded to `lh_treasury_governance/Files/reference/group_wide/`, and the defect register and profile to `Files/reference/raw_landing_defects/`. All sizes were verified. The notebook definitions were redeployed with the rule-driven Silver cleanse. `--verify-only` confirms 0 runs and 0 schedules on all four pipelines.

Compliance evidence upload (2026-09-30): the 23 `Compliance_Evidence` tables plus `manifest.json` were uploaded to `lh_treasury_bronze/Files/landing/Compliance_Evidence/2026-09-30/` with `python scripts\upload_raw_landing.py --compliance-only`. All sizes were verified. The capacity was resumed only for the upload and paused again afterwards.

Medallion runs (2026-10-05): `pl_treasury_medallion_orchestrator` ran manually twice (`48f0c2a3`, then `d005fdef` after the AP duplicate currency fix). The second run passed 25/25 reconciliation checks and quarantined 21 rows, including all three planted `AP_POTENTIAL_DUPLICATE` payables. No schedule or trigger is enabled. `python scripts\apply_gold_warehouse_views.py` applied the 12 `treasury.*` views to `wh_treasury_gold`, and each view's row count matches its Gold table. `python scripts\deploy_fabric_semantic_layer.py` published the Direct Lake semantic model `sm_treasury_gold` and the four-page report `rpt_treasury_control_tower`; every measure returns a value. The capacity is paused after each session. All other Azure platform components remain deferred pending explicit approval.

Workflow router (2026-10-08, user decision): the Logic Apps Standard host could not start, because the tenant enforces `allowSharedKeyAccess=false` on storage. It was replaced by the keyless Container App `ca-treasury-workflow-router` (ADR 0009; 6.5.1), which is deployed, healthy and consuming all three queues. The Logic App, its plan, its runtime storage and its private endpoints were deleted. All architecture diagrams (`docs/architecture/*`), the architecture document, `.azure/infrastructure-plan.json` and this plan now show the router. The end-to-end run (approve → validate → execute → reconcile) passed on 2026-10-08; see Section 14.

Gold auto-refresh (2026-10-08 design; deployed and verified 2026-10-09): this is a PoV with a few tests a week, so Gold rebuilds on events rather than on a schedule. `scripts/upload_raw_landing.py` writes one `_control/upload_complete_<UTC>.json` per upload. Fabric Activator `act_treasury_bronze_landing` (`4bfe6596-f345-4e52-a05a-d4e6b926ade0`) is Started in `Treasury-Governance-PoV`; it watches `Microsoft.Fabric.OneLake.FileCreated` under `lh_treasury_bronze/Files/landing/_control` and invokes `pl_treasury_medallion_orchestrator`. Its exported definition is committed under `fabric/activator/`, and the item is recorded in `fabric/deployment-manifest.json`. Verification landed the 2026-10-09 batch: the control file was written at 14:09:45Z and the pipeline started at 14:09:52Z, then completed successfully; all 13 `treasury.*` views match their Gold tables and Gold `as_of_date` is 2026-10-09. `scripts/refresh_gold.py` is the manual and catch-up path because events while F2 is paused are dropped. Fabric API clients refresh an expired Entra token during long F2 runs. Rule baked into `.github/copilot-instructions.md`: resume F2 first for any end-to-end test.

Daily batch (2026-10-08, user decision): so that each end-to-end test exercises the full medallion with current data instead of re-reading the 2026-09-18 baseline, both generators are now date-relative (`--as-of`), and `scripts/land_daily_batch.py` lands a fresh dated batch in Bronze and rebuilds Silver and Gold. Verified: the default date reproduces all 160 committed files byte-for-byte; a 2026-10-08 dry run keeps all 12 demo scenarios and reconciles (`tests/test_daily_batch.py`). On 2026-10-13, a fresh 99-file batch completed Bronze → Silver → Governance → Gold through orchestrator run `a2f790f4-71a0-4bc4-93b3-60d9d113c4e3`; all 13 `treasury.*` views matched their Gold tables, and `treasury.dim_entity` contained 60 Valeron entities with zero `Nordverk` legal names. Later that day, the next dated batch (`as_of_date=2026-10-14`) completed through run `82d952c1-785f-4cb4-acaf-b90573558357`; it published 60 unique country-and-city entity names and removed all numeric legal-name suffixes from Gold.

Report-only workspace (2026-10-08): `python scripts\deploy_fabric_reporting.py` created `Treasury-Reporting-PoV` with the Import model `sm_treasury_reporting` and the report `rpt_treasury_control_tower` (`44476e6d-d134-45bb-81c0-6edacd3a794f`). The model refreshes through the cloud connection `conn-treasury-gold-sql-reporting-pov`, which authenticates as the workspace identity; that identity has Viewer on Gold. The refresh completed and every measure returns a value. `sg-treasury-report-viewers-pov` (Anna, Erik) is Viewer on the reporting workspace only and has no Gold role. Both users have E5 with only Power BI Pro enabled.

Zone-redundancy design update (2026-09-30): Sections 6.6 and 6.7 make every component zone-redundant where supported and add a standby DR region, later selected as Sweden South (Section 6.7). **No redeployment is required.** The eight resource groups have no zonal properties. Fabric F2 is already platform zone-redundant in Sweden Central. Every other component is not yet deployed, so the creation-time settings (Container Apps environment, both APIM Standard v2 instances, Application Gateway, Firewall and public IPs) will be set in the workload Bicep before first deployment. Fabric's regional Disaster Recovery capacity setting stays off unless the DR option is chosen.

Foundation what-if (2026-10-05): `az deployment sub what-if --location swedencentral --template-file infra\foundation.bicep` succeeded, with 62 creates, 0 modifies and 0 deletes across the network, security and observability resource groups:

- **Network:** hub VNet `10.40.0.0/22` with zone-redundant Azure Firewall Basic, its policy, platform-egress allow-list and two zone-redundant public IPs.
- **Spoke VNet** `10.41.0.0/20`:
  - `snet-appgw` /24, reserved for the Application Gateway in step 8.
  - `snet-apim-agent` /27 and `snet-apim-execution` /27, as separate APIM boundaries.
  - `snet-container-apps` /23 and `snet-logic-apps` /24, with default egress routed through the firewall.
  - `snet-private-endpoints` /24.
  - `snet-foundry-agents` /24, delegated to `Microsoft.App/environments` for Foundry Agent Service network injection (ADR 0008).
- **Also in the network group:** six NSGs, peering, and 15 private DNS zones linked to the spoke.
- **Security:** seven user-assigned identities (`id-treasury-{agents,control-api,policy-engine,execution-adapter,reconciliation,regulatory-validator,workflow}-pov-swc`) and Key Vault `kv-trsy-pov-icxcj5t6`. The vault uses RBAC, purge protection and no public access, with a private endpoint and audit logs sent to Log Analytics. Only the execution-adapter and workflow identities get Key Vault Secrets User; what-if shows these as "Unsupported" until the principals exist.
- **Observability:** `law-treasury-pov-swc` (90-day retention) and workspace-based `appi-treasury-pov-swc` (local auth disabled).

Note that purge protection reserves the Key Vault name for 90 days after any deletion.

Foundation deployment (2026-10-05): deployment `treasury-foundation` succeeded with `deployFirewall=false`. Created: hub and spoke VNets with peering, six NSGs, the route table (no default route), 15 private DNS zones and their links, seven managed identities, the Key Vault with its private endpoint and diagnostics, two Key Vault Secrets User role assignments, Log Analytics and Application Insights.

A follow-up deployment with `deployFirewall=true` failed. Every public IP create in this subscription, including a plain Standard IP from the CLI, returns `SubscriptionNotRegisteredForFeature: Microsoft.Network/AllowBringYourOwnPublicIpAddress`. This is a restriction of the managed (MCAPS) subscription, not the template. The orphaned firewall policy was deleted. By user decision, **Azure Firewall is documented as a production-only control** and the PoV relies on these controls instead:

- private endpoints for every data service;
- NSGs;
- managed identities;
- the two APIM boundaries.

Effects of no firewall in the PoV:
- Workload egress is not FQDN-filtered.
- There are no fixed egress IPs for bank allow-listing.
- There are no firewall egress logs for NIS2/DORA evidence. Production must use the firewall.

**Impact on step 8:** Application Gateway WAF_v2 also needs a public IP, so it will hit the same block. In the PoV, the portal must be exposed through the Container Apps ingress or APIM instead.

Data services (task 2, 2026-10-05 to 2026-10-06): `treasury-data-services` (`searchReplicaCount=1`) created AI Search, the runtime and audit storage accounts, SQL, Service Bus and Container Registry with their private endpoints. The only component that failed was the Container Apps environment in Sweden Central. Nine create attempts failed with `AKSCapacityHeavyUsage`, both zone-redundant and with `containerAppsZoneRedundant=false`. Each create was accepted, ran for about 2 minutes, then failed. The last failure was at 11:17:48 UTC on 2026-10-06, correlation ID `63be1b54-4eec-46c9-93be-47d5294039fe`. Checks ruled out a configuration cause:
- the subnet was clean: delegated, with 0 IP configurations and 0 SALs;
- the providers were registered (`Microsoft.ContainerService` was registered during this troubleshooting);
- there was no Service Health event.

Azure support ticket **2610060040001075** is open. Support confirmed that customers cannot reserve capacity.

Norway East workaround (2026-10-06, user decision): a VNet-less probe environment in Norway East succeeded in 171 seconds and was then deleted. Only the Container Apps environment moved; see deviation 6.5.1.
- `treasury-foundation` was redeployed with `containerAppsLocation=norwayeast`. What-if showed 22 creates and 0 deletes; its modifies were what-if noise apart from the private-endpoint NSG rule, which now also allows 10.42.0.0/23. The redeploy created `vnet-treasury-aca-pov-noe`, its NSG and route table, the aca↔hub and aca↔spoke peerings, and 15 DNS links.
- `treasury-data-services` was redeployed with `containerAppsLocation=norwayeast containerAppsZoneRedundant=true` and succeeded. It created `cae-treasury-pov-noe`: Norway East, zone-redundant, internal, static IP 10.42.1.214, domain `braveglacier-aeb70e34.norwayeast.azurecontainerapps.io`. Its private DNS zone has a wildcard A record and three VNet links: spoke, hub and Norway East. Both peerings are Connected/FullyInSync.
- The name `cae-treasury-pov-swc` is not in use.

AI services (task 3, 2026-10-06): Foundry was deployed in **Sweden Central with the production design, the Agent Service Standard setup with network injection** (ADR 0008). No PoV deviation was needed.
- Providers `Microsoft.MachineLearningServices` and `Microsoft.DocumentDB` were registered.
- `treasury-foundation` was redeployed (`containerAppsLocation=norwayeast`). What-if showed 4 creates and 0 deletes. It added `snet-foundry-agents` (10.41.6.0/24, delegated to `Microsoft.App/environments`, with its own NSG and the egress route table) and the `privatelink.documents.azure.com` zone with its links. The network now has 16 private DNS zones.
- `treasury-ai-services` succeeded in about 20 minutes, most of it creating the network-injected account. What-if showed creates only. It created:
  - account `aif-treasury-pov-icxcj5t6` (injected into `snet-foundry-agents`, public access disabled, local auth disabled, private endpoint);
  - project `proj-treasury-agents`;
  - four Data Zone Standard models: `gpt-6-sol` 50, `gpt-5.4-mini` 30, `mistral-document-ai-2512` 10, `text-embedding-3-small` 10;
  - zone-redundant Cosmos DB `cosmos-treasury-pov-icxcj5t6` with a private endpoint;
  - ZRS agent storage `sttrsyagticxcj5t6` with a private endpoint;
  - AAD connections to Cosmos DB, Storage and AI Search;
  - the least-privilege project roles.
- Verified:
  - account capability host `aif-treasury-pov-icxcj5t6@aml_aiagentservice`: Succeeded, kind Agents, subnet `snet-foundry-agents`;
  - project capability host `caphostproj`: Succeeded, with threads in Cosmos DB, files in storage and vectors in AI Search;
  - the `enterprise_memory` database was created;
  - all four model deployments: Succeeded.
- Teardown order: purge the Foundry account before deleting the spoke VNet.

Private access hardening (2026-10-06, user decision): a live check found Container Registry (Basic) with public access enabled and no private endpoint, and Log Analytics and Application Insights accepting public ingestion. Both were fixed. What-if for both showed no deletes.
- `treasury-foundation` was redeployed (`containerAppsLocation=norwayeast monitorPublicQuery=true`). It added four Azure Monitor private DNS zones (`monitor`, `oms`, `ods`, `agentsvc`) with links, so there are now 20 zones. It created Azure Monitor Private Link Scope `ampls-treasury-pov-swc`, scoping the workspace and Application Insights, with ingestion PrivateOnly, queries Open, and private endpoint `pe-ampls-treasury-pov-swc`. Public ingestion and local auth are now disabled on both. An Entra query to the workspace still returned rows.
- `treasury-data-services` was redeployed with the same parameters as before. The registry is now Premium with public access disabled, default action Deny and an approved private endpoint `pe-crtreasurypovicxcj5t6`. DNS has records for the registry and its `swedencentral.data` endpoint.
- Live check after the change: Foundry, Cosmos DB, AI Search, all four storage accounts, SQL, Service Bus, Key Vault, Container Registry and the Container Apps environment all have public network access disabled. The remaining public paths are the recorded 6.5.1 deviations: monitoring queries with Entra ID, the Fabric workspace, and no firewall or App Gateway.
- Image push path for task 4: the registry has no public access, so pushes need either a temporary operator IP (`registryAllowedIpRanges`, recorded in 6.5.1 if used) or a build agent inside the network.