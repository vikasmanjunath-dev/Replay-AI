#!/usr/bin/env python3
"""Run a bounded, local SQLite queue-claim diagnostic (not a capacity test)."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RELAY_DIR = Path(__file__).resolve().parents[1] / "relay-ai"
sys.path.insert(0, str(RELAY_DIR))

from schemas import EvidenceEvent, PipelineStatus, PipelineTaskResponse  # noqa: E402
from storage import SQLiteTaskStore  # noqa: E402


def run_once(task_count: int, worker_count: int) -> dict[str, object]:
    """Create a fresh temporary queue, drain it concurrently, and report invariants."""
    with tempfile.TemporaryDirectory(prefix="relay-queue-drill-") as temporary_root:
        database = str(Path(temporary_root) / "queue.sqlite3")
        coordinator = SQLiteTaskStore(database)
        worker_stores = [SQLiteTaskStore(database) for _ in range(worker_count)]
        task_ids = [f"drill-{index:06d}" for index in range(task_count)]

        for task_id in task_ids:
            now = datetime.datetime.now(datetime.timezone.utc).isoformat()
            task = PipelineTaskResponse(
                task_id=task_id,
                status=PipelineStatus.QUEUED,
                current_stage="QUEUED",
                bug_report="Local queue claim diagnostic",
                created_at=now,
                updated_at=now,
            )
            task.evidence_timeline.append(EvidenceEvent(
                timestamp=now,
                stage="INGESTION",
                status="QUEUED",
                actor="local-operator",
                correlation_id=task_id,
                details={"files_count": 1},
            ))
            coordinator.create_task(task, {"main.py": "print('ok')"}, max_attempts=1)

        def drain(store: SQLiteTaskStore) -> list[dict[str, object]]:
            claims = []
            while claim := store.claim_job():
                claims.append(claim)
            return claims

        started = time.perf_counter()
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            batches = list(executor.map(drain, worker_stores))
        elapsed = time.perf_counter() - started

        claims = [claim for batch in batches for claim in batch]
        claimed_ids = [str(claim["task_id"]) for claim in claims]
        events_ordered = all(
            [event.stage for event in coordinator.get_events(task_id, limit=10)]
            == ["WORKER_CLAIM", "INGESTION"]
            and coordinator.count_events(task_id) == 2
            for task_id in task_ids
        )
        drained = all(store.claim_job() is None for store in worker_stores)
        exactly_once = (
            len(claimed_ids) == task_count
            and len(set(claimed_ids)) == task_count
            and set(claimed_ids) == set(task_ids)
            and all(claim["attempt"] == 1 for claim in claims)
        )
        return {
            "tasks": task_count,
            "workers": worker_count,
            "elapsed_seconds": round(elapsed, 6),
            "claims_per_second": round(task_count / elapsed, 2) if elapsed else None,
            "exactly_once": exactly_once,
            "events_ordered": events_ordered,
            "queue_drained": drained,
            "diagnostic_only": True,
        }


def _bounded_int(label: str, minimum: int, maximum: int):
    def parse(value: str) -> int:
        try:
            parsed = int(value)
        except ValueError as error:
            raise argparse.ArgumentTypeError(f"{label} must be an integer") from error
        if not minimum <= parsed <= maximum:
            raise argparse.ArgumentTypeError(f"{label} must be between {minimum} and {maximum}")
        return parsed

    return parse


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", type=_bounded_int("tasks", 1, 10_000), default=64)
    parser.add_argument("--workers", type=_bounded_int("workers", 1, 128), default=16)
    parser.add_argument("--repeats", type=_bounded_int("repeats", 1, 10), default=3)
    arguments = parser.parse_args()

    results = [run_once(arguments.tasks, arguments.workers) for _ in range(arguments.repeats)]
    passed = all(
        result["exactly_once"] and result["events_ordered"] and result["queue_drained"]
        for result in results
    )
    print(json.dumps({
        "status": "PASS" if passed else "FAIL",
        "diagnostic_only": True,
        "note": "Local temporary-SQLite correctness/throughput observation; not production capacity evidence.",
        "runs": results,
    }, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
