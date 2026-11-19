"""Command-line entry point: ``ecw``."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from ecw import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ecw", description="Event Classifier Workbench")
    parser.add_argument("--version", action="version", version=f"ecw {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    build_parser().parse_args(argv)
    return 0
