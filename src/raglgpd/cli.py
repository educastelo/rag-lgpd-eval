"""Command line entry point: `rag <command>`."""

from __future__ import annotations

import argparse


def main() -> None:
    """Dispatch to a step. Imports are local so light commands start without torch."""
    parser = argparse.ArgumentParser(prog="rag", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    download = commands.add_parser("download", help="download the official documents")
    download.add_argument("--update-lock", action="store_true")
    commands.add_parser("ingest", help="parse the raw files into data/corpus.json")
    args = parser.parse_args()

    if args.command == "download":
        from raglgpd import download as step

        step.main(args.update_lock)
    elif args.command == "ingest":
        from raglgpd import ingest

        ingest.build()


if __name__ == "__main__":
    main()
