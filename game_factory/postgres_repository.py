"""PostgreSQL implementation of the Foundation workflow repository port."""
from contextlib import contextmanager
from typing import Iterator

import psycopg

from .domain import Artifact, AuditEntry, Job, JobStatus
from .postgres_connection import DEFAULT_SCHEMA, connect_postgres, lock_foundation
from .postgres_migrations import load_migrations, verify_history


class PostgresWorkflowRepository:
    def __init__(self, db: psycopg.Connection):
        self.db = db

    @contextmanager
    def transaction(self, *, write: bool = True) -> Iterator[None]:
        with self.db.transaction():
            if write:
                # READ COMMITTED by design: after acquiring the lock, reads
                # observe the previous writer's committed replay/job state.
                self.db.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                lock_foundation(self.db)
            else:
                self.db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            yield

    @staticmethod
    def _job(row: dict | None) -> Job | None:
        if row is None:
            return None
        return Job(id=row["id"], request_key=row["request_key"], brief=row["brief"],
                   fixture=row["fixture"], status=JobStatus(row["status"]), attempts=row["attempts"])

    def find_request(self, key: str) -> Job | None:
        return self._job(self.db.execute(
            "SELECT * FROM jobs WHERE request_key=%s", (key,)).fetchone())

    def find_job(self, job_id: int) -> Job | None:
        return self._job(self.db.execute("SELECT * FROM jobs WHERE id=%s", (job_id,)).fetchone())

    def create_job(self, key: str, brief: str, fixture: str) -> int:
        return self.db.execute(
            "INSERT INTO jobs(request_key,brief,fixture,status) VALUES (%s,%s,%s,'queued') RETURNING id",
            (key, brief, fixture)).fetchone()["id"]

    def update_job(self, job_id: int, status: JobStatus, attempts: int) -> None:
        self.db.execute("UPDATE jobs SET status=%s,attempts=%s WHERE id=%s",
                        (status.value, attempts, job_id))

    def find_artifact(self, job_id: int) -> Artifact | None:
        row = self.db.execute("SELECT payload,sha256 FROM artifacts WHERE job_id=%s", (job_id,)).fetchone()
        return Artifact(row["payload"], row["sha256"]) if row else None

    def insert_artifact(self, job_id: int, artifact: Artifact) -> None:
        self.db.execute("INSERT INTO artifacts(job_id,payload,sha256) VALUES (%s,%s,%s)",
                        (job_id, artifact.payload, artifact.sha256))

    def append_audit(self, job_id: int, event: str, detail: str | None = None) -> None:
        self.db.execute("INSERT INTO audit(job_id,event,detail) VALUES (%s,%s,%s)",
                        (job_id, event, detail))

    def list_audit(self, job_id: int) -> list[AuditEntry]:
        # Same UTC timestamp representation as the SQLite Foundation contract.
        return [AuditEntry(**row) for row in self.db.execute(
            "SELECT seq,event,detail,to_char(occurred_at AT TIME ZONE 'UTC',"
            "'YYYY-MM-DD HH24:MI:SS') AS occurred_at FROM audit WHERE job_id=%s ORDER BY seq",
            (job_id,))]


@contextmanager
def open_postgres_repository(dsn: str, *, schema: str = DEFAULT_SCHEMA) -> Iterator[PostgresWorkflowRepository]:
    with connect_postgres(dsn, schema) as db:
        verify_history(db, load_migrations(), require_current=True)
        yield PostgresWorkflowRepository(db)
