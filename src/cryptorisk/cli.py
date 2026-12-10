"""Operator CLI for an authorized smoke check and database backups."""

import argparse
from pathlib import Path

import duckdb
from pydantic import ValidationError

from cryptorisk.market import daily_window, refresh
from cryptorisk.models import Origin
from cryptorisk.providers import REGISTRY
from cryptorisk.settings import Settings
from cryptorisk.store import MarketStore, StoreConflict, restore_backup, utc_now


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("smoke", help="Verify the approved BTC/USD adapter and store")
    backup = commands.add_parser("backup", help="Copy a checkpointed database to a new file")
    backup.add_argument("database", type=Path)
    backup.add_argument("destination", type=Path)
    restore = commands.add_parser("restore", help="Validate and restore a backup to a new file")
    restore.add_argument("database", type=Path)
    restore.add_argument("destination", type=Path)
    for command in (backup, restore):
        command.add_argument("--origin", type=Origin, choices=list(Origin), required=True)
    args = parser.parse_args()
    try:
        if args.command == "smoke":
            return smoke()
        if args.command == "backup":
            if not args.database.is_file():
                print("Backup requires an existing database.")
                return 1
            with MarketStore(args.database, args.origin) as store:
                store.backup(args.destination)
            print("Created checkpointed backup.")
        else:
            restore_backup(args.database, args.destination, args.origin)
            print("Restored checkpointed backup.")
    except (OSError, duckdb.Error, StoreConflict, ValidationError):
        print(
            "Operation failed. Check configuration, database origin and destination availability."
        )
        return 1
    return 0


def smoke() -> int:
    settings = Settings.from_env()
    now = utc_now()
    approval = settings.approval(now)
    if approval is None:
        print("Live check blocked: valid local or production provider approval required.")
        return 1
    window = daily_window(now, 7)
    dataset = REGISTRY[settings.provider].dataset
    path = settings.database(Origin.OBSERVED, approval)
    with MarketStore(path, Origin.OBSERVED) as store:
        result = refresh(settings, store, window)
        proof = result.acquisition
        if proof:
            print(
                f"Receipt {proof.receipt.receipt_id}: accepted {proof.accepted}, "
                f"confirmed {proof.confirmed}, rejected {proof.rejected}, quarantined {proof.quarantined}."
            )
        if result.error or result.cached or not proof or not proof.covers(window):
            print(
                f"Fresh provider check failed: {result.error or 'no complete fresh acquisition'}."
            )
            if result.next_request_at:
                print(f"Next permitted request: {result.next_request_at.isoformat()}.")
            return 1
    with MarketStore(path, Origin.OBSERVED) as store:
        now = utc_now()
        snapshot = store.snapshot(dataset, window, now, now)
        if (
            snapshot.freshness(now) != "Current"
            or not snapshot.analytically_eligible
            or not snapshot.last_success
            or not snapshot.last_success.raw_hashes
        ):
            print(
                "Provider check incomplete: "
                f"{snapshot.eligible_count}/{snapshot.expected_count} eligible candles, "
                f"{len(snapshot.quarantined)} quarantined, freshness {snapshot.freshness(now)}."
            )
            return 1
        print(f"Adapter and persistence verified: {len(snapshot.candles)} / 7 closed candles.")
        print(
            f"Missing intervals: {len(snapshot.missing)}. Last refresh: {snapshot.last_success.retrieved_at.isoformat()}"
        )
        print("Open the app in Live mode using the same settings to verify the UI.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
