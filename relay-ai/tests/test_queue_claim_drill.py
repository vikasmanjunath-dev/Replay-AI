"""Contract tests for the bounded local queue diagnostic command."""

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "queue_claim_drill.py"


def test_queue_drill_reports_reproducible_invariants():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--tasks", "8", "--workers", "3", "--repeats", "1"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    report = json.loads(result.stdout)
    assert report["status"] == "PASS"
    assert report["diagnostic_only"] is True
    assert len(report["runs"]) == 1
    run = report["runs"][0]
    assert run["tasks"] == 8
    assert run["workers"] == 3
    assert run["elapsed_seconds"] >= 0
    assert run["claims_per_second"] >= 0
    assert run["exactly_once"] is True
    assert run["events_ordered"] is True
    assert run["queue_drained"] is True
    assert run["diagnostic_only"] is True


def test_queue_drill_rejects_unbounded_workload_arguments():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--tasks", "10001"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "tasks must be between 1 and 10000" in result.stderr
