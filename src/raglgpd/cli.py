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
    commands.add_parser("check", help="verify that every gold quote exists in the corpus")
    retrieval = commands.add_parser("eval-retrieval", help="run the retrieval ablation")
    retrieval.add_argument("--split", choices=["tune", "test"], required=True)
    for name, text in (
        ("eval-answers", "generate and measure answers"),
        ("judge", "check faithfulness with a second LLM"),
    ):
        step = commands.add_parser(name, help=text)
        step.add_argument("--split", choices=["tune", "test"], required=True)
        step.add_argument("--configs", nargs="+", required=True)
    commands.add_parser("serve", help="start the API and web page")
    args = parser.parse_args()

    if args.command == "download":
        from raglgpd import download as downloader

        downloader.main(args.update_lock)
    elif args.command == "ingest":
        from raglgpd import ingest

        ingest.build()
    elif args.command == "check":
        from raglgpd import dataset, ingest

        dataset.check(ingest.load())
    elif args.command == "eval-retrieval":
        from raglgpd import evaluate

        evaluate.run(args.split)
    elif args.command == "eval-answers":
        from raglgpd import evaluate_answers

        evaluate_answers.run(args.split, args.configs)
    elif args.command == "judge":
        from raglgpd import judge

        judge.run(args.split, args.configs)
    elif args.command == "serve":
        import uvicorn

        uvicorn.run("raglgpd.api:app", host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
