"""A no-network, SQLite-backed workflow with a durable human review gate."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .application import WorkflowService
from .domain import FIXTURES, WorkflowError
from .sqlite_repository import open_repository


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=Path("factory.sqlite3"))
    sub = p.add_subparsers(dest="command", required=True)
    command = sub.add_parser("submit")
    command.add_argument("--key", required=True)
    command.add_argument("--brief", required=True)
    command.add_argument("--provider", choices=["mock"], default="mock")
    command.add_argument("--fixture", choices=FIXTURES,
                         default="success")
    for name in ("run", "show", "review"):
        command = sub.add_parser(name)
        command.add_argument("id", type=int)
        if name == "review":
            command.add_argument("decision", choices=["approve", "reject"])
            command.add_argument("--sha256", required=True)
            command.add_argument("--note", required=True)
    return p


def main():
    args = parser().parse_args()
    try:
        with open_repository(args.db) as repository:
            service = WorkflowService(repository)
            if args.command == "submit":
                result = service.submit(args.key, args.brief, args.fixture)
            elif args.command == "run":
                result = service.run(args.id)
            elif args.command == "review":
                result = service.review(args.id, args.decision, args.sha256, args.note)
            else:
                result = service.show(args.id)
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 1 if args.command == "run" and result["status"] == "failed" else 0
    except (WorkflowError, sqlite3.Error) as error:
        print(f"game-factory: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
