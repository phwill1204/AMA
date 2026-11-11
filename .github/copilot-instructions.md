# Copilot instructions: Valeron treasury agent PoV

## End-to-end tests: resume Fabric first

Whenever an end-to-end test, demo or agent run against Gold data is requested, the **first action** is to resume the
Fabric F2 capacity `fctreasurypovswc` and confirm it is `Active`. It auto-pauses at 18:00 UK. While it is paused, Gold
queries fail and the pre-execution validator fails closed.

Then land a fresh daily batch so the test exercises the whole medallion with current data:
`python scripts\land_daily_batch.py` (about 30 minutes). It generates the day's synthetic data, degrades it into raw
regional extracts, uploads them to Bronze and runs Bronze → Silver → Gold, and it verifies the views. Use the
`--dry-run` flag first if in doubt. The as-of date must be later than the last batch; weekends roll back to Friday.

Then follow the runbook in `.azure/deployment-plan.md` (Section 10, "End-to-end test runbook"). Offer to pause the
capacity again when testing is finished.

## Keeping Gold current

New Bronze data rebuilds Gold automatically through the Activator `act_treasury_bronze_landing`
(`fabric/activator/README.md`), but only while F2 is running; events that arrive while it is paused are lost. Before an
end-to-end test, if data may have landed while F2 was paused, run `python scripts\refresh_gold.py --resume`. It resumes
the capacity, runs (or joins) the medallion orchestrator and verifies the `treasury.*` Gold views.

## Rebuilding the application image

All nine Container Apps run one `treasury-services` image and must always share the same tag. After any code change that
needs deploying, run `scripts\deploy_image.ps1` (tag defaults to the current commit). It builds in ACR, rolls the image
out to every app and always restores the registry firewall. Never update a single app to a different tag. The registry
is private, so the script briefly opens public access for the build; ask the user before running it. Use the same tag
as `imageTag` for any Bicep deployment of `infra\apps.bicep`.

## Other conventions

- Ask before destructive Azure actions (deletes, network rule changes, teardown).
- Never commit credentials. Test-user passwords stay out of the repo.
- `az bicep build` leaves `infra/*.json` artefacts; do not commit them.
