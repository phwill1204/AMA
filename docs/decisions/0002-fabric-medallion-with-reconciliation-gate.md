# 0002. Fabric medallion with a reconciliation gate before Gold

- Status: Accepted
- Date: 2026-09-30

## Context

Agents consume Gold data products. If Gold is published from incomplete or unreconciled data, agents will propose actions on a false picture of group liquidity.

## Decision

- Bronze keeps raw regional files as received, in date-stamped landing folders.
- Silver applies types, deduplication and data-quality rules; failing rows go to quarantine, not deletion.
- A Governance reconciliation checks that Silver rows plus quarantined rows equal the Group_Wide control totals. Gold publishes only if it passes.
- Gold is written by Spark to a Gold lakehouse. The Gold warehouse exposes it through `treasury.*` views, avoiding a cross-workspace Spark-to-warehouse write.
- Group_Wide data is a control source only and is never loaded into Bronze.

## Consequences

- A failed reconciliation blocks Gold, which is intentional.
- Warehouse views can only be created after the first Gold load.
