# Treasury regulatory data classification

This package classifies the synthetic treasury data for preliminary architecture and hosting decisions. It is not legal, accounting, privacy, tax, regulatory, or cybersecurity advice.

Run `python scripts\generate_regulatory_classification.py` from the repository root to regenerate it.

The workbook and CSV files provide:

- A field-informed classification for every synthetic treasury table.
- A preliminary jurisdiction register covering all 36 countries.
- A Sweden Central versus regional landing-zone decision tree.
- Required privacy, resilience, reporting, accounting, security, and agent controls.
- A transparent list of compliance gaps that remain before production use.
- Source links used to establish the common EU, Swedish, Microsoft Fabric, Foundry, EMIR, MiFID II, DORA, GDPR, and IFRS 9 baseline.

The correct production decision must apply the strictest rule arising from the data type, legal entity, source country, applicable regulator, bank or customer contract, access location, subprocessor chain, and service data flow.
