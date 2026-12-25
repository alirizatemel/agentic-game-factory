"""PostgreSQL implementation of the Foundation workflow repository port."""
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator

import psycopg

from .domain import Artifact, AuditEntry, Job, JobStatus
from .postgres_connection import DEFAULT_SCHEMA, connect_postgres, lock_foundation
from .orchestration.domain import AgentSpec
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

    def has_unmet_dependencies(self, job_id: int) -> bool:
        return self.db.execute(
            """SELECT EXISTS (
                SELECT 1 FROM tasks child
                JOIN task_dependencies d ON d.project_id=child.project_id AND d.task_key=child.task_key
                JOIN tasks parent ON parent.project_id=d.project_id AND parent.task_key=d.depends_on
                JOIN jobs j ON j.id=parent.job_id
                WHERE child.job_id=%s AND j.status <> 'complete'
            ) AS blocked""", (job_id,)).fetchone()["blocked"]

    def find_project(self, key: str) -> dict | None:
        return self.db.execute(
            "SELECT id,project_key AS key,name,plan_sha256 FROM projects WHERE project_key=%s",
            (key,)).fetchone()

    def create_project(self, key: str, name: str, digest: str) -> int:
        return self.db.execute(
            "INSERT INTO projects(project_key,name,plan_sha256) VALUES (%s,%s,%s) RETURNING id",
            (key, name, digest)).fetchone()["id"]

    def create_agent(self, project_id: int, agent: AgentSpec) -> None:
        self.db.execute("INSERT INTO agents(project_id,agent_key,role,capabilities) VALUES (%s,%s,%s,%s)",
                        (project_id, agent.key, agent.role, list(agent.capabilities)))

    def create_task(self, project_id: int, key: str, agent: str, job_id: int) -> None:
        self.db.execute("INSERT INTO tasks(project_id,task_key,agent_key,job_id) VALUES (%s,%s,%s,%s)",
                        (project_id, key, agent, job_id))

    def create_dependency(self, project_id: int, key: str, parent: str) -> None:
        self.db.execute("INSERT INTO task_dependencies(project_id,task_key,depends_on) VALUES (%s,%s,%s)",
                        (project_id, key, parent))

    def list_agents(self, project_id: int) -> list[dict]:
        rows = self.db.execute("SELECT agent_key AS key,role,capabilities FROM agents WHERE project_id=%s",
                               (project_id,)).fetchall()
        return sorted(rows, key=lambda row: row["key"])

    def list_tasks(self, project_id: int) -> list[dict]:
        rows = self.db.execute(
            """SELECT t.task_key AS key,t.agent_key AS agent,t.job_id,j.brief,j.fixture,j.status,j.attempts
               FROM tasks t JOIN jobs j ON j.id=t.job_id WHERE t.project_id=%s""",
            (project_id,)).fetchall()
        dependencies = {row["key"]: [] for row in rows}
        for edge in self.db.execute(
                "SELECT task_key,depends_on FROM task_dependencies WHERE project_id=%s", (project_id,)):
            dependencies[edge["task_key"]].append(edge["depends_on"])
        return [{**row, "depends_on": sorted(dependencies[row["key"]])}
                for row in sorted(rows, key=lambda row: row["key"])]

    def database_now(self) -> datetime:
        return self.db.execute("SELECT clock_timestamp() AS now").fetchone()["now"]

    _ATTEMPT_QUERY = """
        SELECT a.*,p.project_key AS project,t.agent_key AS agent,t.task_key AS task
        FROM worker_attempts a JOIN tasks t ON t.job_id=a.job_id
        JOIN projects p ON p.id=t.project_id
    """

    def find_attempt(self, attempt_id: int) -> dict | None:
        return self.db.execute(self._ATTEMPT_QUERY + " WHERE a.id=%s", (attempt_id,)).fetchone()

    def find_claim(self, worker: str, claim_key: str) -> dict | None:
        return self.db.execute(self._ATTEMPT_QUERY + " WHERE a.worker_key=%s AND a.claim_key=%s",
                               (worker, claim_key)).fetchone()

    def expired_attempts(self, project_id: int, agent: str, now: datetime) -> list[dict]:
        return self.db.execute(self._ATTEMPT_QUERY +
            " WHERE t.project_id=%s AND t.agent_key=%s AND a.state='active' AND a.expires_at<=%s ORDER BY a.id",
            (project_id, agent, now)).fetchall()

    def create_attempt(self, job_id: int, fence: int, worker: str, claim_key: str,
                       seconds: int, now: datetime, expires: datetime) -> int:
        return self.db.execute(
            """INSERT INTO worker_attempts(job_id,fence,worker_key,claim_key,lease_seconds,
                      claimed_at,expires_at,state) VALUES (%s,%s,%s,%s,%s,%s,%s,'active') RETURNING id""",
            (job_id, fence, worker, claim_key, seconds, now, expires)).fetchone()["id"]

    def renew_attempt(self, attempt_id: int, expires: datetime) -> None:
        self.db.execute("UPDATE worker_attempts SET expires_at=%s WHERE id=%s AND state='active'",
                        (expires, attempt_id))

    def close_attempt(self, attempt_id: int, now: datetime, *, state: str,
                      outcome: str | None = None, digest: str | None = None,
                      result_status: str | None = None) -> None:
        self.db.execute("""UPDATE worker_attempts SET state=%s,closed_at=%s,outcome=%s,
                         result_sha256=%s,result_status=%s WHERE id=%s AND state='active'""",
                        (state, now, outcome, digest, result_status, attempt_id))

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
