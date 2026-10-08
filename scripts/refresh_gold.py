"""Rebuild Gold from the latest Bronze landing batch and verify the treasury.* warehouse views.

This is the one-command refresh for the PoV. It is the deterministic counterpart of the Activator trigger
`act_treasury_bronze_landing` (fabric/activator/README.md), which starts the orchestrator when the upload
control file lands in Bronze. If a trigger-started run is already in flight, this script joins it rather than
starting a second one.

Steps:
  1. Check that the Fabric capacity is Active (`--resume` resumes it first; the capacity auto-pauses at 23:00 UK).
  2. `--redeploy`: push notebook and pipeline code (scripts/deploy_fabric_medallion.py). Use after code changes.
  3. Run, or join, pl_treasury_medallion_orchestrator (Bronze -> Silver -> reconciliation gate -> Gold).
  4. Reapply the warehouse views when `--redeploy` or `--views` is set, then verify that every treasury.* view
     returns its Gold rows.

Usage:
  python scripts/refresh_gold.py [--resume] [--redeploy] [--views] [--skip-run] [--join-window 180]
Authentication uses the signed-in Azure CLI account.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from deploy_fabric_medallion import API, Fabric, az_token  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "fabric" / "deployment-manifest.json"
ORCHESTRATOR = "pl_treasury_medallion_orchestrator"
CAPACITY_ARM_ID = ("/subscriptions/374a14f9-ffda-4eb9-a628-8ae60a2de9d0/resourceGroups/rg-treasury-data-pov-swc"
                   "/providers/Microsoft.Fabric/capacities/fctreasurypovswc")
ACTIVE = ("NotStarted", "InProgress")


def capacity_state(fabric: Fabric, capacity_id: str) -> str:
    cap = next((c for c in fabric.list("/capacities") if c["id"].lower() == capacity_id.lower()), None)
    return cap.get("state", "Unknown") if cap else "NotVisible"


def resume_capacity(fabric: Fabric, capacity_id: str, arm_id: str) -> None:
    state = capacity_state(fabric, capacity_id)
    if state == "Active":
        print("Capacity is Active.")
        return
    print(f"Capacity is {state}; resuming {arm_id.rsplit('/', 1)[-1]}...")
    import requests
    url = f"https://management.azure.com{arm_id}/resume?api-version=2023-11-01"
    resp = requests.post(url, headers={"Authorization": f"Bearer {az_token('https://management.azure.com')}"},
                         timeout=120)
    if resp.status_code not in (200, 202):
        sys.exit(f"Resume failed: {resp.status_code} {resp.text[:300]}")
    for _ in range(60):
        time.sleep(10)
        if capacity_state(fabric, capacity_id) == "Active":
            print("Capacity is Active.")
            return
    sys.exit("Capacity did not become Active within 10 minutes.")


def runs(fabric: Fabric, pipeline: dict) -> list[dict]:
    return fabric.list(f"/workspaces/{pipeline['workspaceId']}/items/{pipeline['id']}/jobs/instances")


def parse_utc(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    return dt.datetime.fromisoformat(value.rstrip("Z")[:26]).replace(tzinfo=dt.timezone.utc)


def find_in_flight(fabric: Fabric, pipeline: dict) -> dict | None:
    return next((r for r in runs(fabric, pipeline) if r.get("status") in ACTIVE), None)


def run_orchestrator(fabric: Fabric, pipeline: dict, join_window: int, timeout: int) -> None:
    run = None
    deadline = time.time() + join_window
    while join_window and time.time() < deadline:
        run = find_in_flight(fabric, pipeline)
        if run:
            print(f"Joining in-flight run {run['id']} (invoke type {run.get('invokeType')}).")
            break
        print(f"  no trigger-started run yet; waiting up to {int(deadline - time.time())}s more")
        time.sleep(20)
    if run is None:
        run = find_in_flight(fabric, pipeline)
    if run is None:
        resp = fabric.request("POST", f"/workspaces/{pipeline['workspaceId']}/items/{pipeline['id']}"
                                      "/jobs/instances?jobType=Pipeline", {})
        run_url = resp.headers["Location"]
        run = fabric.request("GET", run_url).json()
        print(f"Started {ORCHESTRATOR} run {run['id']}.")
    run_url = f"{API}/workspaces/{pipeline['workspaceId']}/items/{pipeline['id']}/jobs/instances/{run['id']}"

    started = time.time()
    status, last_print = run.get("status"), 0.0
    while status in ACTIVE:
        if time.time() - started > timeout:
            sys.exit(f"Run {run['id']} still {status} after {timeout}s; check the Fabric monitoring hub.")
        time.sleep(30)
        run = fabric.request("GET", run_url).json()
        if run.get("status") != status or time.time() - last_print > 300:
            status, last_print = run.get("status"), time.time()
            print(f"  {dt.datetime.now(dt.timezone.utc):%H:%M:%S}Z {status} "
                  f"({int((time.time() - started) // 60)} min)")
    if status != "Completed":
        sys.exit(f"Run {run['id']} ended {status}: {json.dumps(run.get('failureReason'))}")
    start, end = parse_utc(run.get("startTimeUtc")), parse_utc(run.get("endTimeUtc"))
    took = f" in {int((end - start).total_seconds() // 60)} min" if start and end else ""
    print(f"{ORCHESTRATOR} run {run['id']} Completed{took}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--resume", action="store_true", help="Resume the Fabric capacity if it is paused.")
    parser.add_argument("--capacity-arm-id", default=CAPACITY_ARM_ID)
    parser.add_argument("--redeploy", action="store_true",
                        help="Redeploy notebooks and pipelines first, and reapply the views afterwards.")
    parser.add_argument("--views", action="store_true", help="Reapply fabric/sql/wh_treasury_gold_views.sql.")
    parser.add_argument("--skip-run", action="store_true", help="Do not run the orchestrator (code/views only).")
    parser.add_argument("--join-window", type=int, default=0,
                        help="Seconds to wait for a trigger-started run to join before starting one (default 0).")
    parser.add_argument("--timeout", type=int, default=3600, help="Maximum seconds to wait for the run.")
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    capacity_id = manifest["capacity"]["id"]
    fabric = Fabric()

    if args.resume:
        resume_capacity(fabric, capacity_id, args.capacity_arm_id)
    else:
        state = capacity_state(fabric, capacity_id)
        if state != "Active":
            sys.exit(f"Capacity {manifest['capacity']['name']} is {state}. Re-run with --resume.")

    py = sys.executable
    if args.redeploy:
        print("\nRedeploying notebooks and pipelines")
        result = subprocess.run([py, str(ROOT / "scripts" / "deploy_fabric_medallion.py"),
                                 "--capacity-id", capacity_id])
        # Exit code 1 is expected once pipelines have prior runs (verify() flags them WARN).
        if result.returncode not in (0, 1):
            sys.exit("deploy_fabric_medallion.py failed.")

    if not args.skip_run:
        print(f"\nRunning {ORCHESTRATOR}")
        run_orchestrator(fabric, manifest["pipelines"][ORCHESTRATOR], args.join_window, args.timeout)

    print("\nWarehouse views")
    views_cmd = [py, str(ROOT / "scripts" / "apply_gold_warehouse_views.py")]
    if not (args.redeploy or args.views):
        views_cmd.append("--verify-only")
    if subprocess.run(views_cmd).returncode != 0:
        sys.exit("Gold view verification failed.")
    print("\nGold refresh complete.")


if __name__ == "__main__":
    main()
