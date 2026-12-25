"""Start the mock-only local control plane. Never binds to a public interface."""
import argparse
import sys
from pathlib import Path

import uvicorn

from .app import create_app
from ..persistence import StorageError, postgres_repository_factory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="SQLite file (default: factory-api.sqlite3)")
    parser.add_argument("--storage", choices=["sqlite", "postgres"], default="sqlite")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    if args.storage == "postgres" and args.db is not None:
        parser.error("--db is only for SQLite; set AGF_POSTGRES_DSN for PostgreSQL")
    try:
        factory = postgres_repository_factory() if args.storage == "postgres" else None
        if factory is not None:
            # Fail at startup, rather than silently creating or migrating storage.
            with factory():
                pass
    except StorageError as error:
        print(f"game-factory: {error}", file=sys.stderr)
        return 2
    uvicorn.run(create_app(args.db or Path("factory-api.sqlite3"), repository_factory=factory),
                host="127.0.0.1", port=args.port,
                proxy_headers=False, server_header=False, ws="none")


if __name__ == "__main__":
    raise SystemExit(main())
