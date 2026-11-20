"""M6-T18: generated Python snippet vs engine on 10,000 rows (REQ-8.5-05, R9 Python half)."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from ecw.core.criteria import CriterionSpec
from ecw.core.export import export_definition, load_definition
from ecw.core.export.python_snippet import generate
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.models.tree import fit_tree_rules
from ecw.core.rule_model import Condition, RuleModel
from ecw.core.rules import BandRule, ThresholdRule
from tests.unit.models.helpers import xy

X, Y, NAMES = xy("D17", n=10_000)
COLS = [0, 1, 2, 5]
XS, NS = X[:, COLS], [NAMES[i] for i in COLS]


def cases():  # type: ignore[no-untyped-def]
    tr = np.arange(len(Y)) < 6000
    lin = fit_and_freeze(
        "logistic", XS[tr], Y[tr], XS[~tr], Y[~tr], NS, CriterionSpec("youden"), seed=1
    ).model
    shift = float(1.0 - np.nanmin(XS[:, 1]))
    rich = fit_and_freeze(
        "logistic",
        XS[tr],
        Y[tr],
        XS[~tr],
        Y[~tr],
        NS,
        CriterionSpec("youden"),
        seed=1,
        pre_opts={
            "pairs": "all",
            "missing_indicator": True,
            "transforms": {NS[1]: ("log", {"c": shift})},
        },
    ).model
    tree = fit_tree_rules(XS[tr], Y[tr], NS, depth=3, seed=0).rules
    two = RuleModel([[Condition(NS[0], ">=", 3.0), Condition(NS[1], "<", 12.0)]], NS)
    return {
        "threshold": ThresholdRule("upper", 4.1),
        "band": BandRule("inside", 1.0, 3.5),
        "linear": lin,
        "linear_rich": rich,
        "tree": tree,
        "two_feature": two,
    }


@pytest.mark.parametrize(
    "name", ["threshold", "band", "linear", "linear_rich", "tree", "two_feature"]
)
def test_r9_labels_identical(name: str, tmp_path: Path) -> None:
    model = cases()[name]
    names = NS if name not in ("threshold", "band") else [NS[0]]
    d = export_definition(model, features=names, seed=1)
    src = generate(d)
    ast.parse(src)
    (tmp_path / "rule.py").write_text(src, encoding="utf-8")
    cols = XS[:, : len(names)]
    rows = [
        {n: (None if np.isnan(v) else float(v)) for n, v in zip(names, r, strict=True)}
        for r in cols
    ]
    (tmp_path / "rows.json").write_text(json.dumps(rows), encoding="utf-8")
    runner = (
        "import json, sys; sys.path.insert(0, sys.argv[1]); import rule\n"
        "rows = json.load(open(sys.argv[2]))\n"
        "print(json.dumps([[rule.predict(r), rule.score(r)] for r in rows]))\n"
    )
    # -I -S: isolated, no site packages: the snippet must need only the standard library.
    out = subprocess.run(
        [sys.executable, "-I", "-S", "-c", runner, str(tmp_path), str(tmp_path / "rows.json")],
        capture_output=True,
        text=True,
        check=True,
    )
    got = json.loads(out.stdout)
    engine = load_definition(d)
    engine_in = cols[:, 0] if name in ("threshold", "band") else cols  # 1-D for one feature
    assert [g[0] for g in got] == engine.predict(engine_in).tolist()
    if name.startswith("linear"):
        np.testing.assert_allclose([g[1] for g in got], engine.score(cols), rtol=0, atol=1e-9)
    assert d["sha256"][:16] in src


def test_snippet_lints_clean(tmp_path: Path) -> None:
    d = export_definition(cases()["linear_rich"], features=NS, seed=1)
    p = tmp_path / "rule.py"
    p.write_text(generate(d), encoding="utf-8")
    # Generated code keeps exact float reprs, so line length (E501) is not checked.
    r = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--select", "E,F,W", "--ignore", "E501", str(p)],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout
