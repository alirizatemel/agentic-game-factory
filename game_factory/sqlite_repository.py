"""SQLite adapter; the Foundation database schema is unchanged."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .domain import Artifact, AuditEntry, Job, JobStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    request_key TEXT NOT NULL UNIQUE,
    brief TEXT NOT NULL,
    fixture TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN
      ('queued','awaiting_review','approved','rejected','complete','failed')),
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS artifacts (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
    payload TEXT NOT NULL,
    sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
    seq INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    event TEXT NOT NULL,
    detail TEXT,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class SqliteWorkflowRepository:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    @contextmanager
    def transaction(self, *, write: bool = True) -> Iterator[None]:
        self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    @staticmethod
    def _job(row: sqlite3.Row | None) -> Job | None:
        if row is None:
            return None
        return Job(id=row["id"], request_key=row["request_key"],
                   brief=row["brief"], fixture=row["fixture"],
                   status=JobStatus(row["status"]), attempts=row["attempts"])

    def find_request(self, key: str) -> Job | None:
        return self._job(self.db.execute(
            "SELECT * FROM jobs WHERE request_key=?", (key,)).fetchone())

    def find_job(self, job_id: int) -> Job | None:
        return self._job(self.db.execute(
            "SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    def dispatch_block_reason(self, job_id: int) -> str | None:
        return None  # Standalone Foundation retains immediate retries.

    def schedule_retry(self, job_id: int, seconds: int) -> None:
        pass

    def has_unmet_dependencies(self, job_id: int) -> bool:
        # SQLite remains the standalone Foundation prototype.
        return False

    def create_job(self, key: str, brief: str, fixture: str) -> int:
        result = self.db.execute(
            "INSERT INTO jobs(request_key,brief,fixture,status) VALUES (?,?,?,'queued')",
            (key, brief, fixture),
        )
        return result.lastrowid

    def update_job(self, job_id: int, status: JobStatus, attempts: int) -> None:
        self.db.execute("UPDATE jobs SET status=?,attempts=? WHERE id=?",
                        (status.value, attempts, job_id))

    def validate_legacy_review(self, job_id: int) -> None:
        # SQLite has only one immutable artifact per job.
        pass

    def find_artifact(self, job_id: int) -> Artifact | None:
        row = self.db.execute(
            "SELECT payload,sha256 FROM artifacts WHERE job_id=?", (job_id,)).fetchone()
        return Artifact(row["payload"], row["sha256"]) if row else None

    def insert_artifact(self, job_id: int, artifact: Artifact) -> None:
        self.db.execute("INSERT INTO artifacts(job_id,payload,sha256) VALUES (?,?,?)",
                        (job_id, artifact.payload, artifact.sha256))

    def append_audit(self, job_id: int, event: str, detail: str | None = None) -> None:
        self.db.execute("INSERT INTO audit(job_id,event,detail) VALUES (?,?,?)",
                        (job_id, event, detail))

    def list_audit(self, job_id: int) -> list[AuditEntry]:
        return [AuditEntry(**dict(row)) for row in self.db.execute(
            "SELECT seq,event,detail,occurred_at FROM audit WHERE job_id=? ORDER BY seq",
            (job_id,))]


@contextmanager
def open_repository(path: Path) -> Iterator[SqliteWorkflowRepository]:
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(SCHEMA)
        yield SqliteWorkflowRepository(db)
    finally:
        db.close()
