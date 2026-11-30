"""Internal T+1 preparation records, derived from the durable PoV execution ledger."""

import datetime as dt
import hashlib
from decimal import Decimal

from lxml import etree

from .emir_schema import schema
from .execution import EMIR_SIMULATION_PROFILE, MATCHED, PARTIAL_FILL, add_business_days, simulate_confirmation

NS = "urn:iso:std:iso:20022:tech:xsd:auth.030.001.03"


def can_export(row: dict) -> bool:
    fill, instruction = row["confirmation"], row["instruction"]
    if (
        row["reconciliation_status"] not in (MATCHED, PARTIAL_FILL)
        or instruction.get("instrumentType") != "FxForward"
        or fill.get("executionId") != row["execution_id"]
        or fill.get("bankReference") != row["bank_reference"]
    ):
        return False
    if "emirSimulationProfile" in fill:
        return fill["emirSimulationProfile"] == EMIR_SIMULATION_PROFILE

    # Older confirmations have no profile marker. Require the exact legacy simulator output.
    timestamp = fill.get("confirmedAtUtc")
    if not isinstance(timestamp, str) or not timestamp.endswith("+00:00"):
        return False
    try:
        confirmed_at = dt.datetime.fromisoformat(timestamp)
        expected = simulate_confirmation(instruction, confirmed_at, confirmed_at, 0)
    except (KeyError, TypeError, ValueError):
        return False
    if expected is None:
        return False
    del expected["emirSimulationProfile"]
    return fill == expected


def preparation_record(row: dict) -> dict:
    instruction, fill = row["instruction"], row["confirmation"]
    trade_date = dt.date.fromisoformat(instruction["tradeDate"])
    due = add_business_days(trade_date, 1)
    if fill["executionId"] != row["execution_id"] or fill["bankReference"] != row["bank_reference"]:
        raise ValueError(f"Confirmation identifiers do not match {row['execution_id']}")
    return {
        "report_id": f"EMIR-POV-{row['execution_id']}",
        "proposal_id": row["proposal_id"],
        "execution_id": row["execution_id"],
        "entity_id": instruction["entityId"],
        "counterparty": fill["counterparty"],
        "bank_reference": fill["bankReference"],
        "instrument": instruction["instrumentType"],
        "trade_date": trade_date.isoformat(),
        "due_date": due.isoformat(),
        "confirmed_at": fill["confirmedAtUtc"],
        "fill_status": fill["status"],
        "confirmed_amount": str(Decimal(str(fill["amount"]))),
        "confirmed_currency": fill["currency"],
        "confirmed_value_date": fill["valueDate"],
        "reconciliation_status": row["reconciliation_status"],
        "reporting_owner": "Bank (PoV delegated reporting)",
        "filing_status": "No repository evidence in PoV",
        "reconciliation_evidence_uri": row["reconciliation_evidence_uri"],
        "xml_download_available": can_export(row),
    }


def _demo_lei(key: str) -> str:
    prefix = "POVS00" + hashlib.sha256(key.encode()).hexdigest()[:12].upper()
    digits = "".join(str(int(c, 36)) for c in prefix)
    return prefix + f"{98 - int(digits + '00') % 97:02d}"


def simulation_xml(row: dict) -> bytes:
    if not can_export(row):
        raise ValueError("ISO 20022 export requires a reconciled fill from the EMIR simulation profile.")
    report = preparation_record(row)
    instruction = row["instruction"]
    entity_lei = _demo_lei("entity:" + report["entity_id"])
    bank_lei = _demo_lei("bank:" + report["counterparty"])
    uti = bank_lei + hashlib.sha256(report["execution_id"].encode()).hexdigest()[:32].upper()
    confirmed_at = dt.datetime.fromisoformat(report["confirmed_at"])
    if confirmed_at.utcoffset() is None:
        raise ValueError("Simulated confirmation timestamp must include a UTC offset.")
    document = etree.Element(f"{{{NS}}}Document", nsmap={None: NS})
    document.addprevious(etree.Comment(" SYNTHETIC PoV data. NOT FOR FILING. ESMA XSD validation only. "))

    def put(parent, path, text=None, **attrs):
        for tag in path.split("/"):
            child = parent.find(f"{{{NS}}}{tag}")
            parent = child if child is not None else etree.SubElement(parent, f"{{{NS}}}{tag}")
        if text is not None:
            parent.text = text
        parent.attrib.update(attrs)
        return parent

    batch = put(document, "DerivsTradRpt")
    put(batch, "RptHdr/NbRcrds", "1")
    trade = put(batch, "TradData/Rpt/New")
    parties = put(trade, "CtrPtySpcfcData/CtrPty")
    reporting = put(parties, "RptgCtrPty")
    put(reporting, "Id/Lgl/Id/LEI", entity_lei)
    put(reporting, "Ntr/NFI/Sctr/Id", "C")
    put(reporting, "Ntr/NFI/ClrThrshld", "false")
    direction = put(reporting, "DrctnOrSd/Drctn")
    first, second = {"Buy": ("TAKE", "MAKE"), "Sell": ("MAKE", "TAKE")}[instruction["side"]]
    put(direction, "DrctnOfTheFrstLeg", first)
    put(direction, "DrctnOfTheScndLeg", second)
    put(parties, "OthrCtrPty/IdTp/Lgl/Id/LEI", bank_lei)
    put(parties, "OthrCtrPty/RptgOblgtn", "true")
    put(parties, "SubmitgAgt/LEI", bank_lei)
    put(parties, "NttyRspnsblForRpt/LEI", bank_lei)
    common = put(trade, "CmonTradData")
    contract = put(common, "CtrctData")
    put(contract, "CtrctTp", "FORW")
    put(contract, "AsstClss", "CURR")
    put(contract, "PdctClssfctn", "JFTXFP")
    put(contract, "DerivBasedOnCrptAsst", "false")
    tx = put(common, "TxData")
    put(tx, "TxId/UnqTxIdr", uti)
    put(tx, "CollPrtflCd/Prtfl/NoPrtfl", "NOAP")
    put(tx, "NtnlAmt/FrstLeg/Amt/Amt", format(Decimal(report["confirmed_amount"]), "f"), Ccy=report["confirmed_currency"])
    put(tx, "DlvryTp", "PHYS")
    put(tx, "ExctnTmStmp", confirmed_at.astimezone(dt.timezone.utc).isoformat())
    put(tx, "FctvDt", report["trade_date"])
    put(tx, "XprtnDt", report["confirmed_value_date"])
    put(tx, "SttlmDt", report["confirmed_value_date"])
    put(tx, "MstrAgrmt/Tp/Tp", "ISDA")
    put(tx, "DerivEvt/Tp", "TRAD")
    put(tx, "DerivEvt/TmStmp/Dt", report["trade_date"])
    put(tx, "TradClr/ClrSts/NonClrd/Rsn", "NORE")
    put(tx, "TradClr/IntraGrp", "false")
    put(trade, "Lvl", "TCTN")
    tree = document.getroottree()
    schema().assertValid(tree)
    return etree.tostring(tree, encoding="UTF-8", xml_declaration=True, pretty_print=True)
