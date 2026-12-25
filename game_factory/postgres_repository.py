"""PostgreSQL implementation of the Foundation workflow repository port."""
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator

import psycopg

from .domain import Artifact, AuditEntry, ConflictError, Job, JobStatus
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

    def dispatch_block_reason(self, job_id: int) -> str | None:
        row = self.db.execute(
            """SELECT p.paused, COALESCE(j.retry_not_before > clock_timestamp(),FALSE) AS waiting
               FROM tasks t JOIN projects p ON p.id=t.project_id JOIN jobs j ON j.id=t.job_id
               WHERE t.job_id=%s""", (job_id,)).fetchone()
        if row is None:
            return None
        if row["paused"]:
            return "project is paused"
        if row["waiting"]:
            return "task retry cooldown has not elapsed"
        return None

    def schedule_retry(self, job_id: int, seconds: int) -> None:
        # Preserve immediate retry for standalone Foundation jobs.
        self.db.execute("""UPDATE jobs SET retry_not_before=clock_timestamp()+%s*interval '1 second'
                           WHERE id=%s AND status='queued' AND EXISTS
                           (SELECT 1 FROM tasks WHERE job_id=%s)""", (seconds, job_id, job_id))

    def is_project_job(self, job_id: int) -> bool:
        return self.db.execute("SELECT EXISTS(SELECT 1 FROM tasks WHERE job_id=%s) AS present",
                               (job_id,)).fetchone()["present"]

    def set_project_paused(self, project_id: int, paused: bool) -> None:
        self.db.execute("UPDATE projects SET paused=%s WHERE id=%s", (paused, project_id))

    def append_project_control(self, project_id: int, event: str) -> None:
        self.db.execute("INSERT INTO project_control_audit(project_id,event) VALUES (%s,%s)",
                        (project_id, event))

    def list_project_controls(self, project_id: int) -> list[dict]:
        return [{**row, "occurred_at": row["occurred_at"].isoformat()}
                for row in self.db.execute(
                    "SELECT seq,event,occurred_at FROM project_control_audit WHERE project_id=%s ORDER BY seq",
                    (project_id,))]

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
            "SELECT id,project_key AS key,name,plan_sha256,paused FROM projects WHERE project_key=%s",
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
            """SELECT t.task_key AS key,t.agent_key AS agent,t.job_id,j.brief,j.fixture,j.status,j.attempts,j.retry_not_before,
                      COALESCE(j.retry_not_before > statement_timestamp(),FALSE) AS retry_waiting
               FROM tasks t JOIN jobs j ON j.id=t.job_id WHERE t.project_id=%s""",
            (project_id,)).fetchall()
        dependencies = {row["key"]: [] for row in rows}
        for edge in self.db.execute(
                "SELECT task_key,depends_on FROM task_dependencies WHERE project_id=%s", (project_id,)):
            dependencies[edge["task_key"]].append(edge["depends_on"])
        return [{**row, "retry_not_before": row["retry_not_before"].isoformat() if row["retry_not_before"] else None,
                 "depends_on": sorted(dependencies[row["key"]])}
                for row in sorted(rows, key=lambda row: row["key"])]

    def event_window(self, project_id: int) -> dict:
        from .persistence import StorageError
        window = self.db.execute("SELECT last_seq,retained_through FROM project_event_streams WHERE project_id=%s",
                                 (project_id,)).fetchone()
        if window is None:
            raise StorageError("project event stream is missing")
        return window

    def list_project_events(self, project_id: int, after: int, limit: int) -> list[dict]:
        return [{**row, "occurred_at": row["occurred_at"].isoformat()}
                for row in self.db.execute("""SELECT seq,schema_version,kind,task_key,agent_key,job_id,
                        attempt_id,status,occurred_at,payload FROM project_events
                        WHERE project_id=%s AND seq>%s ORDER BY seq LIMIT %s""",
                        (project_id, after, limit))]

    def list_snapshot_artifacts(self, project_id: int) -> list[dict]:
        return self.db.execute("""SELECT a.job_id,a.sha256,a.revision_id FROM artifacts a JOIN tasks t
                        ON a.job_id=t.job_id WHERE t.project_id=%s""", (project_id,)).fetchall()

    def list_snapshot_leases(self, project_id: int) -> list[dict]:
        return [{**row, "expires_at": row["expires_at"].isoformat(),
                 "deadline_at": row["deadline_at"].isoformat()}
                for row in self.db.execute("""SELECT a.job_id,a.id AS attempt_id,a.fence,a.expires_at,a.deadline_at
                        FROM worker_attempts a JOIN tasks t ON a.job_id=t.job_id
                        WHERE t.project_id=%s AND a.state='active' ORDER BY a.id""", (project_id,))]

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

    def active_attempt(self, job_id: int) -> dict | None:
        return self.db.execute(self._ATTEMPT_QUERY + " WHERE a.job_id=%s AND a.state='active'",
                               (job_id,)).fetchone()

    def expired_attempts(self, project_id: int, agent: str | None, now: datetime) -> list[dict]:
        predicate = " WHERE t.project_id=%s AND a.state='active' AND a.expires_at<=%s"
        params = [project_id, now]
        if agent is not None:
            predicate += " AND t.agent_key=%s"
            params.append(agent)
        return self.db.execute(self._ATTEMPT_QUERY + predicate + " ORDER BY a.id", params).fetchall()

    def create_attempt(self, job_id: int, fence: int, worker: str, claim_key: str,
                       seconds: int, now: datetime, expires: datetime, timeout: int, deadline: datetime) -> int:
        return self.db.execute(
            """INSERT INTO worker_attempts(job_id,fence,worker_key,claim_key,lease_seconds,
                      claimed_at,expires_at,timeout_seconds,deadline_at,state)
                      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'active') RETURNING id""",
            (job_id, fence, worker, claim_key, seconds, now, expires, timeout, deadline)).fetchone()["id"]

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
        self.db.execute("UPDATE jobs SET status=%s,attempts=%s,retry_not_before=NULL WHERE id=%s",
                        (status.value, attempts, job_id))

    def validate_legacy_review(self, job_id: int) -> None:
        # Legacy hash-only review is safe only for a job's first revision.
        if self.db.execute("SELECT EXISTS(SELECT 1 FROM artifact_revisions WHERE job_id=%s AND revision_no>1) AS revised",
                           (job_id,)).fetchone()["revised"]:
            raise ConflictError("revised jobs require a revision-specific review")

    _REVISION_QUERY = """
        SELECT r.*,octet_length(convert_to(r.payload,'UTF8')) AS byte_length,(a.revision_id IS NOT NULL) AS current,
            v.decision,v.note AS review_note,v.reviewed_at,
            q.note AS request_note,q.requested_at AS revision_requested_at
        FROM artifact_revisions r
        LEFT JOIN artifacts a ON a.revision_id=r.id
        LEFT JOIN artifact_reviews v ON v.revision_id=r.id
        LEFT JOIN artifact_revision_requests q ON q.revision_id=r.id
    """

    @staticmethod
    def _revision(row):
        if row is None:
            return None
        return {**row, **{field: row[field].isoformat() if row[field] else None
                          for field in ("created_at","reviewed_at","revision_requested_at")}}

    def list_revisions(self, job_id: int) -> list[dict]:
        return [self._revision(row) for row in self.db.execute(
            self._REVISION_QUERY + " WHERE r.job_id=%s ORDER BY r.revision_no", (job_id,))]

    def get_revision(self, job_id: int, revision_id: int) -> dict | None:
        return self._revision(self.db.execute(self._REVISION_QUERY + " WHERE r.job_id=%s AND r.id=%s",
                                              (job_id,revision_id)).fetchone())

    def request_revision(self, job_id: int, revision_id: int, note: str) -> None:
        audit = self.db.execute("INSERT INTO audit(job_id,event,detail) VALUES (%s,'revision_requested',%s) RETURNING seq,occurred_at",
                                (job_id,note)).fetchone()
        self.db.execute("INSERT INTO artifact_revision_requests(revision_id,audit_seq,note,requested_at) VALUES (%s,%s,%s,%s)",
                        (revision_id,audit["seq"],note,audit["occurred_at"]))
        self.db.execute("DELETE FROM artifacts WHERE job_id=%s AND revision_id=%s",(job_id,revision_id))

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
