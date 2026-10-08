# Copilot instructions: Valeron treasury agent PoV

## End-to-end tests: resume Fabric first

Whenever an end-to-end test, demo or agent run against Gold data is requested, the **first action** is to resume the
Fabric F2 capacity `fctreasurypovswc` and confirm it is `Active`. It auto-pauses at 23:00 UK. While it is paused, Gold
queries fail and the pre-execution validator fails closed.

Then follow the runbook in `.azure/deployment-plan.md` (Section 10, "End-to-end test runbook"). Offer to pause the
capacity again when testing is finished.

## Keeping Gold current

New Bronze data rebuilds Gold automatically through the Activator `act_treasury_bronze_landing`
(`fabric/activator/README.md`), but only while F2 is running; events that arrive while it is paused are lost. Before an
end-to-end test, if data may have landed while F2 was paused, run `python scripts\refresh_gold.py --resume`. It resumes
the capacity, runs (or joins) the medallion orchestrator and verifies the `treasury.*` Gold views.

## Other conventions

- Ask before destructive Azure actions (deletes, network rule changes, teardown).
- Never commit credentials. Test-user passwords stay out of the repo.
- `az bicep build` leaves `infra/*.json` artefacts; do not commit them.
