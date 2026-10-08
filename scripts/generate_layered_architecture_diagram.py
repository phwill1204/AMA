import base64
import json
import os
import re
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "architecture"
AZURE_ICONS = "https://arch-center.azureedge.net/icons/Azure_Public_Service_Icons_V24.zip"
FABRIC_ICONS = "https://github.com/microsoft/fabric-samples/raw/refs/heads/main/docs-samples/Icons.zip"

W, H = 2000, 1590
AZURE_X, AZURE_Y, AZURE_W, AZURE_H = 190, 190, 1620, 1290
FONT = "Segoe UI, Arial, sans-serif"

COLORS = {
    "blue": ("#0078D4", "#EAF4FC"),
    "purple": ("#5C2D91", "#F4ECFA"),
    "green": ("#107C10", "#EAF7E8"),
    "orange": ("#F7630C", "#FFF4CE"),
    "teal": ("#008575", "#E5F6F4"),
    "gray": ("#605E5C", "#F3F2F1"),
    "red": ("#D13438", "#FDE7E9"),
}


def icon_cache():
    root = Path(tempfile.gettempdir()) / "treasury-azure-icons"
    azure = root / "azure"
    fabric = root / "fabric"
    root.mkdir(parents=True, exist_ok=True)
    for url, archive, target in (
        (AZURE_ICONS, root / "AzureIcons.zip", azure),
        (FABRIC_ICONS, root / "FabricIcons.zip", fabric),
    ):
        if not target.exists():
            urllib.request.urlretrieve(url, archive)
            with zipfile.ZipFile(archive) as zf:
                zf.extractall(target)
    return root


def find_icon(root, pattern, fabric=False):
    scope = root / ("fabric" if fabric else "azure")
    matches = sorted(
        p for p in scope.rglob("*.svg") if re.search(pattern, p.name, re.IGNORECASE)
    )
    if not matches:
        raise FileNotFoundError(f"Official icon not found: {pattern}")
    return matches[0]


def data_url(path):
    return "data:image/svg+xml;base64," + base64.b64encode(path.read_bytes()).decode()


def svg_href(path):
    return data_url(path)


def rect(x, y, w, h, stroke, fill, radius=12, width=2, dash=None):
    dashed = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{width}"{dashed}/>'
    )


def text(x, y, value, size=18, weight=400, anchor="start", color="#1B1A19"):
    lines = value.split("\n")
    spans = "".join(
        f'<tspan x="{x}" dy="{0 if i == 0 else int(size * 1.25)}">{escape(line)}</tspan>'
        for i, line in enumerate(lines)
    )
    return (
        f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}" fill="{color}">{spans}</text>'
    )


def arrow(x1, y1, x2, y2, color="#605E5C", dash=None, label=None, label_y=None):
    dashed = f' stroke-dasharray="{dash}"' if dash else ""
    out = (
        f'<path d="M{x1},{y1} L{x2},{y2}" fill="none" stroke="{color}" '
        f'stroke-width="2.5" marker-end="url(#arrow)"{dashed}/>'
    )
    if label:
        out += text((x1 + x2) / 2, label_y or ((y1 + y2) / 2 - 8), label, 14, 600, "middle")
    return out


def card(x, y, w, h, label, icon, tone="blue", subtitle=None):
    stroke, fill = COLORS[tone]
    out = [rect(x, y, w, h, stroke, fill, 10, 1.5)]
    out.append(f'<image href="{svg_href(icon)}" x="{x + 14}" y="{y + 16}" width="44" height="44"/>')
    out.append(text(x + 70, y + 33, label, 17, 600))
    if subtitle:
        out.append(text(x + 70, y + 57, subtitle, 13, 400, color="#605E5C"))
    return "".join(out)


def build_svg(icons):
    s = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        "<defs>",
        '<marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L9,3 z" fill="#605E5C"/></marker>',
        '<filter id="shadow" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="2" stdDeviation="3" flood-opacity=".13"/></filter>',
        "</defs>",
        '<rect width="100%" height="100%" fill="#FFFFFF"/>',
        text(42, 52, "Agentic Treasury Platform on Azure", 30, 700),
        text(42, 82, "Production reference architecture · Sweden Central primary · gated regional landing zones", 16, 400, color="#605E5C"),
        rect(42, 104, 1916, 62, "#0078D4", "#EAF4FC", 8, 1.5),
        text(1000, 142, "Agents analyse evidence and propose actions. Deterministic services validate, approve, execute and reconcile.", 20, 600, "middle"),
        rect(AZURE_X, AZURE_Y, AZURE_W, AZURE_H, "#0078D4", "transparent", 18, 3),
        text(AZURE_X + 20, AZURE_Y + 34, "Azure landing zone · Treasury production", 19, 700),
    ]

    layers = [
        ("Experience and decision layer", 235, 145, "blue"),
        ("Agentic intelligence layer", 400, 170, "purple"),
        ("Deterministic control and workflow layer", 590, 205, "green"),
        ("Data and analytical foundation · batch and real-time paths", 815, 310, "orange"),
        ("Integration, execution and reconciliation layer", 1145, 180, "teal"),
        ("Cross-cutting security, governance and operations", 1345, 105, "gray"),
    ]
    for name, y, h, tone in layers:
        stroke, _ = COLORS[tone]
        s.append(rect(220, y, 1560, h, stroke, "transparent", 12, 1.5))
        s.append(text(240, y + 29, name, 17, 700))

    s.extend(
        [
            card(300, 285, 300, 74, "Treasurer portal", icons["appgw"], "blue", "Approval, override and exception UX"),
            card(760, 285, 300, 74, "Same-day liquidity", icons["powerbi"], "blue", "Power BI with freshness indicators"),
            card(1220, 285, 300, 74, "Regulatory review", icons["purview"], "blue", "Evidence and submission review"),
            card(335, 460, 330, 82, "Foundry Agent Service", icons["foundry"], "purple", "Six stateless treasury agents"),
            card(835, 460, 330, 82, "Azure AI Search", icons["search"], "purple", "Policy and regulatory grounding"),
            card(1335, 460, 330, 82, "Fabric forecasting", icons["fabric"], "purple", "P10 / P50 / P90 and MLflow"),
            card(250, 665, 260, 82, "Agent tool APIM", icons["apim"], "green", "Proposal and policy APIs"),
            card(540, 665, 260, 82, "Container Apps", icons["containerapps"], "green", "Policy, RFQ and controls"),
            card(830, 665, 260, 82, "Workflow router", icons["containerapps"], "green", "Keyless approval routing"),
            card(1120, 665, 260, 82, "Service Bus", icons["servicebus"], "green", "Commands, events and DLQ"),
            card(1410, 665, 260, 82, "Azure SQL", icons["sql"], "green", "ACID workflow and limits"),
            card(250, 885, 260, 82, "Fabric Data Factory", icons["datafactory"], "orange", "Regional and source ingestion"),
            card(560, 885, 260, 82, "OneLake Lakehouse", icons["lakehouse"], "orange", "Bronze and Silver treasury data"),
            card(870, 885, 260, 82, "Warehouse + models", icons["warehouse"], "orange", "Gold, exposure and forecast"),
            card(1180, 885, 260, 82, "Immutable archive", icons["storage"], "orange", "Primary and approved EU copy"),
            card(1490, 885, 240, 82, "Knowledge store", icons["storage"], "orange", "Approved policy sources"),
            card(250, 995, 260, 82, "Eventstream", icons["eventstream"], "orange", "Intraday balances, FX ticks"),
            card(700, 995, 260, 82, "Eventhouse", icons["eventhouse"], "orange", "Live position, quotes, freshness"),
            card(1290, 995, 250, 82, "Activator", icons["rti"], "orange", "Freshness and limit alerts"),
            rect(1560, 995, 170, 82, "#605E5C", "#F3F2F1", 10, 1.5),
            text(1645, 1027, "Seconds: intraday", 14, 600, "middle"),
            text(1645, 1052, "Batch: authoritative", 14, 600, "middle"),
            card(300, 1210, 300, 82, "Execution APIM", icons["apim"], "teal", "Isolated RFQ and trade gateway"),
            card(690, 1210, 300, 82, "Execution adapters", icons["containerapps"], "teal", "Quote binding and SSI lookup"),
            card(1080, 1210, 300, 82, "Reconciliation", icons["containerapps"], "teal", "Confirmations, fills and breaks"),
            card(1470, 1210, 240, 82, "Regulatory validator", icons["purview"], "teal", "EMIR schemas and evidence"),
        ]
    )

    security = [
        (250, "Network", icons["vnet"]),
        (470, "Firewall + Private Link", icons["firewall"]),
        (760, "Managed identities", icons["identity"]),
        (1010, "Key Vault", icons["keyvault"]),
        (1225, "Purview", icons["purview"]),
        (1430, "Monitor + Sentinel", icons["sentinel"]),
    ]
    for x, label, icon in security:
        s.append(f'<image href="{svg_href(icon)}" x="{x}" y="1380" width="38" height="38"/>')
        s.append(text(x + 48, 1405, label, 14, 600))

    s.extend(
        [
            text(18, 240, "Authoritative\nsources", 17, 700),
            rect(12, 300, 160, 88, "#605E5C", "#F3F2F1", 10, 1.5),
            text(92, 332, "ERP · AR/AP", 16, 600, "middle"),
            text(92, 359, "Payroll · tax", 14, 400, "middle"),
            rect(12, 415, 160, 88, "#605E5C", "#F3F2F1", 10, 1.5),
            text(92, 447, "Banks · TMS", 16, 600, "middle"),
            text(92, 474, "Intraday feeds", 14, 400, "middle"),
            rect(12, 530, 160, 88, "#605E5C", "#F3F2F1", 10, 1.5),
            text(92, 562, "Market data", 16, 600, "middle"),
            text(92, 589, "Policy · regulation", 14, 400, "middle"),
            text(1820, 960, "Systems of\nrecord", 17, 700),
            rect(1825, 1030, 160, 88, "#605E5C", "#F3F2F1", 10, 1.5),
            text(1905, 1062, "TMS", 17, 700, "middle"),
            text(1905, 1089, "Positions · trades", 14, 400, "middle"),
            rect(1825, 1140, 160, 88, "#605E5C", "#F3F2F1", 10, 1.5),
            text(1905, 1172, "Banks · SWIFT", 17, 700, "middle"),
            text(1905, 1199, "RFQ · settlement", 14, 400, "middle"),
            rect(1825, 1250, 160, 88, "#605E5C", "#F3F2F1", 10, 1.5),
            text(1905, 1282, "Trade repository", 16, 700, "middle"),
            text(1905, 1309, "Regulatory receipt", 14, 400, "middle"),
            arrow(172, 458, 250, 916, label="governed ingestion", label_y=690),
            arrow(172, 574, 250, 1036, color="#F7630C", label="streaming events", label_y=830),
            arrow(510, 1036, 700, 1036, color="#F7630C"),
            arrow(960, 1036, 1290, 1036, color="#F7630C"),
            arrow(830, 1077, 840, 1210, color="#F7630C", label="live re-check", label_y=1150),
            arrow(380, 885, 480, 747),
            arrow(670, 885, 520, 542),
            arrow(1000, 885, 1500, 542),
            arrow(500, 542, 670, 665, label="typed proposal", label_y=600),
            arrow(1060, 542, 760, 665, dash="8 5"),
            arrow(450, 359, 760, 359, label="approve / review", label_y=345),
            arrow(940, 747, 450, 1210, label="approved command", label_y=870),
            arrow(1380, 1251, 1825, 1184, label="execute / report", label_y=1197),
            arrow(1825, 1100, 1240, 1210, dash="8 5", label="confirmations", label_y=1125),
            arrow(1170, 1210, 1100, 967, color="#008575", label="reconcile", label_y=1140),
            text(42, 1548, "Official Microsoft Azure and Fabric icons · Diagram source remains editable in Excalidraw", 13, 400, color="#605E5C"),
            "</svg>",
        ]
    )
    return "".join(s)


def ex_base(kind, element_id, x, y, w, h):
    return {
        "id": element_id,
        "type": kind,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "angle": 0,
        "strokeColor": "#000000",
        "backgroundColor": "transparent",
        "fillStyle": "solid",
        "strokeWidth": 1,
        "strokeStyle": "solid",
        "roughness": 0,
        "opacity": 100,
        "groupIds": [],
        "frameId": None,
        "roundness": {"type": 3} if kind == "rectangle" else None,
        "seed": abs(hash(element_id)) % 2147483647,
        "version": 1,
        "versionNonce": abs(hash(element_id + "-v")) % 2147483647,
        "isDeleted": False,
        "boundElements": [],
        "updated": 1,
        "link": None,
        "locked": False,
    }


def build_excalidraw(svg, icons):
    elements = []
    files = {}
    elements.append(
        {
            **ex_base("image", "full-layered-architecture", 0, 0, W, H),
            "fileId": "layered-architecture-svg",
            "status": "saved",
            "scale": [1, 1],
            "crop": None,
        }
    )
    files["layered-architecture-svg"] = {
        "mimeType": "image/svg+xml",
        "id": "layered-architecture-svg",
        "dataURL": "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode(),
        "created": 1,
        "lastRetrieved": 1,
    }
    return {
        "type": "excalidraw",
        "version": 2,
        "source": "https://aka.ms/excalidraw",
        "elements": elements,
        "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None},
        "files": files,
    }


def main():
    cache = icon_cache()
    icons = {
        "appgw": find_icon(cache, r"Application-Gateways\.svg$"),
        "powerbi": find_icon(cache, r"power_bi_48_color\.svg$", True),
        "purview": find_icon(cache, r"purview_48_color\.svg$", True),
        "foundry": find_icon(cache, r"Foundry-Agent-Service\.svg$"),
        "search": find_icon(cache, r"Cognitive-Search\.svg$"),
        "fabric": find_icon(cache, r"fabric_48_color\.svg$", True),
        "apim": find_icon(cache, r"API-Management-Services\.svg$"),
        "containerapps": find_icon(cache, r"Container-Apps-Environments\.svg$"),
        "servicebus": find_icon(cache, r"Azure-Service-Bus\.svg$"),
        "sql": find_icon(cache, r"SQL-Database\.svg$"),
        "datafactory": find_icon(cache, r"data_factory_48_color\.svg$", True),
        "lakehouse": find_icon(cache, r"lakehouse_48_item\.svg$", True),
        "warehouse": find_icon(cache, r"data_warehouse_48_color\.svg$", True),
        "storage": find_icon(cache, r"Storage-Accounts\.svg$"),
        "vnet": find_icon(cache, r"Virtual-Networks\.svg$"),
        "firewall": find_icon(cache, r"Firewalls\.svg$"),
        "identity": find_icon(cache, r"Entra-Managed-Identities\.svg$"),
        "keyvault": find_icon(cache, r"Key-Vaults\.svg$"),
        "sentinel": find_icon(cache, r"Azure-Sentinel\.svg$"),
        "eventstream": find_icon(cache, r"^eventstream_48_item\.svg$", True),
        "eventhouse": find_icon(cache, r"^event_house_48_item\.svg$", True),
        "rti": find_icon(cache, r"^real_time_intelligence_48_color\.svg$", True),
    }
    svg = build_svg(icons)
    OUT.mkdir(parents=True, exist_ok=True)
    svg_path = OUT / "treasury-agent-platform-layered.svg"
    excalidraw_path = OUT / "treasury-agent-platform-layered.excalidraw"
    svg_path.write_text(svg, encoding="utf-8")
    excalidraw_path.write_text(
        json.dumps(build_excalidraw(svg, icons), indent=2), encoding="utf-8"
    )
    print(svg_path)
    print(excalidraw_path)


if __name__ == "__main__":
    main()
