"""Land a fresh daily treasury batch in Bronze so it flows Bronze -> Silver -> Gold before an end-to-end test.

Each run simulates the subsidiaries' morning extracts for one business date:
  1. Resume the Fabric capacity if it is paused (uploads and pipelines need it Active).
  2. Generate the clean "golden truth" snapshot for --as-of (scripts/generate_treasury_synthetic_data.py).
     Scenario dates are relative to the as-of date, so the planted exceptions (missing feed, duplicate payable,
     forecast miss, approval gates, covenant breach, fee overcharge, expiring guarantees) recur every day.
  3. Degrade it into regional raw extracts (scripts/generate_raw_landing_extracts.py).
  4. Upload the batch, its Group_Wide control totals and defect files, then the control file that fires the
     Activator (scripts/upload_raw_landing.py --batch-root ... --refresh).
  5. Join the orchestrator run and verify the treasury.* views (scripts/refresh_gold.py).

Output goes to data/daily_batches/{as_of}/ (git-ignored); the committed 2026-09-18 baseline is untouched.
The Bronze notebook picks the latest load-date folder per region, Silver overwrites from the latest batch, and
Gold's as-of date becomes the batch date, so agents see current data instead of a stale watermark.

Usage:
  python scripts/land_daily_batch.py                       # today's business date (UTC)
  python scripts/land_daily_batch.py --as-of 2026-10-08
  python scripts/land_daily_batch.py --dry-run             # generate locally and list the upload only
  python scripts/land_daily_batch.py --no-refresh          # upload and fire the trigger, do not wait
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
BATCHES = ROOT / "data" / "daily_batches"
BASELINE = dt.date(2026, 9, 18)


def business_day_on_or_before(value: dt.date) -> dt.date:
    while value.weekday() >= 5:
        value -= dt.timedelta(days=1)
    return value


def run(*args: str) -> None:
    print(f"\n> {' '.join(args)}", flush=True)
    result = subprocess.run([sys.executable, *args], cwd=ROOT)
    if result.returncode:
        sys.exit(result.returncode)


def ensure_capacity_active() -> None:
    sys.path.insert(0, str(SCRIPTS))
    from deploy_fabric_medallion import Fabric
    from refresh_gold import CAPACITY_ARM_ID, MANIFEST, resume_capacity

    capacity_id = json.loads(MANIFEST.read_text(encoding="utf-8"))["capacity"]["id"]
    resume_capacity(Fabric(), capacity_id, CAPACITY_ARM_ID)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--as-of", type=dt.date.fromisoformat,
                        default=dt.datetime.now(dt.timezone.utc).date(),
                        help="Business date to land (default today, UTC). Weekends roll back to Friday.")
    parser.add_argument("--dry-run", action="store_true", help="Generate locally and list the upload; no Azure calls.")
    parser.add_argument("--no-refresh", action="store_true",
                        help="Upload and fire the trigger, but do not wait for Gold (refresh_gold.py does that).")
    parser.add_argument("--no-trigger", action="store_true",
                        help="Do not write the control file; refresh_gold.py starts the orchestrator instead.")
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)

    as_of = business_day_on_or_before(args.as_of)
    if as_of <= BASELINE:
        sys.exit(f"--as-of must be after the committed baseline {BASELINE}; the Bronze notebook loads the latest "
                 "load-date folder, so an earlier batch would never be picked up.")
    batch = BATCHES / as_of.isoformat()
    print(f"Landing daily batch {as_of} -> {batch.relative_to(ROOT)}")

    if not args.dry_run:
        ensure_capacity_active()
    run(str(SCRIPTS / "generate_treasury_synthetic_data.py"), "--as-of", as_of.isoformat(),
        "--out", str(batch / "synthetic_treasury"), "--no-workbook")
    run(str(SCRIPTS / "generate_raw_landing_extracts.py"), "--source", str(batch / "synthetic_treasury"),
        "--out", str(batch / "raw_landing"))

    upload = [str(SCRIPTS / "upload_raw_landing.py"), "--batch-root", str(batch)]
    if args.dry_run:
        run(*upload, "--dry-run")
        return
    if args.no_trigger:
        upload.append("--no-trigger")
    if not args.no_refresh:
        upload.append("--refresh")
    run(*upload)


if __name__ == "__main__":
    main()
