"""Command-line entry point: ``ecw``."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from ecw import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ecw", description="Event Classifier Workbench")
    parser.add_argument("--version", action="version", version=f"ecw {__version__}")
    sub = parser.add_subparsers(dest="command")
    synth = sub.add_parser("synth", help="write a synthetic dataset and its truth file")
    synth.add_argument("dataset_id", help="D01-D13, D16, D17 or D18")
    synth.add_argument("--out", type=Path, default=Path("."), help="output directory")
    synth.add_argument("--format", choices=["csv", "xlsx", "both"], default="csv")
    synth.add_argument("--seed", type=int, default=None)
    return parser


def _synth(args: argparse.Namespace) -> int:
    from ecw.synth import DEFAULT_SEED, generate
    from ecw.synth.export import write_dataset

    seed = DEFAULT_SEED if args.seed is None else args.seed
    formats = ("csv", "xlsx") if args.format == "both" else (args.format,)
    ds = generate(args.dataset_id, seed=seed)
    write_dataset(ds, args.out, formats=formats)
    print(f"wrote {ds.id} ({len(ds.frame):,} rows) to {args.out}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "synth":
        return _synth(args)
    parser.print_help()
    return 0
