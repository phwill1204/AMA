"""Upload the degraded raw landing extracts (and Governance control files) to OneLake.

  Bronze      Files/landing/{Region}/{load_date}/*.csv + manifest.json   <- data/raw_landing/{Region}/{load_date}/
  Governance  Files/reference/group_wide/manifest.json + amount CSVs     <- data/synthetic_treasury/Group_Wide/
  Governance  Files/reference/raw_landing_defects/*.csv                  <- data/raw_landing/defect_*.csv
  Bronze      Files/landing/Compliance_Evidence/{as_of}/                 <- data/synthetic_treasury/Compliance_Evidence/

When every file is verified, one control file is written last:
  Bronze      Files/landing/_control/upload_complete_{UTC timestamp}.json
Its creation is the OneLake event that the Activator `act_treasury_bronze_landing` listens for, so one upload
starts exactly one pl_treasury_medallion_orchestrator run (not one per file). `--no-trigger` skips it.
`--refresh` then runs scripts/refresh_gold.py, which joins the trigger-started run (or starts one if the trigger
is absent or the capacity dropped the event) and verifies the Gold views.

`--batch-root data/daily_batches/{as_of}` uploads a daily batch written by scripts/land_daily_batch.py instead of
the committed baseline: its raw_landing/{Region}/{as_of}/ folders, and its Group_Wide control totals and defect
files (so the reconciliation gate checks Silver against the same snapshot).

Usage:
  python scripts/upload_raw_landing.py [--dry-run] [--compliance-only] [--no-trigger] [--refresh]
                                       [--batch-root data/daily_batches/2026-10-08]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from deploy_fabric_medallion import ONELAKE, REGIONS, az_token  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw_landing"
GROUP_WIDE = ROOT / "data" / "synthetic_treasury" / "Group_Wide"
COMPLIANCE = ROOT / "data" / "synthetic_treasury" / "Compliance_Evidence"
MANIFEST = ROOT / "fabric" / "deployment-manifest.json"
CONTROL_DIR = "Files/landing/_control"
AMOUNT_CHECK_TABLES = ["bank_balances", "ar_open_items", "ap_open_items", "fx_exposures", "fx_trades", "guarantees"]


def compliance_plan(manifest: dict) -> list[tuple[str, str, str, pathlib.Path]]:
    bronze = manifest["lakehouses"]["lh_treasury_bronze"]
    as_of = json.loads((COMPLIANCE / "manifest.json").read_text(encoding="utf-8"))["as_of"]
    files = [COMPLIANCE / "manifest.json", *sorted((COMPLIANCE / "csv").glob("*.csv"))]
    return [(bronze["workspaceId"], bronze["id"], f"Files/landing/Compliance_Evidence/{as_of}/{f.name}", f)
            for f in files]


def plan(manifest: dict) -> list[tuple[str, str, str, pathlib.Path]]:
    """(workspace_id, lakehouse_id, onelake_path, local_file)."""
    bronze = manifest["lakehouses"]["lh_treasury_bronze"]
    gov = manifest["lakehouses"]["lh_treasury_governance"]
    items = []
    for region in REGIONS:
        for batch in sorted(p for p in (RAW / region).iterdir() if p.is_dir()):
            for f in sorted(batch.iterdir()):
                if f.is_file() and f.suffix in (".csv", ".json"):
                    items.append((bronze["workspaceId"], bronze["id"], f"Files/landing/{region}/{batch.name}/{f.name}", f))
    items.append((gov["workspaceId"], gov["id"], "Files/reference/group_wide/manifest.json", GROUP_WIDE / "manifest.json"))
    for table in AMOUNT_CHECK_TABLES:
        items.append((gov["workspaceId"], gov["id"], f"Files/reference/group_wide/{table}.csv",
                      GROUP_WIDE / "csv" / f"{table}.csv"))
    for name in ("defect_register.csv", "defect_profile.csv"):
        items.append((gov["workspaceId"], gov["id"], f"Files/reference/raw_landing_defects/{name}", RAW / name))
    return items + compliance_plan(manifest)


def upload(session: requests.Session, ws: str, lh: str, path: str, data: bytes) -> None:
    url = f"{ONELAKE}/{ws}/{lh}/{path}"
    for step, params, body in (("create", {"resource": "file", "overwrite": "true"}, None),
                               ("append", {"action": "append", "position": "0"}, data),
                               ("flush", {"action": "flush", "position": str(len(data))}, None)):
        method = session.put if step == "create" else session.patch
        resp = method(url, params=params, data=body, timeout=120)
        if resp.status_code not in (200, 201, 202):
            raise RuntimeError(f"{step} {path}: {resp.status_code} {resp.text[:300]}")


def list_paths(session: requests.Session, ws: str, lh: str, directory: str) -> dict[str, int]:
    resp = session.get(f"{ONELAKE}/{ws}", params={"resource": "filesystem", "recursive": "true",
                                                  "directory": f"{lh}/{directory}"}, timeout=120)
    resp.raise_for_status()
    return {p["name"].split(f"{lh}/", 1)[1]: int(p.get("contentLength", 0))
            for p in resp.json().get("paths", []) if p.get("isDirectory") != "true"}


def use_batch_root(root: pathlib.Path) -> None:
    global RAW, GROUP_WIDE
    root = root.resolve()
    RAW, GROUP_WIDE = root / "raw_landing", root / "synthetic_treasury" / "Group_Wide"
    if not (GROUP_WIDE / "manifest.json").exists() or not RAW.exists():
        sys.exit(f"{root} is not a daily batch (expected raw_landing/ and synthetic_treasury/Group_Wide/).")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="List what would be uploaded.")
    parser.add_argument("--compliance-only", action="store_true", help="Upload only the Compliance_Evidence package.")
    parser.add_argument("--batch-root", type=pathlib.Path,
                        help="Upload a daily batch folder (data/daily_batches/{as_of}) instead of the baseline.")
    parser.add_argument("--no-trigger", action="store_true", help="Do not write the upload-complete control file.")
    parser.add_argument("--refresh", action="store_true",
                        help="After upload, run scripts/refresh_gold.py (joins the trigger-started run).")
    args = parser.parse_args()
    if args.batch_root:
        use_batch_root(args.batch_root)

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    items = compliance_plan(manifest) if args.compliance_only else plan(manifest)
    missing = [str(f) for *_, f in items if not f.exists()]
    if missing:
        sys.exit(f"Missing local files: {missing}")
    total = sum(f.stat().st_size for *_, f in items)
    print(f"{len(items)} files, {total / 1024:.0f} KiB")
    if args.dry_run:
        for _, _, path, f in items:
            print(f"  {f.relative_to(ROOT)} -> {path}")
        return

    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {az_token('https://storage.azure.com')}"
    for ws, lh, path, f in items:
        upload(session, ws, lh, path, f.read_bytes())
        print(f"  uploaded {path}")

    print("\nVerifying")
    ok = True
    for (ws, lh), group in {(w, l): None for w, l, *_ in items}.items():
        remote = {}
        for top in ("Files/landing", "Files/reference"):
            try:
                remote.update(list_paths(session, ws, lh, top))
            except requests.HTTPError:
                pass
        for w, l, path, f in items:
            if (w, l) == (ws, lh) and remote.get(path) != f.stat().st_size:
                ok = False
                print(f"  MISMATCH {path}: remote={remote.get(path)} local={f.stat().st_size}")
    print("All files present with matching sizes." if ok else "Verification failed.")
    if not ok:
        sys.exit(1)

    if not args.no_trigger:
        bronze = manifest["lakehouses"]["lh_treasury_bronze"]
        now = dt.datetime.now(dt.timezone.utc)
        marker = {"uploadedAtUtc": now.isoformat(timespec="seconds"), "files": len(items), "bytes": total,
                  "complianceOnly": args.compliance_only,
                  "batches": sorted({p.rsplit("/", 1)[0] for _, _, p, _ in items if p.startswith("Files/landing/")})}
        path = f"{CONTROL_DIR}/upload_complete_{now:%Y%m%dT%H%M%SZ}.json"
        upload(session, bronze["workspaceId"], bronze["id"], path, json.dumps(marker, indent=2).encode())
        print(f"Wrote control file {path} (starts the Bronze landing trigger).")

    if args.refresh:
        cmd = [sys.executable, str(ROOT / "scripts" / "refresh_gold.py")]
        if not args.no_trigger:
            cmd += ["--join-window", "180"]
        sys.exit(subprocess.run(cmd).returncode)


if __name__ == "__main__":
    main()
