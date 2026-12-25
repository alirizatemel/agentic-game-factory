"""Explicit forward-only migrations. DDL and ledger rows commit atomically."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re

import psycopg
from psycopg import sql

from .persistence import MigrationError
from .postgres_connection import DEFAULT_SCHEMA, connect_postgres, lock_foundation

MIGRATIONS_DIR = Path(__file__).with_name("migrations")


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    statement: str
    checksum: str


def load_migrations(directory: Path = MIGRATIONS_DIR) -> tuple[Migration, ...]:
    migrations = []
    for path in sorted(directory.glob("*.sql")):
        match = re.fullmatch(r"(\d{4})_([a-z][a-z0-9_]*)\.sql", path.name)
        if not match:
            raise MigrationError("Invalid migration filename")
        version, name = int(match[1]), match[2]
        # read_text normalizes CRLF to LF, so Git's Windows checkout mode
        # cannot change the migration checksum.
        statement = path.read_text(encoding="utf-8")
        if version != len(migrations) + 1 or not statement.strip():
            raise MigrationError("Migration versions must be consecutive and nonempty")
        migrations.append(Migration(version, name, statement,
                                    hashlib.sha256(statement.encode("utf-8")).hexdigest()))
    if not migrations:
        raise MigrationError("No PostgreSQL migrations found")
    return tuple(migrations)


def verify_history(db: psycopg.Connection, migrations: tuple[Migration, ...],
                   *, require_current: bool) -> int:
    try:
        rows = db.execute(
            "SELECT version, name, checksum FROM schema_migrations ORDER BY version"
        ).fetchall()
    except (psycopg.errors.UndefinedTable, psycopg.errors.InvalidSchemaName):
        raise MigrationError("PostgreSQL schema is not migrated; run python -m game_factory.migrate") from None
    if len(rows) > len(migrations):
        raise MigrationError("Database migration version is newer than this application")
    for row, migration in zip(rows, migrations):
        if (row["version"], row["name"], row["checksum"]) != (
                migration.version, migration.name, migration.checksum):
            raise MigrationError("PostgreSQL migration history or checksum mismatch")
    version = len(rows)
    if require_current and version != len(migrations):
        raise MigrationError("PostgreSQL schema is not current; run python -m game_factory.migrate")
    return version


def migrate(dsn: str, *, schema: str = DEFAULT_SCHEMA) -> dict:
    migrations = load_migrations()
    with connect_postgres(dsn, schema) as db, db.transaction():
        lock_foundation(db)
        db.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))
        db.execute("CREATE TABLE IF NOT EXISTS schema_migrations ("
                   "version INTEGER PRIMARY KEY, name TEXT NOT NULL, "
                   "checksum TEXT NOT NULL, applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        version = verify_history(db, migrations, require_current=False)
        pending = migrations[version:]
        for migration in pending:
            db.execute(migration.statement, prepare=False)
            db.execute("INSERT INTO schema_migrations(version,name,checksum) VALUES (%s,%s,%s)",
                       (migration.version, migration.name, migration.checksum))
        return {"schema": schema, "current_version": len(migrations),
                "newly_applied": [m.version for m in pending]}


def check_schema(dsn: str, *, schema: str = DEFAULT_SCHEMA) -> dict:
    with connect_postgres(dsn, schema) as db:
        version = verify_history(db, load_migrations(), require_current=True)
    return {"schema": schema, "current_version": version}
