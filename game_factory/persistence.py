"""Storage selection at the composition boundary; no optional imports for SQLite."""
from functools import partial
import os
from typing import Callable, ContextManager

from .ports import WorkflowRepository

RepositoryFactory = Callable[[], ContextManager[WorkflowRepository]]


class StorageError(Exception):
    """Sanitized persistence/configuration failure safe to show locally."""


class MigrationError(StorageError):
    """Missing, incompatible or invalid schema migration state."""


def postgres_dsn() -> str:
    dsn = os.environ.get("AGF_POSTGRES_DSN", "").strip()
    if not dsn:
        raise StorageError("AGF_POSTGRES_DSN is required for PostgreSQL")
    return dsn


def postgres_repository_factory() -> RepositoryFactory:
    dsn = postgres_dsn()
    try:
        from .postgres_repository import open_postgres_repository
    except ImportError:
        raise StorageError("Install requirements-api.txt for PostgreSQL support") from None
    return partial(open_postgres_repository, dsn)
