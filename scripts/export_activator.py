"""Export the Bronze landing Activator (Reflex) definition from Fabric into fabric/activator/.

The Activator is created once in the Fabric UI (see fabric/activator/README.md), because OneLake-event sources
must come from the Real-Time hub subscription flow; hand-written source definitions are rejected. This script
keeps a reviewable copy of what was built, so the rule, filter and pipeline action are version-controlled.

Usage:
  python scripts/export_activator.py [--name act_treasury_bronze_landing] [--workspace governance]
"""
from __future__ import annotations

import argparse
import base64
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from deploy_fabric_medallion import Fabric  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "fabric" / "deployment-manifest.json"
OUT = ROOT / "fabric" / "activator"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", default="act_treasury_bronze_landing")
    parser.add_argument("--workspace", default="governance", help="Key in the manifest's workspaces section.")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ws_id = manifest["workspaces"][args.workspace]["id"]
    fabric = Fabric()
    item = fabric.find_item(ws_id, "Reflex", args.name)
    if item is None:
        sys.exit(f"No Activator named {args.name} in workspace {args.workspace}.")

    definition = fabric.wait(fabric.request("POST", f"/workspaces/{ws_id}/items/{item['id']}/getDefinition"))
    parts = (definition or {}).get("definition", {}).get("parts", [])
    if not parts:
        sys.exit("getDefinition returned no parts.")
    OUT.mkdir(parents=True, exist_ok=True)
    for part in parts:
        raw = base64.b64decode(part["payload"])
        part_name = part["path"].replace("/", "_").lstrip(".")
        target = OUT / f"{args.name}.{part_name}"
        try:
            target.write_text(json.dumps(json.loads(raw), indent=2) + "\n", encoding="utf-8")
        except (json.JSONDecodeError, UnicodeDecodeError):
            target.write_bytes(raw)
        print(f"  wrote {target.relative_to(ROOT)}")

    manifest.setdefault("activators", {})[args.name] = {"id": item["id"], "workspaceId": ws_id, "type": "Reflex"}
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Recorded {args.name} ({item['id']}) in fabric/deployment-manifest.json.")


if __name__ == "__main__":
    main()
