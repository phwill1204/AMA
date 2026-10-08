# Copilot instructions: Valeron treasury agent PoV

## End-to-end tests: resume Fabric first

Whenever an end-to-end test, demo or agent run against Gold data is requested, the **first action** is to resume the
Fabric F2 capacity `fctreasurypovswc` and confirm it is `Active`. It auto-pauses at 23:00 UK. While it is paused, Gold
queries fail and the pre-execution validator fails closed.

Then follow the runbook in `.azure/deployment-plan.md` (Section 10, "End-to-end test runbook"). Offer to pause the
capacity again when testing is finished.

## Other conventions

- Ask before destructive Azure actions (deletes, network rule changes, teardown).
- Never commit credentials. Test-user passwords stay out of the repo.
- `az bicep build` leaves `infra/*.json` artefacts; do not commit them.
