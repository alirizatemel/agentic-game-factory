"""Inspect/register immutable PostgreSQL project plans; no automatic dispatch."""
import argparse
import json
from pathlib import Path
import sys

from ..domain import ValidationError, WorkflowError
from ..persistence import StorageError, postgres_repository_factory
from .application import ProjectService

MAX_PLAN_BYTES = 4 * 1024 * 1024


def read_plan(path: Path):
    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValidationError("duplicate JSON property")
            obj[key] = value
        return obj
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_PLAN_BYTES + 1)
        if len(data) > MAX_PLAN_BYTES:
            raise ValidationError("plan file is too large")
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_object)
    except (OSError, UnicodeError, ValueError, RecursionError):
        raise ValidationError("cannot read a valid UTF-8 JSON plan") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    apply = sub.add_parser("apply")
    apply.add_argument("plan", type=Path)
    show = sub.add_parser("show")
    show.add_argument("project")
    ready = sub.add_parser("ready")
    ready.add_argument("project")
    ready.add_argument("--agent")
    args = parser.parse_args()
    try:
        raw = read_plan(args.plan) if args.command == "apply" else None
        with postgres_repository_factory()() as repo:
            service = ProjectService(repo)
            if args.command == "apply":
                result = service.apply(raw)
            elif args.command == "show":
                result = service.show(args.project)
            else:
                result = service.ready(args.project, args.agent)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 0
    except (StorageError, WorkflowError) as error:
        print(f"game-factory: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
