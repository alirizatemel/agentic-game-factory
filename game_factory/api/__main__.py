"""Start the mock-only local control plane. Never binds to a public interface."""
import argparse
from pathlib import Path

import uvicorn

from .app import create_app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("factory-api.sqlite3"))
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    uvicorn.run(create_app(args.db), host="127.0.0.1", port=args.port,
                proxy_headers=False, server_header=False, ws="none")


if __name__ == "__main__":
    main()
