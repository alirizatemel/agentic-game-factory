"""Worker fencing and lease state: real PostgreSQL gates use isolated schemas."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

from game_factory.application import WorkflowService
from game_factory.domain import ConflictError, ValidationError
from game_factory.orchestration.application import ProjectService
from game_factory.workers.application import WorkerService
from game_factory.workers.domain import mock_result, validate_duration, validate_id, validate_result
from game_factory.persistence import MigrationError


def plan(fixture="success"):
    return {"key": "lease-demo", "name": "Local worker test",
            "agents": [{"key": "dev", "role": "Developer", "capabilities": ["mock"]},
                       {"key": "qa", "role": "QA", "capabilities": ["test"]}],
            "tasks": [{"key": "first", "agent": "dev", "brief": "Konağın giriş salonu", "fixture": fixture},
                      {"key": "second", "agent": "qa", "brief": "Review hall", "depends_on": ["first"]}]}


def send(service, lease):
    outcome, artifact = mock_result(lease["brief"], lease["fixture"], lease["fence"])
    return service.result(lease["attempt_id"], lease["worker"], lease["fence"], outcome,
                          artifact.sha256 if artifact else None)


class WorkerDomainTest(unittest.TestCase):
    def test_validation_and_deterministic_digest(self):
        for value in (0, 301, -1, True, "30"):
            with self.assertRaises(ValidationError):
                validate_duration(value)
        for value in (0, True, 2**63, "1"):
            with self.assertRaises(ValidationError):
                validate_id(value)
        for outcome, digest in (("success", None), ("success", "X"*64),
                                ("retryable_failure", "a"*64), ("other", None)):
            with self.assertRaises(ValidationError):
                validate_result(outcome, digest)
        outcome, artifact = mock_result("Hall", "success", 1)
        self.assertEqual(outcome, "success")
        validate_result(outcome, artifact.sha256)
        self.assertEqual(mock_result("Hall", "fail-first", 1), ("retryable_failure", None))
        self.assertEqual(mock_result("Hall", "fail-first", 2), (outcome, artifact))


@unittest.skipUnless(all(importlib.util.find_spec(n) for n in ("fastapi", "httpx", "pydantic")),
                     "install requirements-api.txt")
class WorkerSQLiteApiTest(unittest.IsolatedAsyncioTestCase):
    async def test_worker_routes_fail_closed_without_postgres(self):
        import httpx
        from game_factory.api.app import create_app
        with TemporaryDirectory() as directory:
            path = Path(directory) / "unused.sqlite3"
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(path)),
                                         base_url="http://127.0.0.1:8000") as client:
                response = await client.post("/api/v1/workers/claim", json={
                    "project": "p", "agent": "a", "worker": "w", "claim_key": "c"})
                self.assertEqual(response.status_code, 409)
                response = await client.post("/api/v1/workers/claim", json={
                    "project": "p", "agent": "a", "worker": "w", "claim_key": "c", "lease_seconds": 301})
                self.assertEqual(response.status_code, 422)
                self.assertFalse(path.exists())


@unittest.skipUnless(os.environ.get("AGF_TEST_POSTGRES_DSN"),
                     "set AGF_TEST_POSTGRES_DSN to a disposable test database")
class WorkerPostgresTest(unittest.TestCase):
    def setUp(self):
        from game_factory.postgres_connection import connect_postgres
        from game_factory.postgres_migrations import migrate
        from game_factory.postgres_repository import open_postgres_repository
        dsn = os.environ["AGF_TEST_POSTGRES_DSN"]
        self.schema = "agf_test_" + uuid4().hex
        self.connect = partial(connect_postgres, dsn, self.schema)
        self.migrate = partial(migrate, dsn, schema=self.schema)
        self.repo = partial(open_postgres_repository, dsn, schema=self.schema)
        self.addCleanup(self.drop_schema)

    def drop_schema(self):
        from psycopg import sql
        with self.connect() as db:
            db.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(self.schema)))

    def setup_plan(self, fixture="success"):
        self.migrate()
        with self.repo() as repo:
            return ProjectService(repo).apply(plan(fixture))

    def claim(self, service, worker="worker-a", key="claim-a", agent="dev", seconds=60):
        return service.claim("lease-demo", agent, worker, key, seconds)["lease"]

    def expire(self, attempt_id):
        # Simulate elapsed database time without wall-clock sleeps. Test schema only.
        with self.connect() as db:
            db.execute("""UPDATE worker_attempts SET claimed_at=clock_timestamp()-interval '2 seconds',
                       expires_at=clock_timestamp()-interval '1 second' WHERE id=%s""", (attempt_id,))

    def release_retry(self, job_id):
        with self.connect() as db:
            db.execute("UPDATE jobs SET retry_not_before=clock_timestamp()-interval '1 second' WHERE id=%s AND status='queued'", (job_id,))

    def test_upgrade_v2_preserves_project_job_artifact_and_audit(self):
        from game_factory.postgres_migrations import load_migrations
        initial = load_migrations()[:2]
        with patch("game_factory.postgres_migrations.load_migrations", return_value=initial):
            self.assertEqual(self.migrate()["newly_applied"], [1, 2])
        # Seed historical v2 plans and artifacts using that schema's original fields.
        from game_factory.orchestration.domain import parse_plan
        parsed = parse_plan(plan())
        with patch("game_factory.postgres_repository.load_migrations", return_value=initial):
            with self.repo() as repo:
                with repo.transaction():
                    project_id = repo.create_project(parsed.key, parsed.name, parsed.sha256)
                    for agent in parsed.agents:
                        repo.create_agent(project_id, agent)
                    for task in parsed.tasks:
                        job_id = repo.create_job("legacy-"+task.key, task.brief, task.fixture)
                        repo.append_audit(job_id, "submitted")
                        repo.create_task(project_id, task.key, task.agent, job_id)
                        if task.key == "first":
                            job = job_id
                            _, artifact = mock_result(task.brief, task.fixture, 1)
                            repo.insert_artifact(job, artifact)
                            repo.db.execute("UPDATE jobs SET status='awaiting_review',attempts=1 WHERE id=%s", (job,))
                            repo.append_audit(job, "attempt_started", "1")
                            repo.append_audit(job, "artifact_created", artifact.sha256)
                            repo.append_audit(job, "awaiting_review")
                    for task in parsed.tasks:
                        for parent in task.depends_on:
                            repo.create_dependency(project_id, task.key, parent)
                before = WorkflowService(repo).show(job)
        with self.assertRaises(MigrationError):
            with self.repo():
                pass
        self.assertEqual(self.migrate()["newly_applied"], [3, 4, 5, 6])
        self.assertEqual(self.migrate()["newly_applied"], [])
        with self.repo() as repo:
            self.assertEqual(WorkflowService(repo).show(job), before)
            snapshot = ProjectService(repo).show("lease-demo")
            self.assertEqual(snapshot["plan_sha256"], parsed.sha256)
            self.assertEqual(len(snapshot["tasks"]), 2)
            self.assertTrue(ProjectService(repo).apply(plan())["replayed"])

    def test_concurrent_exclusive_claim_and_manual_gate(self):
        self.setup_plan()
        barrier = Barrier(4)
        def claim(i):
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return self.claim(WorkerService(repo), worker=f"worker-{i}", key=f"claim-{i}")
        with ThreadPoolExecutor(max_workers=4) as pool:
            leases = [item for item in pool.map(claim, range(4)) if item is not None]
        self.assertEqual(len(leases), 1)
        lease = leases[0]
        with self.repo() as repo:
            svc = WorkflowService(repo)
            self.assertEqual(svc.show(lease["job_id"])["status"], "leased")
            self.assertEqual(svc.show(lease["job_id"])["attempts"], 1)
            self.assertEqual(ProjectService(repo).ready("lease-demo"), [])
            with self.assertRaises(ConflictError):
                svc.run(lease["job_id"])
            self.assertIsNone(self.claim(WorkerService(repo), agent="qa", key="qa-claim"))
            self.assertIsNone(svc.show(lease["job_id"])["artifact"])
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) AS n FROM worker_attempts").fetchone()["n"], 1)

    def test_concurrent_same_claim_replays_same_attempt_and_conflicting_input(self):
        self.setup_plan()
        barrier = Barrier(3)
        def claim(_):
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return self.claim(WorkerService(repo))
        with ThreadPoolExecutor(max_workers=3) as pool:
            leases = list(pool.map(claim, range(3)))
        self.assertEqual(len({l["attempt_id"] for l in leases}), 1)
        self.assertEqual(sum(not l["replayed"] for l in leases), 1)
        with self.repo() as repo:
            with self.assertRaises(ConflictError):
                self.claim(WorkerService(repo), seconds=61)
            with self.assertRaises(ConflictError):
                self.claim(WorkerService(repo), agent="qa")

    def test_heartbeat_uses_db_clock_and_rejects_wrong_worker_fence(self):
        self.setup_plan()
        with self.repo() as repo:
            lease = self.claim(WorkerService(repo))
        with self.connect() as db:
            db.execute("UPDATE worker_attempts SET expires_at=clock_timestamp()+interval '10 seconds' WHERE id=%s",
                       (lease["attempt_id"],))
        with self.repo() as repo:
            worker = WorkerService(repo)
            for name, fence in (("other-worker", lease["fence"]), (lease["worker"], 2)):
                with self.assertRaises(ConflictError):
                    worker.heartbeat(lease["attempt_id"], name, fence)
            renewed = worker.heartbeat(lease["attempt_id"], lease["worker"], lease["fence"])
            self.assertEqual(renewed["fence"], lease["fence"])
            seconds = (datetime.fromisoformat(renewed["expires_at"]) - repo.database_now()).total_seconds()
            self.assertGreater(seconds, 50)
            self.assertLessEqual(seconds, 60)
            self.assertEqual(self.claim(worker)["expires_at"], renewed["expires_at"])

    def test_expiry_reclaim_and_stale_heartbeat_result_rejected(self):
        self.setup_plan()
        with self.repo() as repo:
            first = self.claim(WorkerService(repo))
        self.expire(first["attempt_id"])
        with self.repo() as repo:
            worker = WorkerService(repo)
            with self.assertRaises(ConflictError):
                send(worker, first)
            with self.assertRaises(ConflictError):
                worker.heartbeat(first["attempt_id"], first["worker"], first["fence"])
            with self.assertRaises(ConflictError):
                self.claim(worker)
            self.assertIsNone(self.claim(worker, "worker-b", "claim-b"))
            self.release_retry(first["job_id"])
            second = self.claim(worker, "worker-b", "claim-b")
            self.assertEqual(second["job_id"], first["job_id"])
            self.assertGreater(second["fence"], first["fence"])
            self.assertNotEqual(second["attempt_id"], first["attempt_id"])
            with self.assertRaises(ConflictError):
                send(worker, first)
            with self.assertRaises(ConflictError):
                worker.heartbeat(second["attempt_id"], second["worker"], first["fence"])
            with self.assertRaises(ConflictError):
                send(worker, {**second, "worker": first["worker"]})
            self.assertEqual(send(worker, second)["status"], "awaiting_review")
            view = WorkflowService(repo).show(second["job_id"])
            self.assertEqual(view["attempts"], 2)
            self.assertIn("lease_expired", [a["event"] for a in view["audit"]])
            self.assertEqual(ProjectService(repo).ready("lease-demo"), [])

    def test_expiry_budget_exhausted_no_fourth_attempt(self):
        self.setup_plan()
        for i in range(3):
            with self.repo() as repo:
                if i:
                    self.assertIsNone(self.claim(WorkerService(repo), key=f"claim-{i}"))
                    self.release_retry(lease["job_id"])
                lease = self.claim(WorkerService(repo), key=f"claim-{i}")
                self.assertEqual(lease["fence"], i+1)
            self.expire(lease["attempt_id"])
        with self.repo() as repo:
            self.assertIsNone(self.claim(WorkerService(repo), key="claim-last"))
            view = WorkflowService(repo).show(lease["job_id"])
            self.assertEqual((view["status"], view["attempts"]), ("failed", 3))
            self.assertIsNone(view["artifact"])
            self.assertIsNone(self.claim(WorkerService(repo), agent="qa", key="qa-claim"))

    def test_duplicate_result_stable_receipt_and_review_gate(self):
        self.setup_plan()
        with self.repo() as repo:
            worker = WorkerService(repo)
            lease = self.claim(worker)
            with self.assertRaises(ConflictError):
                worker.result(lease["attempt_id"], lease["worker"], lease["fence"], "success", "0"*64)
            result = send(worker, lease)
            self.assertFalse(result["replayed"])
            self.assertEqual(result["status"], "awaiting_review")
            svc = WorkflowService(repo)
            view = svc.show(lease["job_id"])
            svc.review(lease["job_id"], "approve", view["artifact"]["sha256"], "Reviewed")
            self.assertIsNone(self.claim(worker, agent="qa", key="qa-claim"))
            svc.run(lease["job_id"])
            before = svc.show(lease["job_id"])
        with self.repo() as repo:
            worker = WorkerService(repo)
            self.assertEqual(send(worker, lease), {**result, "replayed": True})
            self.assertEqual(WorkflowService(repo).show(lease["job_id"]), before)
            with self.assertRaises(ConflictError):
                worker.result(lease["attempt_id"], lease["worker"], lease["fence"], "retryable_failure", None)
            with self.assertRaises(ConflictError):
                worker.heartbeat(lease["attempt_id"], lease["worker"], lease["fence"])
            self.assertIsNotNone(self.claim(worker, agent="qa", key="qa-claim"))

    def test_duplicate_concurrent_result_writes_single_artifact(self):
        self.setup_plan()
        with self.repo() as repo:
            lease = self.claim(WorkerService(repo))
        barrier = Barrier(3)
        def result(_):
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return send(WorkerService(repo), lease)
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(result, range(3)))
        self.assertEqual(sum(not r["replayed"] for r in results), 1)
        with self.repo() as repo:
            events = WorkflowService(repo).show(lease["job_id"])["audit"]
            self.assertEqual(sum(e["event"] == "artifact_created" for e in events), 1)

    def test_retry_receipt_cannot_override_new_attempt(self):
        self.setup_plan("fail-first")
        with self.repo() as repo:
            worker = WorkerService(repo)
            first = self.claim(worker)
            result = send(worker, first)
            self.assertEqual(result["status"], "queued")
            self.assertIsNone(self.claim(worker, key="claim-b"))
            self.release_retry(first["job_id"])
            second = self.claim(worker, key="claim-b")
            self.assertEqual(second["fence"], 2)
            self.assertEqual(send(worker, first), {**result, "replayed": True})
            self.assertEqual(WorkflowService(repo).show(second["job_id"])["status"], "leased")
            self.assertEqual(send(worker, second)["status"], "awaiting_review")

    def test_claim_and_result_rollback(self):
        self.setup_plan()
        with self.repo() as repo:
            worker = WorkerService(repo)
            with patch.object(repo, "append_audit", side_effect=RuntimeError("injected")):
                with self.assertRaises(RuntimeError):
                    self.claim(worker)
            self.assertIsNone(repo.find_claim("worker-a", "claim-a"))
            lease = self.claim(worker)
            self.assertEqual(lease["fence"], 1)
            before = WorkflowService(repo).show(lease["job_id"])
            with patch.object(repo, "close_attempt", side_effect=RuntimeError("injected")):
                with self.assertRaises(RuntimeError):
                    send(worker, lease)
            self.assertEqual(WorkflowService(repo).show(lease["job_id"]), before)
            self.assertEqual(repo.find_attempt(lease["attempt_id"])["state"], "active")
            self.assertEqual(send(worker, lease)["status"], "awaiting_review")

    def test_http_claim_heartbeat_result_and_run_conflict(self):
        import httpx
        from game_factory.api.app import create_app
        self.setup_plan()
        async def exercise():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(
                    app=create_app(Path("unused.sqlite3"), repository_factory=self.repo)),
                    base_url="http://127.0.0.1:8000") as client:
                response = await client.post("/api/v1/workers/claim", json={
                    "project": "lease-demo", "agent": "dev", "worker": "worker-a", "claim_key": "claim-a"})
                self.assertEqual(response.status_code, 200, response.text)
                lease = response.json()["lease"]
                path = f"/api/v1/attempts/{lease['attempt_id']}"
                body = {"worker": lease["worker"], "fence": lease["fence"]}
                self.assertEqual((await client.post(f"/api/v1/jobs/{lease['job_id']}/run", json={})).status_code, 409)
                self.assertEqual((await client.post(path+"/heartbeat", json=body)).status_code, 200)
                wrong = await client.post(path+"/heartbeat", json={**body, "fence": 2})
                self.assertEqual(wrong.status_code, 409)
                outcome, artifact = mock_result(lease["brief"], lease["fixture"], lease["fence"])
                result = {**body, "outcome": outcome, "sha256": artifact.sha256}
                self.assertEqual((await client.post(path+"/result", json=result)).status_code, 200)
                self.assertTrue((await client.post(path+"/result", json=result)).json()["replayed"])
                view = (await client.get(f"/api/v1/jobs/{lease['job_id']}")).json()
                self.assertEqual(view["status"], "awaiting_review")
                self.assertEqual(view["artifact"]["sha256"], artifact.sha256)
        asyncio.run(exercise())
