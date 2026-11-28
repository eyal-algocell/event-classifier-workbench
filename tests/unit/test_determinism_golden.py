"""M12-T04: determinism across runs and platforms (REQ-15-11, REQ-14.1-03; N57).

The scripted D17 analysis (scripts/update_golden.py) runs in two fresh processes and must
give bit-identical numbers on one platform; every number must be within 1e-9 of
tests/golden/d17_analysis.json (absolute for rates, relative otherwise), which CI checks
on Windows and Linux. The golden file is ECW's own output and is used by this test only.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "update_golden.py"
GOLDEN = ROOT / "tests" / "golden" / "d17_analysis.json"
TOL = 1e-9


def _run() -> str:
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--print"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=600,
        check=False,
    )
    assert r.returncode == 0, r.stderr[-2000:]
    return r.stdout


def test_two_fresh_processes_are_bit_identical() -> None:
    first, second = _run(), _run()
    assert first == second  # the JSON text: every float to its last bit (repr)
    assert len(json.loads(first)) > 100


def test_cross_platform_golden() -> None:
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    now = json.loads(_run())
    assert set(now) == set(golden), sorted(set(now) ^ set(golden))[:10]
    bad = []
    for key, g in golden.items():
        a, b = now[key]["value"], g["value"]
        if math.isnan(b):
            ok = math.isnan(a)
        elif g["kind"] == "rate":
            ok = abs(a - b) <= TOL
        else:
            ok = math.isclose(a, b, rel_tol=TOL, abs_tol=0.0) or a == b
        if not ok:
            bad.append((key, a, b))
    assert not bad, bad[:10]


def test_only_this_test_reads_the_golden_file() -> None:
    """N57: golden values are never used as correctness evidence anywhere else."""
    users = [
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "tests").rglob("*.py")
        if "d17_analysis" in p.read_text(encoding="utf-8")
    ]
    assert users == ["tests/unit/test_determinism_golden.py"], users
