"""Command line entry point: `rag <command>`."""

from __future__ import annotations

import argparse

from raglgpd.lock import exclusive


def main() -> None:
    """Dispatch to a step. Imports are local so light commands start without torch."""
    parser = argparse.ArgumentParser(prog="rag", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    download = commands.add_parser("download", help="download the official documents")
    download.add_argument("--update-lock", action="store_true")
    download.add_argument("--refresh", action="store_true", help="fetch changed files again")
    ingestion = commands.add_parser("ingest", help="parse the raw files into data/corpus.json")
    ingestion.add_argument("--update-lock", action="store_true")
    commands.add_parser("check", help="verify that every gold quote exists in the corpus")
    sheet = commands.add_parser("review-sheet", help="write eval/review.csv for human review")
    sheet.add_argument("--refresh", action="store_true", help="update it, keeping human columns")
    retrieval = commands.add_parser("eval-retrieval", help="run the retrieval ablation")
    retrieval.add_argument("--split", choices=["tune", "test"], required=True)
    retrieval.add_argument("--budget", type=int, default=1200, help="context size in words")
    for name, text in (
        ("eval-answers", "generate and measure answers"),
        ("rescore", "recompute metrics from saved answers, without generating"),
        ("judge", "check faithfulness with a second LLM"),
    ):
        step = commands.add_parser(name, help=text)
        step.add_argument("--split", choices=["tune", "test"], required=True)
        step.add_argument("--configs", nargs="+", required=True)
        if name == "judge":
            step.add_argument("--force", action="store_true", help="replace saved verdicts")
    serve = commands.add_parser("serve", help="start the API and web page")
    # The API has no authentication, so reaching it from outside must be an explicit choice.
    serve.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    if args.command == "download":
        from raglgpd import download as downloader

        downloader.main(args.update_lock, args.refresh)
    elif args.command == "ingest":
        from raglgpd import ingest

        ingest.build(args.update_lock)
    elif args.command == "check":
        from raglgpd import dataset, ingest

        dataset.check(ingest.load())
    elif args.command == "review-sheet":
        from raglgpd import dataset, ingest

        dataset.write_review(ingest.load(), args.refresh)
    elif args.command == "eval-retrieval":
        from raglgpd import evaluate

        with exclusive():
            evaluate.run(args.split, args.budget)
    elif args.command == "eval-answers":
        from raglgpd import evaluate_answers

        with exclusive():
            evaluate_answers.run(args.split, args.configs)
    elif args.command == "rescore":
        from raglgpd import evaluate_answers

        with exclusive():
            evaluate_answers.rescore(args.split, args.configs)
    elif args.command == "judge":
        from raglgpd import judge

        with exclusive():
            judge.run(args.split, args.configs, args.force)
    elif args.command == "serve":
        import uvicorn

        uvicorn.run("raglgpd.api:app", host=args.host, port=8000)


if __name__ == "__main__":
    main()
