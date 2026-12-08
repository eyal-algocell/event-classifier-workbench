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
    docs = sub.add_parser("docs", help="write the user guide from the catalog and tutorials")
    docs.add_argument("--out", type=Path, default=Path("docs") / "USER_GUIDE.md")
    docs.add_argument("--check", action="store_true", help="exit 1 if the file is out of date")
    api = sub.add_parser(
        "api",
        help="call ECW's HTTP API from a terminal or an agent (no browser)",
        description="Call one ECW API route and print {status, body} as JSON. Without --url "
        "ECW starts inside this process on 127.0.0.1 and reopens the session the previous "
        'call used. A body\'s "revision": "auto" is filled in; background tasks are '
        "waited for. Exit 1 on an error.",
    )
    api.add_argument("method", help="GET, POST, PUT or DELETE")
    api.add_argument("path", help="e.g. /api/ranking")
    api.add_argument("--json", help="request body as a JSON string")
    api.add_argument("--json-file", help="request body from a JSON file")
    api.add_argument("--upload", help="send this file as the body (POST /api/dataset)")
    api.add_argument("--query", action="append", help="query parameter key=value (repeatable)")
    api.add_argument("--out", help="save the answer (a report, a CSV, a PDF) to this file")
    api.add_argument("--url", help="attach to a running `ecw serve` (127.0.0.1 only)")
    api.add_argument("--no-wait", action="store_true", help="return a task id, do not wait")
    api.add_argument("--no-reopen", action="store_true", help="do not reopen the last session")
    return parser


def _docs(args: argparse.Namespace) -> int:
    from ecw.docs_gen import generate_guide

    text = generate_guide()
    if args.check:
        current = args.out.read_text(encoding="utf-8") if args.out.is_file() else None
        if current != text:
            print(f"{args.out} is out of date: run `ecw docs`")
            return 1
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")
    return 0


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
    if args.command == "docs":
        return _docs(args)
    if args.command == "api":
        from ecw.agent import api_main

        return api_main(args)
    if args.command == "serve":
        from ecw.api.server import serve_main

        return serve_main(args.port, open_browser=not args.no_browser)
    parser.print_help()
    return 0
