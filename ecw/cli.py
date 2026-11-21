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
    serve = sub.add_parser("serve", help="start ECW on this computer (127.0.0.1 only)")
    serve.add_argument("--port", type=int, default=8765, help="port; 0 picks a free one")
    serve.add_argument("--no-browser", action="store_true", help="do not open a browser")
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
    if args.command == "serve":
        from ecw.api.server import serve_main

        return serve_main(args.port, open_browser=not args.no_browser)
    parser.print_help()
    return 0
