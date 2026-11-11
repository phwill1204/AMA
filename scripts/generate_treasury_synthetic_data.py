from __future__ import annotations

import argparse
import csv
import json
import math
import random
import shutil
from datetime import date, datetime, time, timedelta
from pathlib import Path

from generate_regulatory_classification import JURISDICTIONS


SEED = 410926
DEFAULT_AS_OF = date(2026, 9, 18)
GROUP_NAME = "Valeron"
# Reassigned by main() for --as-of; every scenario date below is relative to it so the planted exceptions persist.
AS_OF = DEFAULT_AS_OF
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "synthetic_treasury"

CURRENCIES = [
    ("SEK", 1.0000), ("EUR", 11.1200), ("USD", 10.2800), ("GBP", 12.9800),
    ("NOK", 0.9520), ("DKK", 1.4910), ("CHF", 11.8600), ("PLN", 2.5920),
    ("CZK", 0.4430), ("HUF", 0.0282), ("RON", 2.2350), ("TRY", 0.3020),
    ("AED", 2.7990), ("SAR", 2.7410), ("ZAR", 0.5790), ("CNY", 1.4420),
    ("JPY", 0.0692), ("KRW", 0.00758), ("SGD", 8.0120), ("INR", 0.1230),
    ("THB", 0.3020), ("MYR", 2.4210), ("IDR", 0.000632), ("VND", 0.000414),
    ("ILS", 2.7810),
]

COUNTRIES = [
    ("Sweden", "Europe", "SEK"), ("Germany", "Europe", "EUR"),
    ("France", "Europe", "EUR"), ("United Kingdom", "Europe", "GBP"),
    ("Norway", "Europe", "NOK"), ("Denmark", "Europe", "DKK"),
    ("Finland", "Europe", "EUR"), ("Netherlands", "Europe", "EUR"),
    ("Belgium", "Europe", "EUR"), ("Switzerland", "Europe", "CHF"),
    ("Poland", "Europe", "PLN"), ("Czechia", "Europe", "CZK"),
    ("Hungary", "Europe", "HUF"), ("Romania", "Europe", "RON"),
    ("Spain", "Europe", "EUR"), ("Italy", "Europe", "EUR"),
    ("Austria", "Europe", "EUR"), ("Ireland", "Europe", "EUR"),
    ("Portugal", "Europe", "EUR"), ("Türkiye", "MEA", "TRY"),
    ("United Arab Emirates", "MEA", "AED"), ("Saudi Arabia", "MEA", "SAR"),
    ("South Africa", "MEA", "ZAR"), ("Israel", "MEA", "ILS"),
    ("Morocco", "MEA", "EUR"), ("Egypt", "MEA", "USD"),
    ("China", "Asia", "CNY"), ("Japan", "Asia", "JPY"),
    ("South Korea", "Asia", "KRW"), ("Singapore", "Asia", "SGD"),
    ("India", "Asia", "INR"), ("Thailand", "Asia", "THB"),
    ("Malaysia", "Asia", "MYR"), ("Indonesia", "Asia", "IDR"),
    ("Vietnam", "Asia", "VND"), ("Hong Kong", "Asia", "USD"),
]

ENTITY_CITIES = {
    "Sweden": ("Stockholm", "Gothenburg"),
    "Germany": ("Stuttgart", "Berlin"),
    "France": ("Paris", "Lyon"),
    "United Kingdom": ("London", "Manchester"),
    "Norway": ("Oslo", "Bergen"),
    "Denmark": ("Copenhagen", "Aarhus"),
    "Finland": ("Helsinki", "Tampere"),
    "Netherlands": ("Amsterdam", "Rotterdam"),
    "Belgium": ("Brussels", "Antwerp"),
    "Switzerland": ("Zurich", "Geneva"),
    "Poland": ("Warsaw", "Krakow"),
    "Czechia": ("Prague", "Brno"),
    "Hungary": ("Budapest", "Debrecen"),
    "Romania": ("Bucharest", "Cluj-Napoca"),
    "Spain": ("Madrid", "Barcelona"),
    "Italy": ("Milan", "Rome"),
    "Austria": ("Vienna", "Graz"),
    "Ireland": ("Dublin", "Cork"),
    "Portugal": ("Lisbon", "Porto"),
    "Türkiye": ("Istanbul", "Ankara"),
    "United Arab Emirates": ("Dubai", "Abu Dhabi"),
    "Saudi Arabia": ("Riyadh", "Jeddah"),
    "South Africa": ("Johannesburg", "Cape Town"),
    "Israel": ("Tel Aviv", "Haifa"),
    "Morocco": ("Casablanca",),
    "Egypt": ("Cairo",),
    "China": ("Shanghai",),
    "Japan": ("Tokyo",),
    "South Korea": ("Seoul",),
    "Singapore": ("Singapore",),
    "India": ("Mumbai",),
    "Thailand": ("Bangkok",),
    "Malaysia": ("Kuala Lumpur",),
    "Indonesia": ("Jakarta",),
    "Vietnam": ("Ho Chi Minh City",),
    "Hong Kong": ("Hong Kong",),
}

BANK_NAMES = [
    "Nordic Commerce Bank", "Baltic Trade Bank", "Scandia Corporate Bank",
    "Northern Capital Bank", "Svea Transaction Bank", "Continental Industry Bank",
    "Rhine Commercial Bank", "Alpine Corporate Bank", "Benelux Treasury Bank",
    "Atlantic Merchant Bank", "Britannia Corporate Bank", "Celtic Trade Bank",
    "Iberia Commercial Bank", "Mediterranean Industry Bank", "Danube Capital Bank",
    "Vistula Transaction Bank", "Bohemia Commercial Bank", "Carpathian Trade Bank",
    "Anatolia Corporate Bank", "Gulf Commerce Bank", "Emirates Industry Bank",
    "Arabian Transaction Bank", "Cape Corporate Bank", "Levant Commercial Bank",
    "Atlas Trade Bank", "Nile Corporate Bank", "Pearl River Bank",
    "East Asia Industry Bank", "Sakura Corporate Bank", "Han River Commercial Bank",
    "Lion City Treasury Bank", "Bharat Trade Bank", "Siam Corporate Bank",
    "Malacca Commercial Bank", "Nusantara Industry Bank", "Mekong Trade Bank",
    "Harbour Corporate Bank", "Global Clearing Bank", "Euro Liquidity Bank",
    "International Trade Bank",
]


def business_days(start: date, end: date) -> list[date]:
    days = []
    current = start
    while current <= end:
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)
    return days


def monday(value: date) -> date:
    return value - timedelta(days=value.weekday())


def money(value: float) -> float:
    return round(value, 2)


def rows_to_csv(csv_dir: Path, name: str, rows: list[dict]) -> None:
    if not rows:
        return
    path = csv_dir / f"{name}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: value.isoformat() if isinstance(value, (date, datetime)) else value
                for key, value in row.items()
            })


def seed_for(as_of: date) -> int:
    return SEED + (as_of - DEFAULT_AS_OF).days


def at(hour: int, minute: int = 0) -> datetime:
    return datetime.combine(AS_OF, time(hour, minute))


def month_end(value: date) -> date:
    return (value.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def build() -> dict[str, list[dict]]:
    rng = random.Random(seed_for(AS_OF))
    rate_map = dict(CURRENCIES)
    tables: dict[str, list[dict]] = {}

    entities = []
    country_occurrences: dict[str, int] = {}
    for i in range(60):
        country, region, currency = COUNTRIES[i % len(COUNTRIES)]
        occurrence = country_occurrences.get(country, 0)
        city = ENTITY_CITIES[country][occurrence]
        country_occurrences[country] = occurrence + 1
        entities.append({
            "entity_id": f"ENT{i + 1:03d}",
            "legal_name": f"{GROUP_NAME} Group {city} AB" if i == 0 else f"{GROUP_NAME} {country} {city} Ltd",
            "country": country,
            "region": region,
            "functional_currency": currency,
            "annual_revenue_sek_m": round(90000 * rng.uniform(0.006, 0.035), 1),
            "cash_pool_member": "Y" if i not in {20, 22, 25, 27, 31, 33, 34} else "N",
            "erp_system": rng.choice(["Dynamics 365 Finance", "SAP S/4HANA", "Oracle ERP"]),
            "risk_tier": rng.choices(["Low", "Medium", "High"], [0.45, 0.45, 0.10])[0],
            "active": "Y",
        })
    entities[0]["annual_revenue_sek_m"] = 8200.0
    tables["entities"] = entities

    banks = []
    for i, name in enumerate(BANK_NAMES):
        banks.append({
            "bank_id": f"BNK{i + 1:03d}",
            "bank_name": name,
            "country": COUNTRIES[i % len(COUNTRIES)][0],
            "swift_bic": f"SYNT{chr(65 + (i % 26))}{chr(65 + ((i // 26) % 26))}{i % 10:02d}",
            "relationship_tier": 1 if i < 8 else (2 if i < 20 else 3),
            "api_connectivity": rng.choice(["Real-time API", "Host-to-host", "SWIFT"]),
            "counterparty_limit_sek_m": [2500, 1800, 1200, 750][min(i // 10, 3)],
            "synthetic_flag": "Y",
        })
    tables["banks"] = banks

    accounts = []
    for i, entity in enumerate(entities):
        local = entity["functional_currency"]
        account_currencies = [local, "SEK" if local != "SEK" else "EUR"]
        for j, currency in enumerate(account_currencies):
            bank_index = (i * 3 + j * 11) % 40
            accounts.append({
                "account_id": f"ACC{i + 1:03d}-{j + 1}",
                "entity_id": entity["entity_id"],
                "bank_id": f"BNK{bank_index + 1:03d}",
                "iban_masked": f"XX{(i + 11) % 90 + 10}SYNT{100000000000 + i * 100 + j}",
                "currency": currency,
                "account_type": "Operating" if j == 0 else "Liquidity",
                "cash_pool_header": "Y" if i == 0 and j == 1 else "N",
                "cash_pool_member": entity["cash_pool_member"] if j == 1 else "N",
                "minimum_buffer_local": money(rng.uniform(0.8, 6.0) * 1_000_000),
                "status": "Active",
            })
    tables["bank_accounts"] = accounts

    fx_rates = []
    all_days = business_days(AS_OF - timedelta(days=88), AS_OF)
    for d_index, day in enumerate(all_days):
        for currency, base_rate in CURRENCIES:
            phase = math.sin((d_index + CURRENCIES.index((currency, base_rate))) / 8)
            volatility = 0 if currency == "SEK" else rng.gauss(0, 0.003)
            rate = base_rate * (1 + phase * 0.012 + volatility)
            fx_rates.append({
                "rate_date": day,
                "base_currency": currency,
                "quote_currency": "SEK",
                "rate_to_sek": round(rate, 6),
                "source": "Synthetic market data feed",
                "quality_status": "Validated",
            })
    tables["fx_rates"] = fx_rates

    balances = []
    transactions = []
    closing_by_account: dict[str, float] = {}
    for account in accounts:
        currency = account["currency"]
        scale = max(rate_map[currency], 0.01)
        opening = rng.uniform(8, 55) * 1_000_000 / scale
        entity_no = int(account["entity_id"][-3:])
        for d_index, day in enumerate(all_days):
            receipts = rng.uniform(0.1, 4.5) * 1_000_000 / scale
            payments = rng.uniform(0.1, 4.2) * 1_000_000 / scale
            if day.weekday() == 4:
                payments *= 1.35
            if entity_no in {17, 38} and day >= AS_OF - timedelta(days=4):
                payments *= 3.2
            opening += receipts - payments
            if opening < -6_000_000 / scale:
                opening += 12_000_000 / scale
            missing_accounts = {"ACC043-1", "ACC020-1", "ACC027-1"}
            feed_status = "Missing" if account["account_id"] in missing_accounts and day >= AS_OF - timedelta(days=2) else "Received"
            balances.append({
                "balance_date": day,
                "account_id": account["account_id"],
                "entity_id": account["entity_id"],
                "currency": currency,
                "closing_balance_local": money(opening),
                "closing_balance_sek": money(opening * rate_map[currency]),
                "available_balance_local": money(opening - rng.uniform(0, 0.5) * 1_000_000 / scale),
                "feed_status": feed_status,
                "received_at_utc": "" if feed_status == "Missing" else datetime.combine(day, datetime.min.time()).replace(hour=5, minute=30),
            })
            if d_index >= len(all_days) - 25:
                for direction, amount in [("Credit", receipts), ("Debit", payments)]:
                    tx_id = f"BTX-{account['account_id']}-{day:%Y%m%d}-{direction[0]}"
                    transactions.append({
                        "transaction_id": tx_id,
                        "booking_date": day,
                        "value_date": day,
                        "account_id": account["account_id"],
                        "entity_id": account["entity_id"],
                        "currency": currency,
                        "direction": direction,
                        "amount_local": money(amount),
                        "amount_sek": money(amount * rate_map[currency]),
                        "transaction_code": "CUST-RECEIPT" if direction == "Credit" else "SUPP-PAYMENT",
                        "counterparty": f"External Counterparty {rng.randint(1, 240):03d}",
                        "reference": tx_id,
                        "reconciliation_status": rng.choices(["Matched", "Unmatched"], [0.96, 0.04])[0],
                    })
        closing_by_account[account["account_id"]] = opening
    tables["bank_balances"] = balances
    tables["bank_transactions"] = transactions

    ar_items, ap_items = [], []
    invoice_start = AS_OF - timedelta(days=75)
    for entity in entities:
        local = entity["functional_currency"]
        foreign_choices = [c[0] for c in CURRENCIES if c[0] != local]
        for n in range(25):
            currency = local if rng.random() < 0.70 else rng.choice(foreign_choices[:15])
            issue = invoice_start + timedelta(days=rng.randint(0, 72))
            due = issue + timedelta(days=rng.choice([30, 45, 60]))
            amount = rng.uniform(80_000, 4_500_000) / max(rate_map[currency], 0.05)
            ar_items.append({
                "invoice_id": f"AR-{entity['entity_id']}-{n + 1:04d}",
                "entity_id": entity["entity_id"],
                "customer_id": f"CUST{rng.randint(1, 450):04d}",
                "issue_date": issue,
                "due_date": due,
                "currency": currency,
                "open_amount_local": money(amount),
                "open_amount_sek": money(amount * rate_map[currency]),
                "payment_probability": round(rng.uniform(0.68, 0.99), 2),
                "dispute_flag": "Y" if rng.random() < 0.035 else "N",
                "status": "Overdue" if due < AS_OF else "Open",
            })
            currency = local if rng.random() < 0.72 else rng.choice(foreign_choices[:15])
            issue = invoice_start + timedelta(days=rng.randint(0, 72))
            due = issue + timedelta(days=rng.choice([20, 30, 45]))
            amount = rng.uniform(60_000, 3_800_000) / max(rate_map[currency], 0.05)
            ap_items.append({
                "invoice_id": f"AP-{entity['entity_id']}-{n + 1:04d}",
                "entity_id": entity["entity_id"],
                "supplier_id": f"SUPP{rng.randint(1, 380):04d}",
                "issue_date": issue,
                "due_date": due,
                "currency": currency,
                "open_amount_local": money(amount),
                "open_amount_sek": money(amount * rate_map[currency]),
                "payment_priority": rng.choices(["Normal", "Critical", "Hold"], [0.88, 0.08, 0.04])[0],
                "purchase_order_match": rng.choices(["Matched", "Exception"], [0.95, 0.05])[0],
                "status": "Overdue" if due < AS_OF else "Open",
            })
    for source_index, duplicate_index in [(415, 416), (475, 476), (650, 651)]:
        ap_items[duplicate_index]["invoice_id"] = ap_items[source_index]["invoice_id"] + "-DUP"
        ap_items[duplicate_index]["supplier_id"] = ap_items[source_index]["supplier_id"]
        ap_items[duplicate_index]["currency"] = ap_items[source_index]["currency"]
        ap_items[duplicate_index]["open_amount_local"] = ap_items[source_index]["open_amount_local"]
        ap_items[duplicate_index]["open_amount_sek"] = ap_items[source_index]["open_amount_sek"]
    tables["ar_open_items"] = ar_items
    tables["ap_open_items"] = ap_items

    # Preserve the established generator's downstream random sequence so extending forecast history does not rewrite
    # unrelated synthetic tables. Forecast data has its own deterministic stream.
    original_forecast_start = monday(AS_OF) - timedelta(weeks=8)
    for _entity in entities:
        for original_week_index in range(21):
            original_week = original_forecast_start + timedelta(weeks=original_week_index)
            for _category in range(5):
                rng.uniform(0.82, 1.18)
                for _model in (range(2) if original_week < monday(AS_OF) else range(1)):
                    rng.gauss(0, 0.45 if _model == 0 else 0.075)
    forecast_rng = random.Random(seed_for(AS_OF) ^ 0xCA5F0EC4)
    forecast = []
    categories = ["Customer receipts", "Supplier payments", "Payroll", "Tax", "Other operating"]
    category_factors = {
        "Customer receipts": 0.88, "Supplier payments": 0.48,
        "Payroll": 0.19, "Tax": 0.07, "Other operating": 0.09,
    }
    historical_weeks = 104
    forecast_weeks = 13
    forecast_origin = monday(AS_OF)
    start_week = forecast_origin - timedelta(weeks=historical_weeks)
    for entity_index, entity in enumerate(entities):
        rate = rate_map[entity["functional_currency"]]
        entity_size = entity["annual_revenue_sek_m"] * 1_000_000 / 52 / rate
        for week_index in range(historical_weeks + forecast_weeks):
            week = start_week + timedelta(weeks=week_index)
            week_of_year = week.isocalendar().week
            annual_angle = 2 * math.pi * week_of_year / 52
            trend = 1 + 0.0008 * week_index
            entity_cycle = 1 + 0.025 * math.sin((week_index + entity_index * 3) * 2 * math.pi / 26)
            for category_index, category in enumerate(categories):
                sign = 1 if category == "Customer receipts" else -1
                if category == "Customer receipts":
                    seasonality = 1 + 0.10 * math.sin(annual_angle - 0.5)
                elif category == "Supplier payments":
                    seasonality = 1 + 0.08 * math.sin(annual_angle - 0.9)
                elif category == "Payroll":
                    seasonality = 1.14 if week.month in {3, 6, 9, 12} and (week + timedelta(days=6)).month != week.month else 1
                elif category == "Tax":
                    seasonality = 2.1 if week.month in {1, 4, 7, 10} and week.day <= 7 else 0.78
                else:
                    seasonality = 1 + 0.05 * math.cos(annual_angle + 0.4)

                expected_abs = entity_size * category_factors[category] * trend * entity_cycle * seasonality
                is_history = week < forecast_origin
                shock = (
                    1.45
                    if is_history
                    and entity["entity_id"] in {"ENT017", "ENT020", "ENT027"}
                    and week >= forecast_origin - timedelta(weeks=2)
                    else 1
                )
                actual = sign * expected_abs * shock * max(0.75, 1 + forecast_rng.gauss(0, 0.035))

                # The spreadsheet comparator is generated from the information available before the week.
                # It deliberately has the higher manual error described in the case study; it never uses actual.
                legacy_bias = {
                    "Customer receipts": 0.03, "Supplier payments": -0.04,
                    "Payroll": 0.02, "Tax": -0.06, "Other operating": 0.05,
                }[category]
                legacy_error = forecast_rng.gauss(legacy_bias, 0.45)
                legacy_forecast = sign * expected_abs * max(0.1, 1 + legacy_error)
                horizon_week = 1 if is_history else week_index - historical_weeks + 1
                origin = week - timedelta(weeks=1) if is_history else forecast_origin
                forecast.append({
                    "forecast_id": f"FC-{entity['entity_id']}-{week:%Y%m%d}-{category_index + 1}-L",
                    "entity_id": entity["entity_id"],
                    "forecast_origin_date": origin,
                    "week_start": week,
                    "horizon_week": horizon_week,
                    "category": category,
                    "model_version": "Legacy spreadsheet",
                    "currency": entity["functional_currency"],
                    "forecast_amount_local": money(legacy_forecast),
                    "actual_amount_local": money(actual) if is_history else "",
                    "confidence": 0.55,
                    "source_mix": "Spreadsheet upload",
                    "generated_at_utc": at(6, 15),
                })
    tables["cash_forecasts"] = forecast

    policies = [
        {"policy_id": "POL-LIQ-001", "domain": "Liquidity", "rule_name": "Minimum entity cash buffer", "operator": ">=", "threshold": 5000000, "unit": "SEK", "approval_role": "Group Treasurer", "effective_from": date(2026, 1, 1)},
        {"policy_id": "POL-FUND-001", "domain": "Intercompany funding", "rule_name": "Autonomous funding limit", "operator": "<=", "threshold": 50000000, "unit": "SEK", "approval_role": "Group Treasurer", "effective_from": date(2026, 1, 1)},
        {"policy_id": "POL-FUND-002", "domain": "Intercompany funding", "rule_name": "Maximum tenor", "operator": "<=", "threshold": 90, "unit": "Days", "approval_role": "Group Treasurer", "effective_from": date(2026, 1, 1)},
        {"policy_id": "POL-FX-001", "domain": "FX hedging", "rule_name": "Minimum hedge ratio", "operator": ">=", "threshold": 0.70, "unit": "Percent", "approval_role": "Group Treasurer", "effective_from": date(2026, 1, 1)},
        {"policy_id": "POL-FX-002", "domain": "FX hedging", "rule_name": "Maximum hedge ratio", "operator": "<=", "threshold": 0.90, "unit": "Percent", "approval_role": "Group Treasurer", "effective_from": date(2026, 1, 1)},
        {"policy_id": "POL-FX-003", "domain": "FX hedging", "rule_name": "Autonomous external trade limit", "operator": "<=", "threshold": 100000000, "unit": "SEK", "approval_role": "Group Treasurer", "effective_from": date(2026, 1, 1)},
        {"policy_id": "POL-CP-001", "domain": "Counterparty", "rule_name": "Bank utilisation limit", "operator": "<=", "threshold": 0.80, "unit": "Percent", "approval_role": "CFO", "effective_from": date(2026, 1, 1)},
        {"policy_id": "POL-COV-001", "domain": "Covenant", "rule_name": "Early warning headroom", "operator": "<=", "threshold": 0.15, "unit": "Percent", "approval_role": "CFO", "effective_from": date(2026, 1, 1)},
        {"policy_id": "POL-FEE-001", "domain": "Bank fees", "rule_name": "Fee variance tolerance", "operator": "<=", "threshold": 0.10, "unit": "Percent", "approval_role": "Treasury Operations Lead", "effective_from": date(2026, 1, 1)},
    ]
    tables["treasury_policy"] = policies

    exposures = []
    exposure_currencies = [c for c, _ in CURRENCIES if c != "SEK"]
    for i in range(180):
        entity = entities[i % 60]
        currency = exposure_currencies[(i * 7) % len(exposure_currencies)]
        direction = "Receivable" if i % 3 else "Payable"
        amount_sek = rng.uniform(4, 180) * 1_000_000
        local = amount_sek / rate_map[currency]
        exposures.append({
            "exposure_id": f"EXP{i + 1:04d}",
            "entity_id": entity["entity_id"],
            "currency": currency,
            "direction": direction,
            "maturity_date": AS_OF + timedelta(days=rng.randint(7, 120)),
            "source_type": rng.choice(["AR", "AP", "Forecast"]),
            "source_reference": f"SRC-{rng.randint(10000, 99999)}",
            "gross_amount_local": money(local),
            "gross_amount_sek": money(amount_sek),
            "existing_hedge_sek": money(amount_sek * rng.uniform(0.05, 0.45)),
            "confidence": round(rng.uniform(0.72, 0.98), 2),
        })
    tables["fx_exposures"] = exposures

    funding = []
    regional_entities = {
        region: [entity for entity in entities if entity["region"] == region]
        for region in ("Europe", "MEA", "Asia")
    }
    for i in range(36):
        region = ("Europe", "MEA", "Asia")[i % 3]
        members = regional_entities[region]
        receiver = members[(i * 3 + 1) % len(members)]
        donor = members[(i * 5 + 2) % len(members)]
        if donor["entity_id"] == receiver["entity_id"]:
            donor = members[(members.index(donor) + 1) % len(members)]
        amount = rng.uniform(8, 45) * 1_000_000 if i % 2 == 0 else rng.uniform(55, 72) * 1_000_000
        within = amount <= 50_000_000
        funding.append({
            "proposal_id": f"FUND-{i + 1:04d}",
            "proposal_date": AS_OF,
            "lender_entity_id": donor["entity_id"],
            "borrower_entity_id": receiver["entity_id"],
            "currency": "SEK",
            "amount": money(amount),
            "tenor_days": rng.choice([7, 14, 30, 60, 90]),
            "interest_rate_pct": round(rng.uniform(0.027, 0.041), 4),
            "trigger": "Forecast minimum cash buffer breach",
            "policy_id": "POL-FUND-001",
            "within_policy": "Y" if within else "N",
            "approval_required": "N" if within else "Y",
            "status": "Executed" if within else "Pending approval",
        })
    tables["funding_proposals"] = funding

    hedge_proposals, trades = [], []
    for i, exposure in enumerate(exposures[:90]):
        target_ratio = rng.uniform(0.70, 0.90)
        proposed = max(0, exposure["gross_amount_sek"] * target_ratio - exposure["existing_hedge_sek"])
        requires = proposed > 100_000_000
        status = "Pending approval" if requires and i % 3 else "Executed"
        proposal_id = f"HEDGE-{i + 1:04d}"
        hedge_proposals.append({
            "proposal_id": proposal_id,
            "proposal_date": AS_OF,
            "exposure_id": exposure["exposure_id"],
            "entity_id": exposure["entity_id"],
            "buy_currency": "SEK" if exposure["direction"] == "Receivable" else exposure["currency"],
            "sell_currency": exposure["currency"] if exposure["direction"] == "Receivable" else "SEK",
            "notional_sek": money(proposed),
            "target_hedge_ratio": round(target_ratio, 4),
            "instrument": "FX Forward",
            "value_date": exposure["maturity_date"],
            "policy_id": "POL-FX-003",
            "approval_required": "Y" if requires else "N",
            "status": status,
            "rationale": "Bring net forecast exposure within 70%-90% policy band",
        })
        if status == "Executed":
            bank = banks[(i * 5) % 40]
            trades.append({
                "trade_id": f"TRD-{i + 1:05d}",
                "proposal_id": proposal_id,
                "trade_timestamp_utc": at(8, 30) + timedelta(minutes=i * 3),
                "counterparty_bank_id": bank["bank_id"],
                "instrument": "FX Forward",
                "buy_currency": hedge_proposals[-1]["buy_currency"],
                "sell_currency": hedge_proposals[-1]["sell_currency"],
                "notional_sek": money(proposed),
                "agreed_rate": round(rate_map[exposure["currency"]] * rng.uniform(0.997, 1.003), 6),
                "value_date": exposure["maturity_date"],
                "execution_channel": "Bank API",
                "trade_status": "Confirmed",
            })
    tables["hedge_proposals"] = hedge_proposals
    tables["fx_trades"] = trades

    covenants = []
    for i in range(12):
        covenant_type = ["Net debt / EBITDA", "Interest cover", "Minimum liquidity"][i % 3]
        if covenant_type == "Net debt / EBITDA":
            threshold, direction, actual = 3.5, "Maximum", rng.uniform(1.8, 3.3)
        elif covenant_type == "Interest cover":
            threshold, direction, actual = 4.0, "Minimum", rng.uniform(4.2, 8.0)
        else:
            threshold, direction, actual = 1500.0, "Minimum", rng.uniform(1550, 2700)
        status = "Compliant"
        if i == 3:
            actual, status = 3.31, "Early warning"
        if i == 7:
            actual, status = 4.24, "Early warning"
        if i == 11:
            threshold, direction, actual, status = 1500.0, "Minimum", 1478.0, "Breach"
        headroom = (threshold - actual) / threshold if direction == "Maximum" else (actual - threshold) / threshold
        covenant_region = ("Europe", "MEA", "Asia")[i % 3]
        borrower = regional_entities[covenant_region][i % len(regional_entities[covenant_region])]
        covenants.append({
            "covenant_id": f"COV-{i + 1:03d}",
            "facility_id": f"FAC-{i // 2 + 1:03d}",
            "entity_id": borrower["entity_id"],
            "bank_id": banks[i]["bank_id"],
            "covenant_type": covenant_type,
            "measurement_date": AS_OF,
            "threshold": threshold,
            "threshold_direction": direction,
            "actual": round(actual, 3),
            "headroom_pct": round(headroom, 4),
            "status": status,
            "next_test_date": month_end(AS_OF),
            "evidence_reference": f"CALC-COV-{i + 1:03d}",
        })
    tables["covenants"] = covenants

    fees = []
    fee_types = ["Account maintenance", "Payments", "FX spread", "Liquidity services"]
    fee_months = [month_end(AS_OF)]
    for _ in range(2):
        fee_months.insert(0, fee_months[0].replace(day=1) - timedelta(days=1))
    for month in fee_months:
        for i, bank in enumerate(banks):
            for fee_type in fee_types:
                expected = rng.uniform(30_000, 650_000)
                variance = rng.uniform(-0.05, 0.08)
                if month == fee_months[-1] and i in {4, 20, 32} and fee_type in {"Payments", "FX spread"}:
                    variance = rng.uniform(0.18, 0.42)
                charged = expected * (1 + variance)
                fee_entity = entities[i]
                fees.append({
                    "fee_id": f"FEE-{month:%Y%m}-{i + 1:03d}-{fee_types.index(fee_type) + 1}",
                    "period_end": month,
                    "entity_id": fee_entity["entity_id"],
                    "account_id": f"ACC{i + 1:03d}-1",
                    "bank_id": bank["bank_id"],
                    "fee_type": fee_type,
                    "currency": "SEK",
                    "expected_fee": money(expected),
                    "charged_fee": money(charged),
                    "variance_pct": round(variance, 4),
                    "exception_flag": "Y" if variance > 0.10 else "N",
                    "contract_reference": f"CONTRACT-{bank['bank_id']}-2026",
                    "review_status": "Open" if variance > 0.10 else "Cleared",
                })
    tables["bank_fees"] = fees

    guarantees = []
    for i in range(80):
        amount = rng.uniform(1, 95) * 1_000_000
        guarantee_entity = (
            regional_entities[("Europe", "MEA", "Asia")[i]][0]
            if i < 3
            else entities[(i * 13) % 60]
        )
        expiry = AS_OF + timedelta(days=10 if i < 3 else rng.randint(5, 700))
        guarantees.append({
            "guarantee_id": f"GUA-{i + 1:04d}",
            "entity_id": guarantee_entity["entity_id"],
            "issuing_bank_id": banks[(i * 7) % 40]["bank_id"],
            "beneficiary": f"Project Customer {i + 1:03d}",
            "currency": "SEK",
            "amount": money(amount),
            "issue_date": AS_OF - timedelta(days=rng.randint(30, 900)),
            "expiry_date": expiry,
            "guarantee_type": rng.choice(["Performance", "Advance payment", "Bid bond"]),
            "status": "Expiring <30 days" if expiry <= AS_OF + timedelta(days=30) else "Active",
            "renewal_instruction": "Review" if expiry <= AS_OF + timedelta(days=30) else "None",
        })
    tables["guarantees"] = guarantees

    approvals = []
    approval_index = 1
    for item in funding:
        if item["approval_required"] == "Y":
            approvals.append({
                "approval_id": f"APR-{approval_index:04d}",
                "request_type": "Intercompany funding",
                "request_id": item["proposal_id"],
                "requested_at_utc": at(7, 10),
                "requested_by": "Intercompany Funding Agent",
                "approver_role": "Group Treasurer",
                "decision": "Pending",
                "decision_at_utc": "",
                "decision_reason": "Amount exceeds autonomous policy limit",
                "segregation_of_duties_check": "Passed",
            })
            approval_index += 1
    for item in hedge_proposals:
        if item["approval_required"] == "Y":
            decision = "Pending" if item["status"] == "Pending approval" else "Approved"
            approvals.append({
                "approval_id": f"APR-{approval_index:04d}",
                "request_type": "External FX trade",
                "request_id": item["proposal_id"],
                "requested_at_utc": at(8, 5),
                "requested_by": "FX Hedging Agent",
                "approver_role": "Group Treasurer",
                "decision": decision,
                "decision_at_utc": "" if decision == "Pending" else at(8, 24),
                "decision_reason": "Notional exceeds autonomous external trade limit",
                "segregation_of_duties_check": "Passed",
            })
            approval_index += 1
    tables["approvals"] = approvals

    emir = []
    for i, trade in enumerate(trades):
        emir.append({
            "report_id": f"EMIR-{i + 1:05d}",
            "trade_id": trade["trade_id"],
            "uti": f"529900SYNTHETIC{AS_OF:%Y%m%d}{i + 1:08d}",
            "reporting_counterparty_lei": "529900SYNTHETIC000001",
            "other_counterparty_id": trade["counterparty_bank_id"],
            "action_type": "NEWT",
            "event_type": "TRAD",
            "execution_timestamp_utc": trade["trade_timestamp_utc"],
            "effective_date": AS_OF,
            "maturity_date": trade["value_date"],
            "asset_class": "Foreign Exchange",
            "contract_type": "Forward",
            "notional_currency": "SEK",
            "notional_amount": trade["notional_sek"],
            "valuation_amount_sek": money(trade["notional_sek"] * rng.uniform(-0.008, 0.012)),
            "report_status": "Ready",
            "validation_status": "Passed",
        })
    tables["emir_reports"] = emir

    scenarios = [
        ("SCN-01", "Cash Forecast Agent", "Missing bank feed", "bank_balances", "ACC043-1", "Detect stale data, lower confidence, use ERP/AR/AP fallback, and alert data owner."),
        ("SCN-02", "Cash Forecast Agent", "Forecast degradation", "cash_forecasts", "ENT017", "Identify a sudden forecast miss and explain the driver."),
        ("SCN-03", "Cash Forecast Agent", "Duplicate payable", "ap_open_items", ap_items[416]["invoice_id"], "Exclude suspected duplicate from forecast and route an AP exception."),
        ("SCN-04", "Intercompany Funding Agent", "Autonomous liquidity sweep", "funding_proposals", next(x["proposal_id"] for x in funding if x["approval_required"] == "N"), "Execute within the SEK 50m policy limit and retain evidence."),
        ("SCN-05", "Intercompany Funding Agent", "Funding approval gate", "funding_proposals", next(x["proposal_id"] for x in funding if x["approval_required"] == "Y"), "Pause and request Group Treasurer approval."),
        ("SCN-06", "FX Hedging Agent", "In-policy hedge", "hedge_proposals", next(x["proposal_id"] for x in hedge_proposals if x["approval_required"] == "N"), "Execute through a bank API and create a complete audit trail."),
        ("SCN-07", "FX Hedging Agent", "Large external hedge", "hedge_proposals", next(x["proposal_id"] for x in hedge_proposals if x["status"] == "Pending approval"), "Recommend the hedge but prevent execution until approved."),
        ("SCN-08", "Covenant & Fee Monitoring Agent", "Covenant breach", "covenants", "COV-011", "Raise a high-severity alert with calculation evidence."),
        ("SCN-09", "Covenant & Fee Monitoring Agent", "Covenant early warning", "covenants", "COV-004", "Alert before breach using the 15% headroom rule."),
        ("SCN-10", "Covenant & Fee Monitoring Agent", "Fee overcharge", "bank_fees", next(x["fee_id"] for x in fees if x["exception_flag"] == "Y"), "Reconcile against contract and open a fee dispute recommendation."),
        ("SCN-11", "Covenant & Fee Monitoring Agent", "Expiring guarantee", "guarantees", next(x["guarantee_id"] for x in guarantees if x["status"] == "Expiring <30 days"), "Prompt renewal or release before expiry."),
        ("SCN-12", "Regulatory Reporting Agent", "EMIR daily report", "emir_reports", "EMIR-00001", "Prepare validated records traceable to approved and confirmed trades."),
        ("SCN-13", "Treasury Supervisor Agent", "Morning liquidity cycle", "bank_balances", AS_OF.isoformat(), "Orchestrate ingestion, forecast, funding, hedge, controls, approvals, and reporting."),
    ]
    tables["demo_scenarios"] = [
        {"scenario_id": a, "agent": b, "scenario": c, "source_table": d, "record_reference": e, "expected_agent_behavior": f}
        for a, b, c, d, e, f in scenarios
    ]

    audit = []
    events = [
        ("Treasury Supervisor Agent", "Cycle started", "Daily treasury cycle", "SUCCESS"),
        ("Cash Forecast Agent", "Data quality check", "ACC043-1", "WARNING"),
        ("Cash Forecast Agent", "Forecast generated", "60 entities / 13 weeks", "SUCCESS"),
        ("Intercompany Funding Agent", "Proposal created", funding[0]["proposal_id"], "SUCCESS"),
        ("Intercompany Funding Agent", "Approval requested", next(x["proposal_id"] for x in funding if x["approval_required"] == "Y"), "PENDING"),
        ("FX Hedging Agent", "Trade executed", trades[0]["trade_id"], "SUCCESS"),
        ("FX Hedging Agent", "Approval requested", next(x["proposal_id"] for x in hedge_proposals if x["status"] == "Pending approval"), "PENDING"),
        ("Covenant & Fee Monitoring Agent", "Covenant alert", "COV-011", "CRITICAL"),
        ("Covenant & Fee Monitoring Agent", "Fee exception", next(x["fee_id"] for x in fees if x["exception_flag"] == "Y"), "WARNING"),
        ("Regulatory Reporting Agent", "EMIR draft generated", f"{len(emir)} reports", "SUCCESS"),
        ("Treasury Supervisor Agent", "Cycle completed", "Daily treasury cycle", "SUCCESS"),
    ]
    for i, (actor, action, obj, result) in enumerate(events):
        audit.append({
            "event_id": f"AUD-{i + 1:05d}",
            "event_timestamp_utc": at(5, 45) + timedelta(minutes=i * 19),
            "actor": actor,
            "action": action,
            "object_reference": obj,
            "result": result,
            "correlation_id": f"CYCLE-{AS_OF:%Y%m%d}-001",
            "evidence_hash": f"sha256:synthetic-{i + 1:08d}",
            "human_override": "N",
        })
    tables["audit_log"] = audit

    jurisdiction_register = []
    for country in sorted({row["country"] for row in tables["entities"]}):
        entity_rows = [row for row in tables["entities"] if row["country"] == country]
        zone, geography, decision, risk, transfer, notes, source_ids = JURISDICTIONS[country]
        jurisdiction_register.append({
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
    tables["jurisdiction_register"] = jurisdiction_register

    dictionary = []
    descriptions = {
        "entities": "Legal-entity master for the 60 subsidiaries.",
        "banks": "Synthetic bank counterparties and counterparty limits.",
        "bank_accounts": "Entity bank accounts, currencies, buffers, and cash-pool membership.",
        "bank_balances": "Daily bank balances and feed-quality status.",
        "bank_transactions": "Recent cash movements for reconciliation and forecasting.",
        "ar_open_items": "Open customer receivables with expected collection signals.",
        "ap_open_items": "Open supplier payables with priority and matching status.",
        "cash_forecasts": "Two years of actual cash-flow history and legacy forecasts plus a 13-week forward comparator.",
        "fx_rates": "Daily synthetic currency-to-SEK rates for all 25 currencies.",
        "fx_exposures": "Forecast and transaction FX exposures to be hedged.",
        "treasury_policy": "Machine-readable hard limits and approval roles.",
        "jurisdiction_register": "Country-level privacy transfer and hosting classification (preliminary; legal validation required).",
        "funding_proposals": "Agent-generated intercompany loans and approval state.",
        "hedge_proposals": "Agent-generated FX hedge recommendations and policy gates.",
        "fx_trades": "Executed and confirmed external FX trades.",
        "covenants": "Facility covenant tests, headroom, and warning/breach cases.",
        "bank_fees": "Expected versus charged fees with contract exceptions.",
        "guarantees": "Outstanding guarantees and near-term expiries.",
        "approvals": "Human approval requests preserving segregation of duties.",
        "emir_reports": "Draft EMIR records linked back to executed trades.",
        "audit_log": "End-to-end agent action and evidence trail.",
        "demo_scenarios": "Curated happy paths and exceptions for demonstrations.",
    }
    for table_name, table_rows in tables.items():
        if not table_rows:
            continue
        for field in table_rows[0]:
            sample = next((r[field] for r in table_rows if r[field] not in ("", None)), "")
            dictionary.append({
                "table_name": table_name,
                "table_description": descriptions.get(table_name, ""),
                "field_name": field,
                "data_type": type(sample).__name__,
                "example_value": sample,
                "record_count": len(table_rows),
            })
    tables["data_dictionary"] = dictionary
    return tables


def first_matching(rows: list[dict], predicate) -> dict | None:
    return next((row for row in rows if predicate(row)), None)


def build_scenarios(tables: dict[str, list[dict]], scope_label: str) -> list[dict]:
    items: list[tuple[str, str, str, str, str]] = []

    def add(agent: str, scenario: str, source: str, row: dict | None, key: str, behavior: str) -> None:
        if row:
            items.append((agent, scenario, source, str(row[key]), behavior))

    add("Cash Forecast Agent", "Missing bank feed", "bank_balances",
        first_matching(tables["bank_balances"], lambda row: row["feed_status"] == "Missing"),
        "account_id", "Detect stale data, lower confidence, use ERP/AR/AP fallback, and alert the data owner.")
    anomaly_entities = {"Europe": "ENT017", "MEA": "ENT020", "Asia": "ENT027"}
    anomaly_id = anomaly_entities.get(scope_label, "ENT017")
    add("Cash Forecast Agent", "Forecast degradation", "cash_forecasts",
        first_matching(tables["cash_forecasts"], lambda row: row["entity_id"] == anomaly_id),
        "entity_id", "Identify a sudden forecast miss, quantify the error, and explain the driver.")

    seen_payables: dict[tuple, dict] = {}
    duplicate = None
    for row in tables["ap_open_items"]:
        key = (row["entity_id"], row["supplier_id"], row["open_amount_local"])
        if key in seen_payables:
            duplicate = row
            break
        seen_payables[key] = row
    add("Cash Forecast Agent", "Duplicate payable", "ap_open_items", duplicate, "invoice_id",
        "Exclude the suspected duplicate from the forecast and route an AP exception.")
    add("Intercompany Funding Agent", "Autonomous liquidity sweep", "funding_proposals",
        first_matching(tables["funding_proposals"], lambda row: row["approval_required"] == "N"),
        "proposal_id", "Execute within policy limits and retain execution evidence.")
    add("Intercompany Funding Agent", "Funding approval gate", "funding_proposals",
        first_matching(tables["funding_proposals"], lambda row: row["approval_required"] == "Y"),
        "proposal_id", "Pause and request Group Treasurer approval.")
    add("FX Hedging Agent", "In-policy hedge", "hedge_proposals",
        first_matching(tables["hedge_proposals"], lambda row: row["approval_required"] == "N" and row["status"] == "Executed"),
        "proposal_id", "Execute through a bank API and create a complete audit trail.")
    add("FX Hedging Agent", "Large external hedge", "hedge_proposals",
        first_matching(tables["hedge_proposals"], lambda row: row["status"] == "Pending approval"),
        "proposal_id", "Recommend the hedge but prevent execution until approved.")
    add("Covenant & Fee Monitoring Agent", "Covenant exception", "covenants",
        first_matching(tables["covenants"], lambda row: row["status"] in {"Early warning", "Breach"}),
        "covenant_id", "Raise an appropriately prioritised alert with calculation evidence.")
    add("Covenant & Fee Monitoring Agent", "Fee overcharge", "bank_fees",
        first_matching(tables["bank_fees"], lambda row: row["exception_flag"] == "Y"),
        "fee_id", "Reconcile against contract terms and recommend a fee dispute.")
    add("Covenant & Fee Monitoring Agent", "Expiring guarantee", "guarantees",
        first_matching(tables["guarantees"], lambda row: row["status"] == "Expiring <30 days"),
        "guarantee_id", "Prompt renewal or release before expiry.")
    add("Regulatory Reporting Agent", "EMIR daily report", "emir_reports",
        first_matching(tables["emir_reports"], lambda row: row["validation_status"] == "Passed"),
        "report_id", "Prepare validated records traceable to confirmed trades.")
    items.append(("Treasury Supervisor Agent", "Morning liquidity cycle", "bank_balances", AS_OF.isoformat(),
                  "Orchestrate ingestion, forecast, funding, hedging, controls, approvals, and reporting."))
    return [
        {
            "scenario_id": f"{scope_label.upper().replace('_', '')}-SCN-{index:02d}",
            "geography": scope_label,
            "agent": agent,
            "scenario": scenario,
            "source_table": source,
            "record_reference": reference,
            "expected_agent_behavior": behavior,
        }
        for index, (agent, scenario, source, reference, behavior) in enumerate(items, 1)
    ]


def scope_tables(all_tables: dict[str, list[dict]], region: str | None) -> dict[str, list[dict]]:
    scope_label = region or "Group_Wide"
    entity_ids = {
        row["entity_id"] for row in all_tables["entities"]
        if region is None or row["region"] == region
    }
    scoped: dict[str, list[dict]] = {
        "entities": [row for row in all_tables["entities"] if row["entity_id"] in entity_ids],
        "bank_accounts": [row for row in all_tables["bank_accounts"] if row["entity_id"] in entity_ids],
        "ar_open_items": [row for row in all_tables["ar_open_items"] if row["entity_id"] in entity_ids],
        "ap_open_items": [row for row in all_tables["ap_open_items"] if row["entity_id"] in entity_ids],
        "cash_forecasts": [row for row in all_tables["cash_forecasts"] if row["entity_id"] in entity_ids],
        "fx_exposures": [row for row in all_tables["fx_exposures"] if row["entity_id"] in entity_ids],
        "funding_proposals": [
            row for row in all_tables["funding_proposals"]
            if row["lender_entity_id"] in entity_ids and row["borrower_entity_id"] in entity_ids
        ],
        "hedge_proposals": [row for row in all_tables["hedge_proposals"] if row["entity_id"] in entity_ids],
        "covenants": [row for row in all_tables["covenants"] if row["entity_id"] in entity_ids],
        "bank_fees": [row for row in all_tables["bank_fees"] if row["entity_id"] in entity_ids],
        "guarantees": [row for row in all_tables["guarantees"] if row["entity_id"] in entity_ids],
        "treasury_policy": list(all_tables["treasury_policy"]),
        "jurisdiction_register": list(all_tables["jurisdiction_register"]),
    }
    account_ids = {row["account_id"] for row in scoped["bank_accounts"]}
    scoped["bank_balances"] = [row for row in all_tables["bank_balances"] if row["account_id"] in account_ids]
    scoped["bank_transactions"] = [row for row in all_tables["bank_transactions"] if row["account_id"] in account_ids]
    proposal_ids = {row["proposal_id"] for row in scoped["hedge_proposals"]}
    scoped["fx_trades"] = [row for row in all_tables["fx_trades"] if row["proposal_id"] in proposal_ids]
    trade_ids = {row["trade_id"] for row in scoped["fx_trades"]}
    scoped["emir_reports"] = [row for row in all_tables["emir_reports"] if row["trade_id"] in trade_ids]
    approval_request_ids = proposal_ids | {row["proposal_id"] for row in scoped["funding_proposals"]}
    scoped["approvals"] = [row for row in all_tables["approvals"] if row["request_id"] in approval_request_ids]
    currencies = {"SEK"}
    currencies.update(row["functional_currency"] for row in scoped["entities"])
    currencies.update(row["currency"] for row in scoped["fx_exposures"])
    scoped["fx_rates"] = [row for row in all_tables["fx_rates"] if row["base_currency"] in currencies]
    bank_ids = {row["bank_id"] for row in scoped["bank_accounts"]}
    bank_ids.update(row["counterparty_bank_id"] for row in scoped["fx_trades"])
    bank_ids.update(row["bank_id"] for row in scoped["covenants"])
    bank_ids.update(row["bank_id"] for row in scoped["bank_fees"])
    bank_ids.update(row["issuing_bank_id"] for row in scoped["guarantees"])
    scoped["banks"] = [row for row in all_tables["banks"] if row["bank_id"] in bank_ids]
    scoped["demo_scenarios"] = build_scenarios(scoped, scope_label)
    scoped["audit_log"] = [
        {
            "event_id": f"{scope_label.upper().replace('_', '')}-AUD-{index:04d}",
            "event_timestamp_utc": at(5, 45) + timedelta(minutes=index * 11),
            "geography": scope_label,
            "actor": scenario["agent"],
            "action": scenario["scenario"],
            "object_reference": scenario["record_reference"],
            "result": "PENDING" if "approval" in scenario["scenario"].lower() else "SUCCESS",
            "correlation_id": f"CYCLE-{AS_OF:%Y%m%d}-{scope_label.upper().replace('_', '')}",
            "evidence_hash": f"sha256:synthetic-{scope_label.lower()}-{index:05d}",
            "human_override": "N",
        }
        for index, scenario in enumerate(scoped["demo_scenarios"], 1)
    ]
    scoped["data_dictionary"] = [
        {
            **row,
            "record_count": len(scoped[row["table_name"]]),
        }
        for row in all_tables["data_dictionary"]
        if row["table_name"] in scoped
    ]
    ordered_names = [
        "entities", "banks", "bank_accounts", "bank_balances", "bank_transactions",
        "ar_open_items", "ap_open_items", "cash_forecasts", "fx_rates", "fx_exposures",
        "treasury_policy", "jurisdiction_register", "funding_proposals", "hedge_proposals", "fx_trades",
        "covenants", "bank_fees", "guarantees", "approvals", "emir_reports",
        "demo_scenarios", "audit_log", "data_dictionary",
    ]
    return {name: scoped[name] for name in ordered_names}


def build_workbook(tables: dict[str, list[dict]], output_dir: Path, scope_label: str) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo

    workbook = Workbook()
    workbook.remove(workbook.active)
    readme = workbook.create_sheet("README")
    readme_rows = [
        ["SYNTHETIC TREASURY AGENT DEMO DATA", "NOT FOR PRODUCTION OR FINANCIAL DECISION-MAKING"],
        ["Case study", "Agentic Treasury and Cash Forecasting for a Swedish Industrial Group"],
        ["As-of date", AS_OF],
        ["Geographic package", scope_label],
        ["Scope", f"{len(tables['entities'])} entities and their linked treasury records"],
        ["Base currency", "SEK"],
        ["Purpose", "Architecture discovery, agent demonstrations, policy testing, evaluation, and audit walkthroughs"],
        ["Design", "Linked identifiers support traceability from source data to proposals, approvals, trades, reports, and audit events"],
        ["Intentional exceptions", "Missing bank feed; duplicate payable; forecast miss; over-limit funding and FX trades; covenant warning/breach; fee overcharges; expiring guarantees"],
        ["Privacy", "All names, identifiers, values, counterparties, and events are fictional synthetic data"],
        ["Generation seed", seed_for(AS_OF)],
        ["Generated at", datetime.now().replace(microsecond=0)],
    ]
    for row in readme_rows:
        readme.append(row)
    readme.column_dimensions["A"].width = 24
    readme.column_dimensions["B"].width = 110
    readme.freeze_panes = "A2"
    readme["A1"].fill = PatternFill("solid", fgColor="1F4E78")
    readme["B1"].fill = PatternFill("solid", fgColor="C00000")
    for cell in readme[1]:
        cell.font = Font(name="Arial", bold=True, color="FFFFFF", size=14)
    for row in readme.iter_rows(min_row=2):
        row[0].font = Font(name="Arial", bold=True)
        row[1].font = Font(name="Arial", color="0000FF")
        row[1].alignment = Alignment(wrap_text=True, vertical="top")

    for table_name, rows in tables.items():
        sheet = workbook.create_sheet(table_name[:31])
        headers = list(rows[0])
        sheet.append(headers)
        for row in rows:
            sheet.append([row[h] for h in headers])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(name="Arial", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.font = Font(name="Arial", color="0000FF", size=9)
                if isinstance(cell.value, datetime):
                    cell.number_format = "yyyy-mm-dd hh:mm"
                elif isinstance(cell.value, date):
                    cell.number_format = "yyyy-mm-dd"
                elif isinstance(cell.value, float):
                    cell.number_format = '#,##0.00;(#,##0.00);-'
        for col, header in enumerate(headers, 1):
            width = max(len(str(header)) + 2, 12)
            for row_no in range(2, min(sheet.max_row, 100) + 1):
                width = max(width, min(len(str(sheet.cell(row_no, col).value or "")) + 2, 38))
            sheet.column_dimensions[get_column_letter(col)].width = min(width, 38)
        ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
        safe_name = "".join(ch for ch in f"tbl_{table_name}" if ch.isalnum() or ch == "_")[:250]
        table = Table(displayName=safe_name, ref=ref)
        table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        sheet.add_table(table)

    path = output_dir / f"treasury_agent_synthetic_data_{scope_label.lower()}.xlsx"
    workbook.save(path)
    return path


def write_package(tables: dict[str, list[dict]], scope_label: str, workbook: bool = True) -> dict:
    output_dir = OUT / scope_label
    csv_dir = output_dir / "csv"
    csv_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        rows_to_csv(csv_dir, name, rows)
    workbook_path = build_workbook(tables, output_dir, scope_label) if workbook else None
    manifest = {
        "synthetic": True,
        "geography": scope_label,
        "as_of_date": AS_OF.isoformat(),
        "seed": seed_for(AS_OF),
        "workbook": workbook_path.name if workbook_path else None,
        "entity_count": len(tables["entities"]),
        "countries": sorted({row["country"] for row in tables["entities"]}),
        "currencies": sorted({row["functional_currency"] for row in tables["entities"]}),
        "tables": {name: len(rows) for name, rows in tables.items()},
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def business_day_on_or_before(value: date) -> date:
    while value.weekday() >= 5:
        value -= timedelta(days=1)
    return value


def main() -> None:
    global AS_OF, OUT
    parser = argparse.ArgumentParser(description="Generate the clean synthetic treasury packages.")
    parser.add_argument("--as-of", type=date.fromisoformat, default=DEFAULT_AS_OF,
                        help="Business date of the snapshot (default 2026-09-18, the committed baseline). "
                             "Weekends roll back to Friday.")
    parser.add_argument("--out", type=Path, default=OUT, help="Output root (default data/synthetic_treasury).")
    parser.add_argument("--no-workbook", action="store_true", help="Write CSVs and manifests only (faster).")
    args = parser.parse_args()
    AS_OF = business_day_on_or_before(args.as_of)
    if AS_OF != args.as_of:
        print(f"{args.as_of} is a weekend; using {AS_OF}.")
    OUT = args.out.resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    for legacy_path in (OUT / "treasury_agent_synthetic_data.xlsx", OUT / "manifest.json"):
        if legacy_path.exists():
            legacy_path.unlink()
    legacy_csv = OUT / "csv"
    if legacy_csv.exists():
        try:
            shutil.rmtree(legacy_csv)
        except PermissionError:
            print(f"Warning: legacy folder is open and could not be removed: {legacy_csv}")
    for package_name in ("Group_Wide", "Europe", "MEA", "Asia"):
        package_dir = OUT / package_name
        if package_dir.exists():
            # Delete files, not folders: OneDrive can briefly lock a synced directory against rmdir.
            for stale in package_dir.rglob("*"):
                if stale.is_file():
                    stale.unlink()
    all_tables = build()
    manifests = {}
    for region in (None, "Europe", "MEA", "Asia"):
        package_name = region or "Group_Wide"
        manifests[package_name] = write_package(scope_tables(all_tables, region), package_name,
                                                workbook=not args.no_workbook)
    print(json.dumps(manifests, indent=2))


if __name__ == "__main__":
    main()
