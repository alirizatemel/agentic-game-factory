"""Optional PostgreSQL driver boundary; all database failures are sanitized."""
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from .persistence import StorageError

DEFAULT_SCHEMA = "agf"
# Coarse Foundation writer/migration mutex scoped to the connected database.
# Future task leases replace this prototype-wide writer serialization.
FOUNDATION_LOCK = 0x41474620


@contextmanager
def connect_postgres(dsn: str, schema: str = DEFAULT_SCHEMA) -> Iterator[psycopg.Connection]:
    if not dsn.strip():
        raise StorageError("AGF_POSTGRES_DSN is required for PostgreSQL")
    try:
        with psycopg.connect(dsn, autocommit=True, row_factory=dict_row,
                             connect_timeout=5) as db:
            # Only the explicitly chosen schema (agf, or an isolated test schema).
            db.execute(sql.SQL("SET search_path TO {}, pg_catalog").format(sql.Identifier(schema)))
            db.execute("SET lock_timeout TO '10s'")
            db.execute("SET statement_timeout TO '30s'")
            yield db
    except psycopg.Error:
        # Avoid exposing credentials, connection addresses or database content.
        raise StorageError("PostgreSQL operation failed; check local database and migration configuration") from None


def lock_foundation(db: psycopg.Connection) -> None:
    db.execute("SELECT pg_advisory_xact_lock(%s)", (FOUNDATION_LOCK,))
