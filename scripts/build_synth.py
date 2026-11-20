"""Regenerate the shipped synthetic datasets in ecw/synth/data (M1-T12).

D01–D13, D16 and D17 ship as CSV, XLSX and truth.json; D18 ships its truth only and
is generated on demand with ``ecw synth D18`` (N08).
"""

from __future__ import annotations

from pathlib import Path

from ecw.synth import DEFAULT_SEED, generate
from ecw.synth.export import write_dataset
from ecw.synth.truth import write_truth

DATA = Path(__file__).resolve().parents[1] / "ecw" / "synth" / "data"
SHIPPED = [
    "D01",
    "D02",
    "D03",
    "D04",
    "D05",
    "D06",
    "D07",
    "D08",
    "D09",
    "D10",
    "D11",
    "D12",
    "D13",
    "D16",
    "D17",
]


def main() -> None:
    for dataset_id in SHIPPED:
        write_dataset(generate(dataset_id, seed=DEFAULT_SEED), DATA, formats=("csv", "xlsx"))
        print(f"wrote {dataset_id}")
    write_truth(DATA / "D18.truth.json", generate("D18", seed=DEFAULT_SEED).truth)
    print("wrote D18 truth")


if __name__ == "__main__":
    main()
