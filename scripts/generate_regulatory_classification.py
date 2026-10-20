from __future__ import annotations

import csv
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo


ROOT = Path(__file__).resolve().parents[1]
TREASURY_ROOT = ROOT / "data" / "synthetic_treasury"
OUT = TREASURY_ROOT / "Regulatory_Classification"
CSV_DIR = OUT / "csv"
AS_OF = date(2026, 9, 21)

SOURCES = [
    {
        "source_id": "SRC-01",
        "authority": "European Commission",
        "topic": "GDPR international transfers",
        "url": "https://commission.europa.eu/law/law-topic/data-protection/international-dimension-data-protection/rules-international-data-transfers_en",
        "use": "EEA free movement, adequacy, SCC, BCR and derogation framework.",
    },
    {
        "source_id": "SRC-02",
        "authority": "European Commission",
        "topic": "GDPR adequacy decisions",
        "url": "https://commission.europa.eu/law/law-topic/data-protection/international-dimension-data-protection/adequacy-decisions_en",
        "use": "Identify jurisdictions recognised as providing adequate protection.",
    },
    {
        "source_id": "SRC-03",
        "authority": "Swedish Authority for Privacy Protection (IMY)",
        "topic": "Transfers to third countries",
        "url": "https://www.imy.se/en/organisations/data-protection/this-applies-accordning-to-gdpr/transfer-of-data-to-a-third-country/",
        "use": "Swedish supervisory guidance for international personal-data transfers.",
    },
    {
        "source_id": "SRC-04",
        "authority": "European Union",
        "topic": "Digital Operational Resilience Act",
        "url": "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32022R2554",
        "use": "ICT location, resilience, recovery, audit, subcontracting and exit controls where DORA applies.",
    },
    {
        "source_id": "SRC-05",
        "authority": "ESMA",
        "topic": "EMIR reporting",
        "url": "https://www.esma.europa.eu/data-reporting/emir-reporting",
        "use": "Derivative reporting, validation and regulatory-reporting context.",
    },
    {
        "source_id": "SRC-06",
        "authority": "ESMA",
        "topic": "MiFID II transaction reporting and record keeping",
        "url": "https://www.esma.europa.eu/document/guidelines-transaction-reporting-order-record-keeping-and-clock-synchronisation-under-mifid",
        "use": "Order, transaction, decision, communication, timestamp and accessibility controls if in scope.",
    },
    {
        "source_id": "SRC-07",
        "authority": "Swedish Accounting Standards Board",
        "topic": "Accounting record requirements",
        "url": "https://www.bfn.se/english/what-applies-to/branches/",
        "use": "Accessibility and retention considerations for Swedish accounting information.",
    },
    {
        "source_id": "SRC-08",
        "authority": "Microsoft",
        "topic": "Fabric region availability",
        "url": "https://learn.microsoft.com/en-us/fabric/admin/region-availability",
        "use": "Sweden Central workload availability and regional limitations.",
    },
    {
        "source_id": "SRC-09",
        "authority": "Microsoft",
        "topic": "Fabric Multi-Geo",
        "url": "https://learn.microsoft.com/en-us/fabric/admin/service-admin-premium-multi-geo",
        "use": "Capacity placement, metadata, movement and cross-geography processing considerations.",
    },
    {
        "source_id": "SRC-10",
        "authority": "Microsoft",
        "topic": "Microsoft Foundry data privacy",
        "url": "https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy",
        "use": "Prompt, completion, stateful data and regional/Data Zone/Global processing behaviour.",
    },
    {
        "source_id": "SRC-11",
        "authority": "IFRS Foundation",
        "topic": "IFRS 9 Financial Instruments",
        "url": "https://www.ifrs.org/issued-standards/list-of-standards/ifrs-9-financial-instruments/",
        "use": "Hedge designation, effectiveness and accounting evidence requirements.",
    },
]

ASSET_RULES = {
    "entities": ("Master data", "Internal", "Low", "N", "N", "N", "N", "N", "N", "Reference data", "Centralise"),
    "banks": ("Counterparty master", "Confidential", "Moderate", "N", "N", "Y", "N", "N", "N", "Contract term", "Centralise"),
    "bank_accounts": ("Bank and payment data", "Highly Confidential", "High", "N", "Y", "Y", "Y", "N", "N", "Account life + 7 years", "Conditional"),
    "bank_balances": ("Bank and payment data", "Highly Confidential", "High", "N", "Y", "Y", "Y", "N", "N", "7 years", "Conditional"),
    "bank_transactions": ("Bank and payment data", "Restricted", "Very High", "Y", "Y", "Y", "Y", "Y", "N", "7 years minimum; validate local rules", "Conditional"),
    "ar_open_items": ("Accounting records", "Highly Confidential", "High", "Y", "Y", "Y", "Y", "N", "N", "7 years minimum; validate local rules", "Conditional"),
    "ap_open_items": ("Accounting records", "Highly Confidential", "High", "Y", "Y", "Y", "Y", "N", "N", "7 years minimum; validate local rules", "Conditional"),
    "cash_forecasts": ("Forecast and management information", "Highly Confidential", "High", "N", "Y", "Y", "N", "N", "N", "7 years for decisions and evidence", "Centralise"),
    "fx_rates": ("Market data", "Internal", "Moderate", "N", "N", "N", "N", "N", "N", "Licence term and model evidence", "Centralise"),
    "fx_exposures": ("Derivative and hedge data", "Restricted", "Very High", "Y", "Y", "Y", "Y", "Y", "Y", "Hedge life + regulatory/accounting retention", "Conditional"),
    "treasury_policy": ("Policy and control data", "Highly Confidential", "High", "N", "N", "Y", "N", "N", "Y", "Superseded policy + 7 years", "Centralise"),
    "funding_proposals": ("Intercompany financing", "Restricted", "Very High", "Y", "Y", "Y", "Y", "N", "Y", "Loan life + regulatory/accounting retention", "Conditional"),
    "hedge_proposals": ("Derivative and hedge data", "Restricted", "Very High", "Y", "Y", "Y", "Y", "Y", "Y", "Hedge life + regulatory/accounting retention", "Conditional"),
    "fx_trades": ("Derivative transaction records", "Restricted", "Very High", "Y", "Y", "Y", "Y", "Y", "Y", "Trade termination + at least 5 years; validate local rules", "Conditional"),
    "covenants": ("Financing and covenant data", "Restricted", "Very High", "N", "Y", "Y", "Y", "N", "Y", "Facility life + 7 years", "Conditional"),
    "bank_fees": ("Accounting and bank data", "Highly Confidential", "High", "N", "Y", "Y", "Y", "N", "N", "7 years minimum; validate local rules", "Conditional"),
    "guarantees": ("Guarantees and contingent liabilities", "Restricted", "Very High", "Y", "Y", "Y", "Y", "N", "Y", "Guarantee expiry + 7 years", "Conditional"),
    "approvals": ("Identity, decision and control evidence", "Restricted", "Very High", "Y", "Y", "Y", "Y", "Y", "Y", "Underlying record retention", "Conditional"),
    "emir_reports": ("Regulatory reporting", "Restricted", "Very High", "Y", "Y", "Y", "Y", "Y", "Y", "Trade termination + at least 5 years", "Conditional"),
    "demo_scenarios": ("Synthetic demonstration data", "Internal", "Low", "N", "N", "N", "N", "N", "N", "Project life", "Centralise"),
    "audit_log": ("Security and regulatory audit evidence", "Restricted", "Very High", "Y", "Y", "Y", "Y", "Y", "Y", "Underlying record retention", "Conditional"),
    "data_dictionary": ("Metadata", "Internal", "Low", "N", "N", "N", "N", "N", "N", "Current + superseded versions", "Centralise"),
}

JURISDICTIONS = {
    "Sweden": ("EEA", "Europe", "Centralise in Sweden", "Low", "No transfer from Sweden", "Swedish accounting archive and authority-access requirements apply.", "SRC-01;SRC-03;SRC-07"),
    "Germany": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate tax and accounting retention and works-council implications for employee data.", "SRC-01;SRC-03"),
    "France": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate local accounting, tax and employee-data retention.", "SRC-01;SRC-03"),
    "Norway": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Norwegian bookkeeping and financial-sector requirements.", "SRC-01;SRC-03"),
    "Denmark": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Danish bookkeeping and employee-data requirements.", "SRC-01;SRC-03"),
    "Finland": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Finnish accounting and tax retention.", "SRC-01;SRC-03"),
    "Netherlands": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Dutch accounting and tax retention.", "SRC-01;SRC-03"),
    "Belgium": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Belgian accounting and employee-data retention.", "SRC-01;SRC-03"),
    "Poland": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate local accounting, tax and banking secrecy requirements.", "SRC-01;SRC-03"),
    "Czechia": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Czech accounting and tax retention.", "SRC-01;SRC-03"),
    "Hungary": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Hungarian accounting and tax retention.", "SRC-01;SRC-03"),
    "Romania": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Romanian accounting and tax retention.", "SRC-01;SRC-03"),
    "Spain": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Spanish accounting, tax and employee-data requirements.", "SRC-01;SRC-03"),
    "Italy": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate electronic invoicing, accounting and tax archiving.", "SRC-01;SRC-03"),
    "Austria": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Austrian accounting and tax retention.", "SRC-01;SRC-03"),
    "Ireland": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate Irish accounting and tax retention.", "SRC-01;SRC-03"),
    "Portugal": ("EEA", "Europe", "Centralise in Sweden", "Low", "EEA processing", "Validate certified accounting and electronic invoicing requirements.", "SRC-01;SRC-03"),
    "United Kingdom": ("Adequate third country", "Europe", "Centralise with transfer controls", "Medium", "EU adequacy plus local UK GDPR assessment", "Monitor adequacy status and validate UK accounting and financial record rules.", "SRC-01;SRC-02"),
    "Switzerland": ("Adequate third country", "Europe", "Centralise with transfer controls", "Medium", "EU adequacy plus Swiss FADP assessment", "Validate Swiss secrecy, accounting and employee-data requirements.", "SRC-01;SRC-02"),
    "Türkiye": ("Third country", "MEA", "Legal gate before export", "High", "Approved transfer mechanism and local-law assessment", "Assess KVKK cross-border transfer mechanism, registry, banking secrecy and accounting records.", "SRC-01;SRC-03"),
    "United Arab Emirates": ("Third country", "MEA", "Legal gate before export", "High", "Local privacy transfer assessment", "Assess federal/free-zone privacy law, banking secrecy, financial free-zone rules and sector localisation.", "SRC-01;SRC-03"),
    "Saudi Arabia": ("Third country", "MEA", "Legal gate before export", "High", "Local privacy transfer assessment", "Assess PDPL transfer conditions, government approvals where applicable, cloud controls and financial-sector localisation.", "SRC-01;SRC-03"),
    "South Africa": ("Third country", "MEA", "Centralise with transfer controls", "Medium", "POPIA section 72 transfer conditions", "Document equivalent protection, contracts and local accounting retention.", "SRC-01;SRC-03"),
    "Israel": ("Adequate third country", "MEA", "Centralise with transfer controls", "Medium", "EU adequacy plus Israeli privacy assessment", "Validate database registration/security, accounting and sector-specific requirements.", "SRC-01;SRC-02"),
    "Morocco": ("Third country", "MEA", "Legal gate before export", "High", "Local transfer authorisation or mechanism assessment", "Assess CNDP notification/authorisation and local accounting requirements.", "SRC-01;SRC-03"),
    "Egypt": ("Third country", "MEA", "Legal gate before export", "High", "Local privacy transfer assessment", "Assess data protection permits, banking secrecy, cybersecurity and accounting requirements.", "SRC-01;SRC-03"),
    "China": ("Third country", "Asia", "Regional landing zone pending legal approval", "Very High", "PIPL/CAC cross-border mechanism and data classification", "Classify personal/important data; assess security assessment, certification or standard contract and localisation triggers.", "SRC-01;SRC-03"),
    "Japan": ("Adequate third country", "Asia", "Centralise with transfer controls", "Medium", "EU adequacy and APPI cross-border transparency", "Validate APPI notice/records, accounting and financial-sector outsourcing requirements.", "SRC-01;SRC-02"),
    "South Korea": ("Adequate third country", "Asia", "Centralise with transfer controls", "Medium", "EU adequacy and PIPA overseas-transfer requirements", "Validate notice/consent exceptions, outsourcing, accounting and financial-sector rules.", "SRC-01;SRC-02"),
    "Singapore": ("Third country", "Asia", "Centralise with transfer controls", "Medium", "PDPA comparable-protection obligation", "Use contractual safeguards; validate MAS outsourcing requirements if a regulated entity is involved.", "SRC-01;SRC-03"),
    "India": ("Third country", "Asia", "Legal gate before export", "High", "DPDP transfer and sector assessment", "Check restricted destinations, RBI payment-data rules, banking outsourcing and local accounting requirements.", "SRC-01;SRC-03"),
    "Thailand": ("Third country", "Asia", "Legal gate before export", "High", "PDPA cross-border safeguard assessment", "Assess adequacy or appropriate safeguards and local accounting retention.", "SRC-01;SRC-03"),
    "Malaysia": ("Third country", "Asia", "Centralise with transfer controls", "Medium", "PDPA cross-border transfer conditions", "Document permitted transfer basis and validate financial-sector outsourcing and accounting requirements.", "SRC-01;SRC-03"),
    "Indonesia": ("Third country", "Asia", "Legal gate before export", "High", "PDP and electronic-system transfer assessment", "Assess notification/cooperation requirements, financial-sector localisation and accounting records.", "SRC-01;SRC-03"),
    "Vietnam": ("Third country", "Asia", "Regional landing zone pending legal approval", "Very High", "PDPD cross-border impact dossier and cybersecurity assessment", "Assess cross-border dossier, local copy/presence triggers, cybersecurity and financial-sector requirements.", "SRC-01;SRC-03"),
    "Hong Kong": ("Third country", "Asia", "Centralise with transfer controls", "Medium", "PDPO contractual and due-diligence controls", "Validate banking secrecy, outsourcing, accounting and any commenced cross-border provisions.", "SRC-01;SRC-03"),
}


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(name: str, rows: list[dict]) -> None:
    path = CSV_DIR / f"{name}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def build_tables() -> dict[str, list[dict]]:
    group_csv = TREASURY_ROOT / "Group_Wide" / "csv"
    dictionary = read_csv(group_csv / "data_dictionary.csv")
    entities = read_csv(group_csv / "entities.csv")
    fields_by_table: dict[str, list[str]] = {}
    for row in dictionary:
        fields_by_table.setdefault(row["table_name"], []).append(row["field_name"])

    assets = []
    for table_name, rule in ASSET_RULES.items():
        category, sensitivity, impact, personal, accounting, bank_conf, regulatory, trading, ifrs9, retention, placement = rule
        fields = fields_by_table.get(table_name, [])
        identifier_fields = [field for field in fields if any(token in field.lower() for token in ("id", "name", "counterparty", "approver", "beneficiary"))]
        assets.append({
            "asset_id": f"AST-{len(assets) + 1:03d}",
            "table_name": table_name,
            "data_category": category,
            "sensitivity": sensitivity,
            "confidentiality_impact": impact,
            "contains_personal_data": personal,
            "accounting_record": accounting,
            "bank_confidential": bank_conf,
            "regulatory_record": regulatory,
            "trading_or_derivative_record": trading,
            "ifrs9_evidence": ifrs9,
            "identifier_fields": ", ".join(identifier_fields) or "None identified",
            "baseline_retention": retention,
            "default_sweden_placement": placement,
            "agent_access": "Minimum necessary fields through governed views",
            "required_controls": "Encryption; RBAC; lineage; immutable audit; retention policy; export control",
            "source_ids": "SRC-01;SRC-04;SRC-05;SRC-06;SRC-07;SRC-11",
        })

    countries = []
    for country in sorted({row["country"] for row in entities}):
        entity_rows = [row for row in entities if row["country"] == country]
        zone, geography, decision, risk, transfer, notes, source_ids = JURISDICTIONS[country]
        countries.append({
            "country": country,
            "geography": geography,
            "entity_count": len(entity_rows),
            "functional_currencies": ", ".join(sorted({row["functional_currency"] for row in entity_rows})),
            "privacy_transfer_zone": zone,
            "preliminary_hosting_decision": decision,
            "cross_border_risk": risk,
            "personal_data_transfer_basis": transfer,
            "country_assessment_required": "Y" if risk in {"High", "Very High"} else "N",
            "regional_fabric_trigger": "Y" if decision.startswith("Regional landing") else "Conditional",
            "key_validation_questions": notes,
            "source_ids": source_ids,
            "owner": "Privacy + Legal + Local Finance + Security",
            "review_status": "Preliminary - legal validation required",
        })

    decisions = [
        {
            "decision_id": "DEC-01",
            "condition": "EEA entity data without a stricter local requirement",
            "recommended_pattern": "Fabric capacity and OneLake in Sweden Central",
            "regional_capacity": "No",
            "implementation": "Separate regional workspaces/domains; RBAC/RLS; Purview labels; private endpoints; immutable archive.",
        },
        {
            "decision_id": "DEC-02",
            "condition": "Adequate or moderate-risk third country with lawful export",
            "recommended_pattern": "Sweden Central after documented local assessment",
            "regional_capacity": "Usually no",
            "implementation": "Record transfer basis; contractual safeguards; remote-access controls; country-specific retention.",
        },
        {
            "decision_id": "DEC-03",
            "condition": "High-risk jurisdiction but export is permitted after formal assessment",
            "recommended_pattern": "Local source remains system of record; approved subset replicated to Sweden",
            "regional_capacity": "Maybe",
            "implementation": "Minimise/pseudonymise; exclude payroll and unnecessary identifiers; export approved treasury fields only.",
        },
        {
            "decision_id": "DEC-04",
            "condition": "Localisation, important-data, regulator, bank or contract restriction",
            "recommended_pattern": "Regional landing zone/capacity; publish approved aggregates to Sweden",
            "regional_capacity": "Yes",
            "implementation": "Keep raw/restricted records in-region; federate metadata; centralise only authorised aggregates or tokenised data.",
        },
        {
            "decision_id": "DEC-05",
            "condition": "Agent prompt contains Restricted or Very High impact data",
            "recommended_pattern": "Regional or EU Data Zone Foundry deployment; no Global deployment",
            "regional_capacity": "Independent of Fabric decision",
            "implementation": "No persistent agent state by default; redact identifiers; log tool actions, not full sensitive prompts.",
        },
        {
            "decision_id": "DEC-06",
            "condition": "BCDR requirement exceeds Sweden Central native Power BI capability",
            "recommended_pattern": "Document workload-specific recovery design and legal basis for replication region",
            "regional_capacity": "Possibly",
            "implementation": "Test restore/rebuild; define RTO/RPO; approve DR geography; track metadata and residual copies.",
        },
    ]

    controls = [
        ("CTL-01", "Data inventory", "Asset, field, purpose, owner, legal entity and country recorded", "All", "Purview catalog + classification register"),
        ("CTL-02", "Transfer register", "Exporter, importer, destination, access location and transfer mechanism recorded", "Personal data", "Privacy transfer register"),
        ("CTL-03", "Data minimisation", "Agents receive governed views rather than raw finance tables", "All agent access", "Fabric views + API contracts"),
        ("CTL-04", "Segregation of duties", "Proposal, approval and execution identities remain distinct", "Funding and trading", "Entra groups + workflow policy"),
        ("CTL-05", "Immutable evidence", "Trade, approval, regulatory and audit records protected from alteration", "Regulatory records", "WORM/immutable storage + hashes"),
        ("CTL-06", "Retention and legal hold", "Retention is assigned by record and jurisdiction; holds override deletion", "All records", "Purview retention + archive"),
        ("CTL-07", "DORA register", "Provider, subcontractor, function, location, criticality, RTO/RPO and exit plan maintained", "If DORA applies", "ICT third-party register"),
        ("CTL-08", "Resilience testing", "Restore, failover, dependency and exit tests performed and evidenced", "Critical treasury services", "BCDR runbooks + test evidence"),
        ("CTL-09", "EMIR validation", "Complete schema validation, reconciliation, rejection and correction workflow", "Reportable derivatives", "Regulatory reporting pipeline"),
        ("CTL-10", "MiFID II scope gate", "Legal determination records whether corporate treasury exemption applies", "Orders and trades", "Scope memorandum"),
        ("CTL-11", "IFRS 9 designation", "Hedge relationship documented at inception with effectiveness evidence", "Hedge-accounted trades", "Hedge accounting register"),
        ("CTL-12", "Swedish archive", "Accounting records remain readable, retrievable and reproducible for authorities", "Swedish accounting records", "Immutable archive + export procedure"),
        ("CTL-13", "Agent data boundary", "Prompt, grounding, state, telemetry and abuse-monitoring locations are approved", "AI services", "Foundry deployment policy"),
        ("CTL-14", "Human approval", "In-limit funding/hedges are auto-approved by delegated authority; external trades above thresholds and policy exceptions need the Treasurer", "L3 agent actions", "Policy engine (DA-LIMIT-01) + approval service"),
        ("CTL-15", "Country legal gate", "No production export from flagged countries before signed assessment", "High/Very High countries", "Deployment gate in CI/CD"),
    ]
    control_rows = [
        {"control_id": a, "control_domain": b, "control_requirement": c, "applies_to": d, "suggested_evidence": e}
        for a, b, c, d, e in controls
    ]

    gaps = [
        ("GAP-01", "EMIR", "Current synthetic EMIR table is illustrative, not the full EMIR REFIT/ISO 20022 field set.", "High", "Add lifecycle events, UPI, collateral, valuation, reporting responsibility, reconciliation and rejection handling."),
        ("GAP-02", "MiFID II", "Scope/exemption has not been legally determined and order/communication records are absent.", "High", "Obtain legal scope memorandum before claiming MiFID II compliance."),
        ("GAP-03", "DORA", "No ICT third-party register, criticality, subcontractor, incident, test or exit-plan data.", "High", "Add DORA register and operational-resilience evidence if any entity is in scope."),
        ("GAP-04", "GDPR", "No data-subject, purpose, lawful-basis, DPIA, retention or transfer-register tables.", "High", "Add privacy metadata and prevent unnecessary personal data entering prompts."),
        ("GAP-05", "Swedish accounting", "Synthetic records are not source vouchers or an immutable statutory archive.", "High", "Keep accounting system/archive authoritative; use Fabric as analytics unless archive controls are proven."),
        ("GAP-06", "IFRS 9", "No hedge designation, risk component, effectiveness, OCI/P&L or journal evidence.", "High", "Add a hedge-accounting subledger and inception documentation."),
        ("GAP-07", "Country localisation", "Country recommendations are preliminary and do not replace local legal advice.", "Very High", "Complete signed assessments for High/Very High countries before production export."),
        ("GAP-08", "Fabric metadata", "Multi-Geo does not place all tenant metadata in the capacity region.", "Medium", "Include metadata, credentials, screenshots, alerts and Purview scanning in the data-flow assessment."),
        ("GAP-09", "BCDR", "Sweden Central has a Power BI paired-region BCDR limitation.", "High", "Design and test workload-specific recovery; approve any replication geography."),
        ("GAP-10", "Foundry processing", "Global model deployments can process prompts outside the selected geography.", "High", "Use regional/EU Data Zone deployments for restricted treasury data."),
    ]
    gap_rows = [
        {"gap_id": a, "regulation_or_area": b, "current_gap": c, "risk": d, "required_action": e, "status": "Open"}
        for a, b, c, d, e in gaps
    ]

    return {
        "data_asset_classification": assets,
        "jurisdiction_register": countries,
        "hosting_decision_tree": decisions,
        "required_controls": control_rows,
        "compliance_gaps": gap_rows,
        "sources": SOURCES,
    }


def create_workbook(tables: dict[str, list[dict]]) -> Path:
    wb = Workbook()
    wb.remove(wb.active)
    readme = wb.create_sheet("README")
    readme_rows = [
        ["TREASURY REGULATORY DATA CLASSIFICATION", "PRELIMINARY - NOT LEGAL OR REGULATORY ADVICE"],
        ["As-of date", AS_OF],
        ["Purpose", "Classify the synthetic treasury estate and support a Sweden Central versus regional hosting decision."],
        ["Recommended default", "Sweden Central with separate regional workspaces; use a regional landing zone only after a documented country/data-class trigger."],
        ["Important limitation", "Country rows are screening decisions. Local privacy, banking, cybersecurity, accounting, tax and employment counsel must validate production use."],
        ["Data classes", "Corporate treasury; accounting; personal data; bank/payment; derivative/regulatory; locally regulated or important data."],
        ["Decision rule", "The strictest applicable combination of data type, legal entity, source country, contract, regulator and service data flow wins."],
        ["Agent rule", "Agents receive minimum necessary governed views; restricted identifiers should be redacted or tokenised before prompting."],
        ["Fabric caveat", "Capacity storage location does not mean all tenant metadata and processing remains in that region."],
        ["Foundry caveat", "Avoid Global deployments for restricted data when EU-only or regional processing is required."],
    ]
    for row in readme_rows:
        readme.append(row)
    readme.column_dimensions["A"].width = 24
    readme.column_dimensions["B"].width = 115
    readme.freeze_panes = "A2"
    readme["A1"].fill = PatternFill("solid", fgColor="1F4E78")
    readme["B1"].fill = PatternFill("solid", fgColor="C00000")
    for cell in readme[1]:
        cell.font = Font(name="Arial", bold=True, color="FFFFFF", size=14)
    for row in readme.iter_rows(min_row=2):
        row[0].font = Font(name="Arial", bold=True)
        row[1].font = Font(name="Arial", color="0000FF")
        row[1].alignment = Alignment(wrap_text=True, vertical="top")

    sheet_names = {
        "data_asset_classification": "Data Assets",
        "jurisdiction_register": "Jurisdictions",
        "hosting_decision_tree": "Hosting Decisions",
        "required_controls": "Required Controls",
        "compliance_gaps": "Compliance Gaps",
        "sources": "Sources",
    }
    for name, rows in tables.items():
        ws = wb.create_sheet(sheet_names[name])
        headers = list(rows[0])
        ws.append(headers)
        for row in rows:
            ws.append([row[h] for h in headers])
        ws.freeze_panes = "A2"
        for cell in ws[1]:
            cell.font = Font(name="Arial", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.font = Font(name="Arial", color="0000FF", size=9)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        for col_no, header in enumerate(headers, 1):
            width = max(13, len(header) + 2)
            for row_no in range(2, ws.max_row + 1):
                width = max(width, min(len(str(ws.cell(row_no, col_no).value or "")) + 2, 45))
            ws.column_dimensions[get_column_letter(col_no)].width = min(width, 45)
        ws.auto_filter.ref = ws.dimensions
        ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
        table = Table(displayName=f"tbl_{name}", ref=ref)
        table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(table)
        if name in {"data_asset_classification", "jurisdiction_register"}:
            source_col = headers.index("source_ids") + 1
            for row_no in range(2, ws.max_row + 1):
                ws.cell(row_no, source_col).comment = Comment(
                    "Source IDs resolve to the Sources sheet. Classification remains subject to legal validation.",
                    "GitHub Copilot",
                )

    path = OUT / "treasury_regulatory_data_classification.xlsx"
    with tempfile.TemporaryDirectory() as temp_dir:
        temporary_path = Path(temp_dir) / path.name
        wb.save(temporary_path)
        validation_wb = load_workbook(temporary_path, read_only=True, data_only=False)
        if len(validation_wb.sheetnames) != 7:
            raise ValueError("Workbook sheet validation failed")
        validation_wb.close()
        shutil.copyfile(temporary_path, path)
    return path


def main() -> None:
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    tables = build_tables()
    for name, rows in tables.items():
        write_csv(name, rows)
    workbook = create_workbook(tables)
    manifest = {
        "synthetic": True,
        "classification_as_of": AS_OF.isoformat(),
        "status": "Preliminary - legal validation required",
        "workbook": workbook.name,
        "tables": {name: len(rows) for name, rows in tables.items()},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
