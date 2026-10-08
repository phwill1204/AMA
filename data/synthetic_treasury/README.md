# Synthetic treasury agent data

This package supports the case study **Agentic Treasury and Cash Forecasting for a Swedish Industrial Group**. Everything is fictional and must not be used for production, trading, reporting, or financial decisions.

Run `python scripts\generate_treasury_synthetic_data.py` from the repository root to regenerate the deterministic dataset. Data is organised into four packages:

- `Group_Wide\`: the consolidated view across all 60 subsidiaries.
- `Europe\`: European entities and their linked operational, funding, hedging, control, approval, reporting, and audit records.
- `MEA\`: Middle East and Africa entities and their linked records.
- `Asia\`: Asian entities and their linked records.
- `Compliance_Evidence\`: regulatory evidence derived from `Group_Wide` (LEIs, EMIR responsibility and reconciliation, IFRS 9, transfer pricing, MAR, NIS2, GDPR, AI Act). See its [README](Compliance_Evidence/README.md); regenerate with `python scripts\generate_compliance_evidence.py`.

Each package contains a formatted geography-specific workbook, a `csv\` folder of normalized agent-friendly tables, and a `manifest.json` containing its entity, country, currency, and record counts.

These files are the clean, "golden" target that Silver should reproduce. The messy version of the same data, as it would actually arrive from source systems and land in Bronze, lives in [`../raw_landing`](../raw_landing/README.md).

The linked data covers the complete agent journey: 60 legal entities, 40 banks, 25 currencies, bank balances and transactions, AR/AP, historical and forward cash forecasts, FX rates and exposures, machine-readable policy, intercompany funding proposals, FX hedge proposals and trades, covenants, bank fees, guarantees, approvals, EMIR drafts, and audit events.

Each geography has its own `demo_scenarios` table. It indexes locally relevant examples including data-quality failures, forecast degradation, duplicate payables, autonomous and approval-gated funding and FX actions, covenant exceptions, fee overcharges, expiring guarantees, and EMIR reporting.
