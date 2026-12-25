"""Explicit local PostgreSQL schema migration command; never transfers SQLite data."""
import argparse
import json
import sys

from .persistence import StorageError, postgres_dsn


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify schema without changes")
    args = parser.parse_args()
    try:
        dsn = postgres_dsn()
        try:
            from .postgres_migrations import check_schema, migrate
        except ImportError:
            raise StorageError("Install requirements-api.txt for PostgreSQL support") from None
        result = check_schema(dsn) if args.check else migrate(dsn)
    except StorageError as error:
        print(f"game-factory: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
