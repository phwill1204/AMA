import base64
import json
from pathlib import Path

from generate_layered_architecture_diagram import (
    FONT,
    arrow,
    build_excalidraw,
    find_icon,
    icon_cache,
    rect,
    svg_href,
    text,
)


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "architecture"
W, H = 2200, 1890


def icon_card(x, y, w, h, label, subtitle, icon, stroke="#0078D4", fill="#EAF4FC"):
    return "".join(
        [
            rect(x, y, w, h, stroke, fill, 10, 1.5),
            f'<image href="{svg_href(icon)}" x="{x + 14}" y="{y + 14}" width="42" height="42"/>',
            text(x + 68, y + 31, label, 16, 650),
            text(x + 68, y + 55, subtitle, 12, 400, color="#605E5C"),
        ]
    )


def group_box(x, y, w, h, name, color):
    return rect(x, y, w, h, color, "transparent", 14, 2) + text(
        x + 16, y + 28, name, 16, 700
    )


def flow_chip(x, y, w, label, icon):
    return "".join(
        [
            rect(x, y, w, 48, "#A19F9D", "#F3F2F1", 8, 1),
            f'<image href="{svg_href(icon)}" x="{x + 10}" y="{y + 8}" width="32" height="32"/>',
            text(x + 50, y + 30, label, 13, 650),
        ]
    )


def badge(x, y, n):
    return (
        f'<circle cx="{x}" cy="{y}" r="13" fill="#0078D4" stroke="#FFFFFF" stroke-width="2"/>'
        f'<text x="{x}" y="{y + 5}" font-family="{FONT}" font-size="14" font-weight="700" text-anchor="middle" fill="#FFFFFF">{n}</text>'
    )


def build_svg(icons):
    s = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        "<defs>",
        '<marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L9,3 z" fill="#605E5C"/></marker>',
        "</defs>",
        '<rect width="100%" height="100%" fill="#FFFFFF"/>',
        text(45, 52, "Agentic Treasury PoV · Single-subscription deployment", 30, 700),
        text(
            45,
            82,
            "Documented PoV topology · Sweden Central data / AI · Norway East Container Apps · synthetic data and simulated execution",
            16,
            400,
            color="#605E5C",
        ),
        rect(45, 105, 2110, 62, "#0078D4", "#EAF4FC", 8, 1.5),
        text(
            1100,
            143,
            "1 Land and curate  →  2 Agents read Gold  →  3 Typed proposal  →  4 Policy + delegated authority  →  5 Treasurer above limits  →  6 Execute via APIM  →  7 Reconcile + evidence",
            18,
            650,
            "middle",
        ),
        rect(150, 195, 1900, 1315, "#0078D4", "transparent", 18, 3),
        text(172, 230, "Azure subscription boundary", 18, 700),
    ]

    # Source and consumer edges.
    s.extend(
        [
            group_box(10, 290, 120, 480, "Inputs", "#605E5C"),
            rect(25, 340, 90, 82, "#605E5C", "#F3F2F1", 8, 1),
            text(70, 372, "Europe", 14, 700, "middle"),
            text(70, 397, "CSV/JSON", 12, 400, "middle"),
            rect(25, 450, 90, 82, "#605E5C", "#F3F2F1", 8, 1),
            text(70, 482, "MEA", 14, 700, "middle"),
            text(70, 507, "CSV/JSON", 12, 400, "middle"),
            rect(25, 560, 90, 82, "#605E5C", "#F3F2F1", 8, 1),
            text(70, 592, "Asia", 14, 700, "middle"),
            text(70, 617, "CSV/JSON", 12, 400, "middle"),
            rect(25, 670, 90, 72, "#605E5C", "#F3F2F1", 8, 1),
            text(70, 700, "Policy", 14, 700, "middle"),
            text(70, 724, "documents", 12, 400, "middle"),
            group_box(2070, 370, 120, 590, "Users", "#605E5C"),
            rect(2085, 430, 90, 90, "#605E5C", "#F3F2F1", 8, 1),
            text(2130, 463, "Group", 13, 700, "middle"),
            text(2130, 486, "Treasurer", 13, 700, "middle"),
            rect(2085, 550, 90, 90, "#605E5C", "#F3F2F1", 8, 1),
            text(2130, 583, "Treasury", 13, 700, "middle"),
            text(2130, 606, "analysts", 13, 700, "middle"),
            rect(2085, 670, 90, 90, "#605E5C", "#F3F2F1", 8, 1),
            text(2130, 703, "Audit &", 13, 700, "middle"),
            text(2130, 726, "compliance", 13, 700, "middle"),
            rect(2085, 790, 90, 130, "#D13438", "#FDE7E9", 8, 1.5),
            text(2130, 825, "No live", 13, 700, "middle"),
            text(2130, 848, "banks or", 13, 700, "middle"),
            text(2130, 871, "SWIFT", 13, 700, "middle"),
            text(2130, 894, "in PoV", 13, 700, "middle"),
        ]
    )

    # Eight resource groups.
    s.extend(
        [
            group_box(180, 255, 1840, 175, "rg-treasury-network-pov-swc", "#0078D4"),
            icon_card(220, 305, 250, 82, "Hub VNet", "Shared network services", icons["vnet"]),
            icon_card(500, 305, 250, 82, "NSGs + route tables", "UDR egress · no Firewall in PoV", icons["firewall"]),
            icon_card(780, 305, 250, 82, "Treasury spoke", "Sweden Central subnets", icons["vnet"]),
            icon_card(1060, 305, 250, 82, "Private endpoints", "Fabric / portal-path exceptions", icons["privateendpoint"]),
            icon_card(1340, 305, 250, 82, "ACA VNet", "Norway East · ACA env", icons["vnet"]),
            icon_card(1620, 305, 350, 82, "Private DNS zones", "SQL · Storage · AI · SB · ACR", icons["dns"]),
            group_box(180, 455, 600, 450, "rg-treasury-data-pov-swc", "#F7630C"),
            icon_card(215, 505, 240, 78, "Fabric Data Factory", "Regional ingestion pipelines", icons["datafactory"], "#F7630C", "#FFF4CE"),
            icon_card(490, 505, 250, 78, "Fabric F2", "Sweden Central capacity", icons["fabric"], "#F7630C", "#FFF4CE"),
            icon_card(215, 625, 160, 90, "Bronze", "Raw + metadata", icons["lakehouse"], "#F7630C", "#FFF4CE"),
            icon_card(400, 625, 160, 90, "Silver", "Clean + enrich", icons["lakehouse"], "#F7630C", "#FFF4CE"),
            icon_card(585, 625, 160, 90, "Gold", "Forecast + marts", icons["warehouse"], "#F7630C", "#FFF4CE"),
            arrow(295, 583, 295, 625, "#F7630C"),
            arrow(375, 670, 400, 670, "#F7630C"),
            arrow(560, 670, 585, 670, "#F7630C"),
            text(480, 610, "Silver + quarantine reconcile to group controls before Gold", 11, 600, "middle"),
            rect(215, 760, 255, 96, "#F7630C", "#FFF4CE", 9, 1.5),
            f'<image href="{svg_href(icons["datascience"])}" x="229" y="779" width="42" height="42"/>',
            text(283, 787, "Cash Forecast ML", 14, 700),
            text(283, 812, "Monthly train · daily reuse", 12, 600),
            text(283, 836, "13-week backtest · no endpoint", 11, 400),
            arrow(440, 715, 440, 760, "#F7630C"),
            icon_card(490, 760, 250, 96, "Warehouse views", "treasury.* SQL views, read-only", icons["warehouse"], "#F7630C", "#FFF4CE"),
            arrow(665, 715, 665, 760, "#F7630C"),
            rect(215, 866, 525, 32, "#F7630C", "#FFF4CE", 9, 1.5),
            f'<image href="{svg_href(icons["powerbi"])}" x="227" y="870" width="24" height="24"/>',
            text(262, 887, "Power BI · PoV only; excluded from production baseline", 12, 650),
            group_box(810, 455, 580, 450, "rg-treasury-ai-pov-swc", "#5C2D91"),
            icon_card(845, 505, 235, 80, "Foundry project", "Six prompt agents", icons["foundry"], "#5C2D91", "#F4ECFA"),
            icon_card(1115, 505, 235, 80, "EU Data Zone models", "6-sol · 5.4-mini · embeddings", icons["models"], "#5C2D91", "#F4ECFA"),
            icon_card(845, 625, 235, 80, "Policy + Gold tools", "Via runner / Control API / APIM", icons["warehouse"], "#5C2D91", "#F4ECFA"),
            rect(1115, 625, 235, 150, "#5C2D91", "#F4ECFA", 10, 1.5),
            text(1232, 658, "Treasury agents", 15, 700, "middle"),
            text(1232, 687, "Forecast · Funding · FX", 12, 500, "middle"),
            text(1232, 713, "Covenant/Fee · Regulatory", 12, 500, "middle"),
            text(1232, 739, "Supervisor", 12, 500, "middle"),
            text(1232, 765, "Stateless per invocation", 12, 650, "middle"),
            arrow(1080, 665, 1115, 665, "#5C2D91"),
            icon_card(845, 795, 505, 85, "Document Intelligence Layout", "Regional extraction · Mistral removed · no Search / Cosmos in PoV", icons["models"], "#5C2D91", "#F4ECFA"),
            group_box(1420, 455, 600, 450, "rg-treasury-control-pov-swc", "#107C10"),
            icon_card(1455, 505, 245, 80, "Container Apps ×9", "Portal · APIs · engines", icons["containerapps"], "#107C10", "#EAF7E8"),
            icon_card(1735, 505, 245, 80, "Agent runner", "Invokes Foundry · handles tools", icons["containerapps"], "#107C10", "#EAF7E8"),
            icon_card(1455, 625, 245, 80, "Service Bus Premium", "Agent run queue · controls · DLQ", icons["servicebus"], "#107C10", "#EAF7E8"),
            icon_card(1735, 625, 245, 80, "Azure SQL", "ACID workflow and limits", icons["sql"], "#107C10", "#EAF7E8"),
            rect(1455, 760, 525, 132, "#C25400", "#FFF1E0", 10, 2.5),
            text(1717, 782, "Policy engine · Workflow router · Regulatory validator", 13, 700, "middle"),
            text(1717, 805, "Execution adapter · Reconciliation · SQL ledger + evidence", 12, 500, "middle"),
            text(1717, 829, "9 funding guardrails · pre-execution recheck", 12, 700, "middle", "#C25400"),
            text(1717, 853, "Auto: Funding ≤ SEK 5m · Hedge ≤ SEK 100m; all checks PASS", 12, 600, "middle", "#C25400"),
            text(1717, 878, "Above limits / routed exceptions → Treasurer (Control API)", 12, 600, "middle", "#A4262C"),
            group_box(1420, 935, 600, 245, "rg-treasury-integration-pov-swc", "#008575"),
            icon_card(1455, 985, 245, 80, "Agent Tool APIM", "Developer · public portal path", icons["apim"], "#008575", "#E5F6F4"),
            icon_card(1735, 985, 215, 80, "Execution APIM", "Developer · internal", icons["apim"], "#008575", "#E5F6F4"),
            icon_card(1455, 1090, 525, 62, "Execution simulator", "Synthetic RFQ · quote binding · fills · confirmations", icons["containerapps"], "#008575", "#E5F6F4"),
            group_box(180, 935, 390, 245, "rg-treasury-security-pov-swc", "#0078D4"),
            icon_card(205, 985, 170, 80, "Key Vault", "RBAC + purge", icons["keyvault"]),
            icon_card(385, 985, 170, 80, "ACR", "Shared app image", icons["acr"]),
            rect(205, 1090, 170, 62, "#0078D4", "#EAF4FC", 10, 1.5),
            f'<image href="{svg_href(icons["identity"])}" x="215" y="1105" width="32" height="32"/>',
            text(255, 1116, "Managed IDs", 13, 700),
            text(255, 1138, "Separate roles", 11, 400, color="#605E5C"),
            rect(385, 1090, 170, 62, "#0078D4", "#EAF4FC", 10, 1.5),
            f'<image href="{svg_href(icons["storage"])}" x="395" y="1105" width="32" height="32"/>',
            text(435, 1116, "WORM archive", 13, 700),
            text(435, 1138, "Evidence · GZRS", 11, 400, color="#605E5C"),
            group_box(590, 935, 390, 245, "rg-treasury-governance-pov-swc", "#5C2D91"),
            icon_card(615, 985, 340, 80, "Microsoft Purview", "Production plan only · not deployed", icons["purview"], "#5C2D91", "#F4ECFA"),
            rect(615, 1090, 340, 62, "#5C2D91", "#F4ECFA", 10, 1.5),
            text(785, 1117, "Synthetic classification", 13, 700, "middle"),
            text(785, 1140, "EMIR · GDPR · IFRS 9 evidence", 12, 500, "middle"),
            group_box(1000, 935, 390, 245, "rg-treasury-observability-pov-swc", "#605E5C"),
            icon_card(1025, 985, 165, 80, "Log Analytics", "Central logs", icons["logs"], "#605E5C", "#F3F2F1"),
            icon_card(1200, 985, 165, 80, "App Insights", "Traces · cost", icons["appinsights"], "#605E5C", "#F3F2F1"),
            icon_card(1025, 1090, 340, 62, "Agent cost telemetry", "Per-run tokens · cached input · USD", icons["appinsights"], "#605E5C", "#F3F2F1"),
        ]
    )

    # Short local flows only; the numbered steps in the header tie them together.
    s.extend(
        [
            arrow(130, 544, 215, 544, label="ingest", label_y=530),
            arrow(745, 670, 845, 670, label="tools", label_y=652),
            arrow(1350, 665, 1455, 665, label="via runner", label_y=647),
            arrow(1845, 892, 1845, 985),
            text(1837, 945, "approved command", 12, 600, "end"),
            arrow(1842, 1065, 1842, 1090),
            arrow(1965, 1090, 1965, 892, dash="8 5"),
            text(1973, 1045, "result", 12, 600),
            arrow(2020, 475, 2085, 475),
            arrow(2020, 595, 2085, 595),
            arrow(2020, 715, 2085, 715, dash="8 5"),
            badge(215, 505, 1),
            badge(1115, 625, 2),
            badge(1455, 625, 3),
            badge(1455, 760, 4),
            badge(1455, 505, 5),
            badge(1735, 985, 6),
            badge(1735, 625, 7),
            rect(180, 1210, 1840, 260, "#605E5C", "transparent", 14, 2),
            text(196, 1239, "Cross-cutting controls and operating rules", 16, 700),
            rect(220, 1275, 330, 145, "#0078D4", "#EAF4FC", 10, 1),
            text(385, 1308, "Identity and access", 14, 700, "middle"),
            text(385, 1337, "Entra ID · managed IDs · RBAC", 12, 500, "middle"),
            text(385, 1363, "MFA / Conditional Access: target", 12, 500, "middle"),
            text(385, 1389, "Four-eyes relaxable in PoV", 12, 500, "middle"),
            rect(585, 1275, 330, 145, "#107C10", "#EAF7E8", 10, 1),
            text(750, 1308, "Financial safety", 14, 700, "middle"),
            text(750, 1337, "Atomic limit reservation", 12, 500, "middle"),
            text(750, 1363, "Quote + policy revalidation", 12, 500, "middle"),
            text(750, 1389, "Simulated bank execution only", 12, 500, "middle"),
            rect(950, 1275, 330, 145, "#F7630C", "#FFF4CE", 10, 1),
            text(1115, 1308, "Data controls", 14, 700, "middle"),
            text(1115, 1337, "Completeness · freshness relaxable", 12, 500, "middle"),
            text(1115, 1363, "Lineage · reconciliation", 12, 500, "middle"),
            text(1115, 1389, "Immutable evidence", 12, 500, "middle"),
            rect(1315, 1275, 330, 145, "#5C2D91", "#F4ECFA", 10, 1),
            text(1480, 1308, "Agent controls", 14, 700, "middle"),
            text(1480, 1337, "Catalogue · allowed Gold products", 12, 500, "middle"),
            text(1480, 1363, "Evaluation gate: warn-only", 12, 500, "middle"),
            text(1480, 1389, "No execution identity", 12, 500, "middle"),
            rect(1680, 1275, 300, 145, "#605E5C", "#F3F2F1", 10, 1),
            text(1830, 1308, "PoV operations", 14, 700, "middle"),
            text(1830, 1337, "Synthetic data only", 12, 500, "middle"),
            text(1830, 1363, "Per-request token + cost evidence", 12, 500, "middle"),
            text(1830, 1389, "Pause F2 · no production RTO claim", 12, 500, "middle"),
            rect(150, 1530, 1900, 150, "#A19F9D", "transparent", 14, 2, "9 6"),
            text(175, 1560, "PoV trigger: OneLake upload-complete event → Activator → medallion. Planned production streaming is not deployed or fully costed.", 15, 700),
            flow_chip(185, 1585, 265, "OneLake landing event", icons["lakehouse"]),
            arrow(450, 1609, 480, 1609, "#107C10"),
            flow_chip(480, 1585, 250, "Activator → pipeline", icons["rti"]),
            text(750, 1660, "F2 must be active; paused events are lost. Event Grid landing is a production target, not a deployed PoV resource.", 12, 400),
            flow_chip(800, 1585, 210, "Event Hubs (if needed)", icons["eventhubs"]),
            arrow(1010, 1609, 1040, 1609, "#107C10"),
            flow_chip(1040, 1585, 210, "Planned Eventstream", icons["eventstream"]),
            arrow(1250, 1609, 1280, 1609, "#107C10"),
            flow_chip(1280, 1585, 210, "Planned Eventhouse", icons["eventhouse"]),
            text(1745, 1615, "Intraday figures are provisional", 13, 650, "middle"),
            text(1745, 1640, "Batch Gold remains authoritative", 12, 400, "middle", color="#605E5C"),
            rect(150, 1700, 1900, 130, "#A19F9D", "transparent", 14, 2, "9 6"),
            text(175, 1730, "Production recommendation · not deployed in the PoV", 16, 700),
            flow_chip(175, 1748, 235, "App Gateway WAF", icons["appgw"]),
            flow_chip(425, 1748, 235, "Firewall Standard", icons["firewall"]),
            flow_chip(675, 1748, 235, "AI Search ×3", icons["search"]),
            flow_chip(925, 1748, 235, "Content Safety", icons["contentsafety"]),
            flow_chip(1175, 1748, 235, "Defender for Cloud", icons["defender"]),
            flow_chip(1425, 1748, 235, "Sentinel", icons["sentinel"]),
            flow_chip(1675, 1748, 235, "Azure Policy", icons["policy"]),
            text(175, 1818, "Target: Fabric F16 · native portal charts, no Power BI · eight apps, no simulator · Sweden Central ACA · SQL Business Critical · Standard v2 APIM ×2 · Teams / Outlook", 12, 400, color="#605E5C"),
            text(
                45,
                1865,
                "Official Microsoft Azure and Fabric icons · Deployment plan: .azure/deployment-plan.md",
                13,
                400,
                color="#605E5C",
            ),
            "</svg>",
        ]
    )
    return "".join(s)


def main():
    cache = icon_cache()
    icons = {
        "vnet": find_icon(cache, r"Virtual-Networks\.svg$"),
        "firewall": find_icon(cache, r"Firewalls\.svg$"),
        "privateendpoint": find_icon(cache, r"Private-Endpoints\.svg$"),
        "appgw": find_icon(cache, r"Application-Gateways\.svg$"),
        "dns": find_icon(cache, r"DNS-Zones\.svg$"),
        "fabric": find_icon(cache, r"fabric_48_color\.svg$", True),
        "datafactory": find_icon(cache, r"data_factory_48_color\.svg$", True),
        "lakehouse": find_icon(cache, r"lakehouse_48_item\.svg$", True),
        "warehouse": find_icon(cache, r"data_warehouse_48_color\.svg$", True),
        "datascience": find_icon(cache, r"^data_science_48_color\.svg$", True),
        "powerbi": find_icon(cache, r"power_bi_48_color\.svg$", True),
        "search": find_icon(cache, r"Cognitive-Search\.svg$"),
        "foundry": find_icon(cache, r"Foundry-Project\.svg$"),
        "models": find_icon(cache, r"Foundry-Models\.svg$"),
        "contentsafety": find_icon(cache, r"Content-Safety\.svg$"),
        "defender": find_icon(cache, r"Microsoft-Defender-for-Cloud\.svg$"),
        "policy": find_icon(cache, r"icon-service-Policy\.svg$"),
        "containerapps": find_icon(cache, r"Container-Apps-Environments\.svg$"),
        "servicebus": find_icon(cache, r"Azure-Service-Bus\.svg$"),
        "sql": find_icon(cache, r"SQL-Database\.svg$"),
        "apim": find_icon(cache, r"API-Management-Services\.svg$"),
        "keyvault": find_icon(cache, r"Key-Vaults\.svg$"),
        "acr": find_icon(cache, r"Container-Registries\.svg$"),
        "identity": find_icon(cache, r"Entra-Managed-Identities\.svg$"),
        "storage": find_icon(cache, r"Storage-Accounts\.svg$"),
        "eventhubs": find_icon(cache, r"Event-Hubs\.svg$"),
        "eventstream": find_icon(cache, r"^eventstream_48_item\.svg$", True),
        "eventhouse": find_icon(cache, r"^event_house_48_item\.svg$", True),
        "rti": find_icon(cache, r"^real_time_intelligence_48_color\.svg$", True),
        "purview": find_icon(cache, r"purview_48_color\.svg$", True),
        "logs": find_icon(cache, r"Log-Analytics-Workspaces\.svg$"),
        "appinsights": find_icon(cache, r"Application-Insights\.svg$"),
        "sentinel": find_icon(cache, r"Azure-Sentinel\.svg$"),
    }
    svg = build_svg(icons)
    OUT.mkdir(parents=True, exist_ok=True)
    svg_path = OUT / "treasury-pov-single-subscription.svg"
    excalidraw_path = OUT / "treasury-pov-single-subscription.excalidraw"
    svg_path.write_text(svg, encoding="utf-8")
    excalidraw_path.write_text(
        json.dumps(build_excalidraw(svg, icons, W, H), indent=2), encoding="utf-8"
    )
    print(svg_path)
    print(excalidraw_path)


if __name__ == "__main__":
    main()

