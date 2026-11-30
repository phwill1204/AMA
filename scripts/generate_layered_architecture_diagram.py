import base64
import hashlib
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

W, H = 2160, 1180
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
        if not any(target.rglob("*.svg")):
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


GREEN = "#13A538"
BLUE = "#0F6CBD"
ORANGE = "#F7630C"
TEAL_TEXT = "#0B6A53"
PANEL_STROKE = "#E3E3E8"


def poly(points, color=BLUE, dash=None, width=3, start=False, end=True):
    d = "M" + " L".join(f"{x},{y}" for x, y in points)
    dashed = f' stroke-dasharray="{dash}"' if dash else ""
    key = {GREEN: "g", BLUE: "b", ORANGE: "o"}.get(color, "k")
    ms = f' marker-start="url(#s-{key})"' if start else ""
    me = f' marker-end="url(#e-{key})"' if end else ""
    return (
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
        f'stroke-linejoin="round"{dashed}{ms}{me}/>'
    )


def img(icon, x, y, size):
    return f'<image href="{svg_href(icon)}" x="{x}" y="{y}" width="{size}" height="{size}"/>'


def tile(cx, y, icon, label, size=84):
    out = [
        rect(cx - size / 2 + 3, y + 4, size, size, "none", "#D6D6DC", 12, 0),
        rect(cx - size / 2, y, size, size, "#C8C8D0", "#FFFFFF", 12, 1.2),
        img(icon, cx - 26, y + size / 2 - 26, 52),
        text(cx, y + size + 26, label, 17, 400, "middle", "#323130"),
    ]
    return "".join(out)


def small_tile(cx, y, icon, label, size=64, color=TEAL_TEXT):
    return "".join(
        [
            rect(cx - size / 2 + 2, y + 3, size, size, "none", "#C9D6E2", 10, 0),
            rect(cx - size / 2, y, size, size, "#BFD3E6", "#FFFFFF", 10, 1.2),
            img(icon, cx - 20, y + size / 2 - 20, 40),
            text(cx, y + size + 24, label, 15, 600, "middle", color),
        ]
    )


def pill(x, y, w, h, icon, label, stroke, color):
    return "".join(
        [
            rect(x, y, w, h, stroke, "#FFFFFF", h / 2, 3),
            img(icon, x + 16, y + (h - 34) / 2, 34),
            text(x + 60, y + h / 2 + 8, label, 24, 600, "start", color),
        ]
    )


def glyph(kind, cx, cy, color):
    s = 23
    x0, y0 = cx - s, cy - s
    if kind == "ledger":
        return (
            f'<rect x="{x0 + 4}" y="{y0 + 6}" width="38" height="34" rx="4" fill="#FFFFFF" stroke="{color}" stroke-width="3"/>'
            f'<path d="M{x0 + 4},{y0 + 16} H{x0 + 42} M{x0 + 4},{y0 + 26} H{x0 + 42} M{x0 + 18},{y0 + 6} V{y0 + 40}" stroke="{color}" stroke-width="2.5"/>'
        )
    if kind == "invoice":
        return (
            f'<path d="M{x0 + 8},{y0 + 2} H{x0 + 30} L{x0 + 40},{y0 + 12} V{y0 + 44} H{x0 + 8} Z" fill="#FFFFFF" stroke="{color}" stroke-width="3" stroke-linejoin="round"/>'
            f'<text x="{cx}" y="{cy + 10}" font-family="{FONT}" font-size="20" font-weight="700" text-anchor="middle" fill="{color}">€</text>'
        )
    if kind == "bank":
        cols = "".join(
            f'<rect x="{x0 + 9 + i * 10}" y="{y0 + 18}" width="5" height="18" fill="{color}"/>' for i in range(4)
        )
        return (
            f'<path d="M{x0 + 3},{y0 + 15} L{cx},{y0 + 2} L{x0 + 43},{y0 + 15} Z" fill="{color}"/>'
            f'{cols}<rect x="{x0 + 3}" y="{y0 + 38}" width="40" height="6" fill="{color}"/>'
        )
    if kind == "chart":
        return (
            f'<path d="M{x0 + 4},{y0 + 4} V{y0 + 42} H{x0 + 44}" fill="none" stroke="{color}" stroke-width="3"/>'
            f'<path d="M{x0 + 8},{y0 + 34} L{x0 + 18},{y0 + 22} L{x0 + 28},{y0 + 28} L{x0 + 42},{y0 + 10}" fill="none" stroke="{color}" stroke-width="3.5" stroke-linejoin="round"/>'
        )
    if kind == "waves":
        arcs = "".join(
            f'<path d="M{cx - r * 0.7},{cy - r * 0.7} A{r},{r} 0 0 0 {cx - r * 0.7},{cy + r * 0.7} '
            f'M{cx + r * 0.7},{cy - r * 0.7} A{r},{r} 0 0 1 {cx + r * 0.7},{cy + r * 0.7}" '
            f'fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round" opacity="{1 - i * 0.25}"/>'
            for i, r in enumerate((10, 16, 22))
        )
        return f'<circle cx="{cx}" cy="{cy}" r="5" fill="{color}"/>{arcs}'
    if kind == "fx":
        return (
            f'<circle cx="{cx}" cy="{cy}" r="21" fill="#FFFFFF" stroke="{color}" stroke-width="3"/>'
            f'<text x="{cx}" y="{cy + 7}" font-family="{FONT}" font-size="18" font-weight="700" text-anchor="middle" fill="{color}">FX</text>'
        )
    if kind == "events":
        return (
            f'<path d="M{cx + 4},{y0 + 2} L{x0 + 10},{cy + 3} H{cx} L{cx - 4},{y0 + 44} L{x0 + 38},{cy - 3} H{cx} Z" '
            f'fill="{color}" stroke="{color}" stroke-width="1.5" stroke-linejoin="round"/>'
        )
    if kind == "mandate":
        return (
            f'<path d="M{x0 + 8},{y0 + 2} H{x0 + 30} L{x0 + 40},{y0 + 12} V{y0 + 44} H{x0 + 8} Z" fill="#FFFFFF" stroke="{color}" stroke-width="3" stroke-linejoin="round"/>'
            f'<path d="M{x0 + 14},{y0 + 20} H{x0 + 34} M{x0 + 14},{y0 + 28} H{x0 + 34} M{x0 + 14},{y0 + 36} H{x0 + 26}" stroke="{color}" stroke-width="2.5"/>'
        )
    if kind == "rules":
        return (
            f'<path d="M{x0 + 8},{y0 + 2} H{x0 + 30} L{x0 + 40},{y0 + 12} V{y0 + 44} H{x0 + 8} Z" fill="#FFFFFF" stroke="{color}" stroke-width="3" stroke-linejoin="round"/>'
            f'<path d="M{x0 + 15},{cy + 2} L{x0 + 22},{cy + 9} L{x0 + 34},{cy - 6}" fill="none" stroke="{color}" stroke-width="3.5" stroke-linecap="round"/>'
        )
    raise ValueError(kind)


def source(cx, kind, color, label, icons=None):
    top = 848
    if kind == "people":
        g = img(icons["users"], cx - 23, top + 4, 46)
    else:
        g = glyph(kind, cx, top + 27, color)
    return g + text(cx, top + 78, label, 14, 400, "middle", TEAL_TEXT)


def group(x, w, caption):
    return rect(x, 840, w, 132, GREEN, "#FFFFFF", 8, 2.2, "9 6") + text(
        x + w / 2, 993, caption, 16, 600, "middle", "#1B3A57"
    )


def brand_tile(cx, y, letter, fill):
    return (
        f'<rect x="{cx - 28}" y="{y}" width="56" height="56" rx="12" fill="{fill}"/>'
        f'<text x="{cx}" y="{y + 39}" font-family="{FONT}" font-size="30" font-weight="700" text-anchor="middle" fill="#FFFFFF">{letter}</text>'
    )


def build_svg(icons):
    markers = "".join(
        f'<marker id="e-{k}" markerWidth="10" markerHeight="10" refX="8" refY="4" orient="auto" markerUnits="userSpaceOnUse">'
        f'<path d="M0,0 L9,4 L0,8 z" fill="{c}"/></marker>'
        f'<marker id="s-{k}" markerWidth="10" markerHeight="10" refX="1" refY="4" orient="auto" markerUnits="userSpaceOnUse">'
        f'<path d="M9,0 L0,4 L9,8 z" fill="{c}"/></marker>'
        for k, c in (("g", GREEN), ("b", BLUE), ("o", ORANGE), ("k", "#605E5C"))
    )
    s = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f"<defs>{markers}</defs>",
        rect(0, 0, W, H, "none", "#F6F6FA", 0, 0),
        # Title
        rect(22, 16, 150, 58, "#2BAA8C", "#FFFFFF", 29, 3),
        img(icons["fabric"], 38, 28, 34),
        img(icons["foundry"], 80, 28, 34),
        img(icons["rti"], 122, 28, 34),
        text(190, 45, "Agentic Treasury Platform Architecture", 30, 700),
        text(190, 70, "Production reference · Sweden Central primary · F16 planning baseline · no Power BI · target state, not the live PoV", 16, 400, color="#605E5C"),
        rect(1575, 16, 565, 58, PANEL_STROKE, "#FFFFFF", 10, 1.5, "6 4"),
        text(1591, 39, "Sweden South · regional DR target (not deployed)", 17, 700),
        text(1591, 61, "Warm data standby · pilot-light compute · fail-closed execution", 15, 400, color="#605E5C"),
        # Main Fabric panel
        rect(20, 88, 1505, 722, PANEL_STROKE, "#FFFFFF", 18, 1.5),
        text(36, 230, "Insight", 19, 600),
        text(36, 485, "Storage", 19, 600),
        text(36, 693, "Transform", 19, 600),
        text(36, 778, "Ingestion", 19, 600),
        # Fabric insight layer
        rect(130, 120, 1370, 210, "#2BAA8C", "#FFFFFF", 14, 3),
        rect(380, 150, 1095, 165, "none", "#EFEFF2", 12, 0),
        img(icons["fabric"], 195, 150, 96),
        text(243, 278, "Microsoft Fabric\nF16 · load-test sizing", 17, 700, "middle", TEAL_TEXT),
        tile(490, 160, icons["datascience"], "Cash Forecast ML\nmonthly train · daily reuse\n13-week ranges"),
        tile(700, 160, icons["warehouse"], "Warehouse SQL\ntrusted treasury views"),
        tile(910, 160, icons["containerapps"], "Portal-native charts\nproduction target"),
        tile(1130, 160, icons["rtdash"], "Planned RT dashboard\nnot yet costed"),
        tile(1350, 160, icons["rti"], "Activator\nlanding trigger · alerts"),
        poly([(744, 202), (864, 202)]),
        pill(650, 97, 330, 48, icons["fabric"], "Fabric · insight", "#2BAA8C", TEAL_TEXT),
        # Connector band and OneLake
        rect(140, 330, 1350, 50, "none", "#E4E4E8", 0, 0),
        poly([(760, 380), (760, 334)]),
        poly([(1130, 380), (1130, 334)], ORANGE, "7 5"),
        rect(130, 380, 1370, 208, "#1B76C2", "#DDEEF8", 16, 3),
        small_tile(340, 418, icons["lakehouse"], "Lakehouse\nBronze · Silver"),
        rect(565, 410, 390, 140, "#C8C8D0", "#FFFFFF", 10, 1.2),
        img(icons["warehouse"], 736, 422, 48),
        text(760, 492, "Gold data products", 18, 700, "middle", TEAL_TEXT),
        text(760, 520, "liquidity · exposure · covenants\nforecast · backtest · model registry", 13, 400, "middle", "#323130"),
        poly([(376, 482), (559, 482)], GREEN),
        text(468, 470, "reconciliation gate", 13, 600, "middle", TEAL_TEXT),
        small_tile(1130, 418, icons["eventhouse"], "Planned Eventhouse\nintraday · quotes"),
        poly([(1094, 482), (961, 482)], ORANGE, "7 5"),
        text(1027, 470, "EOD reconcile", 13, 600, "middle", "#B34700"),
        rect(1255, 440, 220, 70, "#A19F9D", "#F3F2F1", 10, 1.2),
        text(1365, 469, "Intraday: provisional", 14, 600, "middle"),
        text(1365, 493, "Batch: authoritative", 14, 600, "middle"),
        pill(130, 358, 178, 48, icons["onelake"], "OneLake", "#1B76C2", "#1B76C2"),
        # Transform / ingestion lanes
        rect(130, 625, 430, 122, "none", "#F0F0F3", 10, 0),
        img(icons["datafactory"], 183, 638, 44),
        text(205, 712, "Data Factory", 15, 600, "middle", TEAL_TEXT),
        img(icons["pipeline"], 323, 638, 44),
        text(345, 712, "Pipelines", 15, 600, "middle", TEAL_TEXT),
        img(icons["notebook"], 463, 638, 44),
        text(485, 712, "Notebooks", 15, 600, "middle", TEAL_TEXT),
        poly([(345, 625), (345, 593)], GREEN),
        poly([(345, 840), (345, 751)], GREEN),
        rect(585, 625, 335, 122, "none", "#F0F0F3", 10, 0),
        img(icons["storage"], 642, 640, 40),
        text(662, 705, "Immutable\nlanding (WORM)", 14, 600, "middle", TEAL_TEXT),
        img(icons["eventgrid"], 810, 638, 44),
        text(832, 712, "Event Grid", 15, 600, "middle", TEAL_TEXT),
        poly([(700, 660), (797, 660)], GREEN),
        poly([(760, 840), (760, 751)], GREEN),
        poly([(760, 625), (760, 593)], GREEN),
        rect(945, 625, 370, 122, "none", "#F0F0F3", 10, 0),
        img(icons["eventhubs"], 1008, 638, 44),
        text(1030, 712, "Event Hubs (if needed)", 13, 600, "middle", TEAL_TEXT),
        img(icons["eventstream"], 1168, 638, 44),
        text(1190, 712, "Planned Eventstream", 14, 600, "middle", TEAL_TEXT),
        poly([(1070, 660), (1155, 660)], GREEN),
        poly([(1130, 840), (1130, 751)], GREEN, "10 7"),
        poly([(1130, 625), (1130, 593)], GREEN, "10 7"),
        text(1142, 790, "planned hot path", 13, 600, "start", GREEN),
        # Data sources strip
        rect(20, 822, 1865, 182, PANEL_STROKE, "#FFFFFF", 18, 1.5),
        text(30, 900, "Data\nSources", 15, 600),
        group(100, 475, "Finance systems"),
        source(205, "ledger", "#0F6CBD", "ERP\nGL · intercompany"),
        source(345, "invoice", "#008575", "AR / AP\nopen invoices"),
        source(485, "people", None, "Payroll and tax\naggregates", icons),
        group(600, 320, "Banking and treasury (end of day)"),
        source(680, "bank", "#1B3A57", "Bank statements\nMT940 · camt.053"),
        source(840, "chart", "#5C2D91", "TMS\npositions · trades"),
        group(945, 370, "Planned real-time sources"),
        source(1010, "waves", "#E8473B", "Intraday bank\nMT942 · camt.052"),
        source(1130, "fx", "#F7630C", "FX spot and\nforward points"),
        source(1250, "events", "#5C2D91", "TMS events\ntrades · confirms"),
        group(1338, 172, "Policy and regulation"),
        source(1382, "mandate", "#605E5C", "Mandates\nand limits"),
        source(1466, "rules", "#107C10", "EMIR ·\nIFRS 9"),
        poly([(1424, 840), (1424, 815), (1537, 815), (1537, 447), (1567, 447)], GREEN, "10 7"),
        # Agent layer
        rect(1545, 88, 330, 472, PANEL_STROKE, "#FFFFFF", 18, 1.5),
        text(1710, 126, "Agent layer", 24, 700, "middle"),
        img(icons["foundry"], 1678, 140, 64),
        text(1710, 236, "Microsoft Foundry", 24, 600, "middle", "#2B59C3"),
        img(icons["foundry"], 1577, 260, 34),
        text(1624, 284, "Six treasury agents", 17, 600),
        img(icons["openai"], 1577, 300, 30),
        text(1620, 318, "6-sol · 5.4-mini · embeddings", 14, 600),
        text(1620, 337, "EU Data Zone · pay-as-you-go", 12, 400),
        text(1577, 366, "Document Intelligence · Layout", 15, 600),
        text(1577, 387, "Regional extraction · not a chat model", 12, 400),
        img(icons["contentsafety"], 1577, 400, 30),
        text(1620, 420, "Content Safety · Prompt Shields", 13, 600),
        img(icons["search"], 1577, 440, 30),
        text(1620, 458, "AI Search S1 · 3 replicas", 15, 600),
        text(1620, 477, "Policy / document retrieval target", 12, 400),
        rect(1565, 494, 292, 55, "#0078D4", "#ECEFFB", 8, 1),
        text(1710, 516, "Agent runner · Container App", 15, 600, "middle"),
        text(1710, 537, "Catalogue · eval gate · tools via APIM", 12, 400, "middle"),
        poly([(1500, 500), (1530, 500), (1530, 523), (1565, 523)]),
        # Deterministic control
        poly([(1710, 563), (1710, 577)], BLUE, None, 3, True),
        text(1722, 574, "typed proposals", 12, 600, "start", BLUE),
        rect(1545, 580, 330, 230, PANEL_STROKE, "#FFFFFF", 18, 1.5),
        text(1710, 614, "Deterministic control", 22, 700, "middle"),
    ]
    items = [
        ("containerapps", "Control API\nhuman decisions"),
        ("containerapps", "Policy engine\nrule checks"),
        ("containerapps", "Workflow router\nqueue hand-offs"),
        ("containerapps", "Pre-exec validator\nfinal checks"),
        ("containerapps", "Execution adapter\nbank instructions"),
        ("containerapps", "Reconciliation\nconfirm outcome"),
    ]
    for i, (key, label) in enumerate(items):
        x = 1568 + (i % 2) * 158
        y = 632 + (i // 2) * 48
        s.append(img(icons[key], x, y, 30))
        s.append(text(x + 36, y + 13, label, 12, 600))
    s += [
        text(1710, 795, "Service Bus Premium · SQL BC · WORM evidence", 12, 600, "middle"),
        poly([(1710, 812), (1710, 852)], BLUE, None, 3, True),
        text(1722, 838, "execute · confirm", 12, 600, "start", BLUE),
        glyph("bank", 1608, 912, "#1B3A57"),
        text(1650, 888, "Execution APIM", 18, 700, "start", "#1B76C2"),
        text(1650, 912, "TMS · Banks / SWIFT\nLive integration required", 13, 400, "start", "#323130"),
        text(1710, 960, "Auto-approval only if every required check passes", 12, 600, "middle", "#C25400"),
        text(1710, 979, "Funding ≤ SEK 5m · Hedge ≤ SEK 100m", 12, 600, "middle", "#C25400"),
        text(1710, 998, "Above limits / routed exceptions → Treasurer", 12, 600, "middle", "#A4262C"),
        # Application layer
        rect(1900, 88, 240, 916, PANEL_STROKE, "#FFFFFF", 18, 1.5),
        text(2020, 124, "Application\nlayer", 24, 700, "middle"),
        rect(1915, 170, 210, 820, "none", "#EFEFF2", 12, 0),
        rect(1925, 176, 190, 40, "#C25400", "#FFF1E0", 8, 1.5),
        img(icons["appgw"], 1930, 180, 32),
        text(2040, 191, "WAF_v2 · Prevention", 11, 700, "middle", "#C25400"),
        text(2040, 210, "zones 1-3 · private frontend", 10, 500, "middle", "#605E5C"),
        img(icons["containerapps"], 1992, 235, 56),
        text(2020, 318, "Treasurer\nportal", 18, 700, "middle"),
        glyph("chart", 2020, 403, "#0078D4"),
        text(2020, 458, "Native charts\nvia Control API", 18, 700, "middle"),
        brand_tile(2020, 555, "T", "#5B5FC7"),
        text(2020, 638, "Teams", 18, 700, "middle"),
        brand_tile(2020, 720, "O", "#0F6CBD"),
        text(2020, 803, "Outlook", 18, 700, "middle"),
        text(2020, 875, "Agent Tool APIM protects\nportal / tool API access.\nTeams / Outlook cards\nare planned deep-links.\nDecisions stay in the\nControl API and ledger.", 12, 400, "middle", "#605E5C"),
        poly([(1875, 660), (1888, 660), (1888, 263), (1986, 263)]),
        poly([(1888, 583), (1986, 583)]),
        poly([(1888, 748), (1986, 748)]),
        poly([(1888, 403), (1986, 403)]),
        # Security and governance
        rect(20, 1018, 2120, 104, "none", "#E6F0FA", 16, 0),
        text(40, 1062, "Security and\nGovernance", 20, 700, "start", "#1B76C2"),
    ]
    sec = [
        ("purview", "Microsoft\nPurview"),
        ("identity", "Entra ID · MFA · CA\nPIM · managed IDs"),
        ("keyvault", "Key Vault\nACR Premium"),
        ("firewall", "Firewall Standard\nWAF · Private Link"),
        ("defender", "Defender for Cloud\nand AI Services"),
        ("sentinel", "Monitor · Sentinel\nrequest tokens · cost"),
        ("policy", "Azure Policy"),
    ]
    for i, (key, label) in enumerate(sec):
        x = 250 + i * 270
        s.append(rect(x - 8, 1040, 64, 64, "none", "#FFFFFF", 32, 0))
        s.append(img(icons[key], x, 1048, 48))
        lines = label.count("\n") + 1
        s.append(text(x + 66, 1080 - (lines - 1) * 10, label, 16, 600, "start", "#1B3A57"))
    s += [
        poly([(40, 1150), (100, 1150)], GREEN),
        text(110, 1155, "Batch, authoritative", 14),
        poly([(290, 1150), (350, 1150)], GREEN, "10 7"),
        text(360, 1155, "Planned real-time, provisional / not yet costed", 13),
        poly([(650, 1150), (710, 1150)], ORANGE, "7 5"),
        text(720, 1155, "Real-time to insight and reconciliation", 14),
        poly([(1000, 1150), (1060, 1150)]),
        text(1070, 1155, "Agent, control and application flows", 14),
        text(2140, 1176, "Target controls include private Fabric / monitoring access, signed releases and enforced agent evaluations. DR access, service support and recovery targets are unverified.", 13, 400, "end", "#605E5C"),
        "</svg>",
    ]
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
        "seed": int(hashlib.sha256(element_id.encode()).hexdigest()[:8], 16) % 2147483647,
        "version": 1,
        "versionNonce": int(hashlib.sha256((element_id + "-v").encode()).hexdigest()[:8], 16) % 2147483647,
        "isDeleted": False,
        "boundElements": [],
        "updated": 1,
        "link": None,
        "locked": False,
    }


def build_excalidraw(svg, icons, width=W, height=H):
    elements = []
    files = {}
    elements.append(
        {
            **ex_base("image", "full-layered-architecture", 0, 0, width, height),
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
        "eventgrid": find_icon(cache, r"icon-service-Event-Grid-Topics\.svg$"),
        "eventhubs": find_icon(cache, r"Event-Hubs\.svg$"),
        "eventstream": find_icon(cache, r"^eventstream_48_item\.svg$", True),
        "eventhouse": find_icon(cache, r"^event_house_48_item\.svg$", True),
        "rti": find_icon(cache, r"^real_time_intelligence_48_color\.svg$", True),
        "onelake": find_icon(cache, r"^one_lake_48_color\.svg$", True),
        "pipeline": find_icon(cache, r"^pipeline_48_item\.svg$", True),
        "notebook": find_icon(cache, r"^notebook_48_item\.svg$", True),
        "rtdash": find_icon(cache, r"^real_time_dashboard_48_item\.svg$", True),
        "datascience": find_icon(cache, r"^data_science_48_color\.svg$", True),
        "contentsafety": find_icon(cache, r"Content-Safety\.svg$"),
        "openai": find_icon(cache, r"Azure-OpenAI\.svg$"),
        "defender": find_icon(cache, r"Microsoft-Defender-for-Cloud\.svg$"),
        "policy": find_icon(cache, r"icon-service-Policy\.svg$"),
        "users": find_icon(cache, r"icon-service-Users\.svg$"),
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
