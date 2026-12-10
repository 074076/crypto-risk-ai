"""Opt-in CoinLore local evidence run. Outputs metadata and digests, never raw payloads."""

import argparse
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptorisk.live import (
    HISTORY_IDS,
    KNOWN_ASSETS,
    OHLCV,
    POLL_SECONDS,
    TICKER,
    CoinLoreEvaluation,
)
from cryptorisk.models import ErrorCode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--updates", type=int, choices=(1, 3), default=3)
    args = parser.parse_args()
    if os.environ.get("CRYPTORISK_COINLORE_LOCAL") != "1":
        print("BLOCKED: authorized CoinLore local evaluation is disabled")
        return 2
    with TemporaryDirectory(prefix="cryptorisk-live-check-") as directory:
        return run(CoinLoreEvaluation(Path(directory)), args.updates)


def run(service: CoinLoreEvaluation, updates: int) -> int:
    checked = []
    values = set()
    for attempt in range(updates + 2):
        view = service.current_quotes()
        batch = view.batch
        if view.error or batch is None:
            status = "BLOCKED" if view.error == ErrorCode.NETWORK else "FAILED"
            print(f"{status}: {TICKER}: {view.error or 'no eligible acquisition'}")
            return 2 if status == "BLOCKED" else 1
        if batch.stale(service.clock()) or len(batch.rows) != len(KNOWN_ASSETS):
            print("FAILED: stale or incomplete ticker batch")
            return 1
        if not checked or batch.sourced_at > checked[-1]:
            checked.append(batch.sourced_at)
            values.add(tuple(sorted((row.symbol, row.price) for row in batch.rows)))
            print(
                f"{TICKER} HTTP 200 USD assets={len(batch.rows)} "
                f"source={batch.sourced_at.isoformat()} received={batch.retrieved_at.isoformat()} "
                f"sha256={batch.digest}",
                flush=True,
            )
        if len(checked) >= updates and (updates == 1 or len(values) > 1):
            break
        if attempt < updates + 1:
            time.sleep(POLL_SECONDS + 2)
    else:
        print("FAILED: insufficient distinct source timestamps or changing quotes")
        return 1
    # Shared endpoint pacing applies between distinct asset histories.
    for asset_id in HISTORY_IDS:
        time.sleep(2)
        snapshot, error = service.history_snapshot(asset_id, 365)
        if error or snapshot is None or snapshot.eligible_count < 7:
            status = "BLOCKED" if error == ErrorCode.NETWORK else "FAILED"
            print(
                f"{status}: {OHLCV} asset={KNOWN_ASSETS[asset_id][0]} {error or 'insufficient history'}"
            )
            return 2 if status == "BLOCKED" else 1
        receipt = snapshot.last_success
        if not receipt or not receipt.raw_hashes:
            print("FAILED: no history receipt")
            return 1
        print(
            f"{OHLCV} HTTP 200 asset={KNOWN_ASSETS[asset_id][0]} USD "
            f"eligible={snapshot.eligible_count}/{snapshot.expected_count} "
            f"missing={len(snapshot.missing)} quarantined={len(snapshot.quarantined)} "
            f"received={receipt.retrieved_at.isoformat()} sha256={receipt.raw_hashes[0]}",
            flush=True,
        )
    print(f"PASSED: authorized local REST evaluation with {len(checked)} source timestamps.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
