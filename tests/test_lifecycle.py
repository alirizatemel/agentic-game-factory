"""Task lifecycle gates; real integration tests own disposable PostgreSQL schemas."""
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
from game_factory.lifecycle.application import LifecycleService
from game_factory.lifecycle.domain import retry_delay_seconds, validate_timeout, validate_cancel_note
from game_factory.orchestration.application import ProjectService
from game_factory.orchestration.domain import parse_plan
from game_factory.persistence import MigrationError
from game_factory.workers.application import WorkerService
from test_workers import plan, send


class LifecycleDomainTest(unittest.TestCase):
    def test_bounded_retry_timeout(self):
        self.assertEqual([retry_delay_seconds(i) for i in (1, 2)], [2, 4])
        for n in (0, 3, 4, True, "1"):
            with self.assertRaises(ValidationError):
                retry_delay_seconds(n)
        for bad_note in (" ", "a"*1025, "\x00", None):
            with self.assertRaises(ValidationError):
                validate_cancel_note(bad_note)
        self.assertEqual(validate_cancel_note(" reason "), "reason")
        for n in (0, 3601, True, "1"):
            with self.assertRaises(ValidationError):
                validate_timeout(n)


@unittest.skipUnless(all(importlib.util.find_spec(n) for n in ("fastapi", "httpx", "pydantic")),
                     "install requirements-api.txt")
class LifecycleSQLiteApiTest(unittest.IsolatedAsyncioTestCase):
    async def test_lifecycle_routes_sqlite_fail_closed(self):
        import httpx
        from game_factory.api.app import create_app
        with TemporaryDirectory() as directory:
            path = Path(directory) / "unused.sqlite3"
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(path)),
                                         base_url="http://127.0.0.1:8000") as client:
                for route, body in (("/projects/demo/pause", {}), ("/projects/demo/resume", {}),
                                    ("/projects/demo/reconcile", {}), ("/jobs/1/cancel", {"note":"stop"})):
                    response = await client.post("/api/v1"+route, json=body)
                    self.assertEqual(response.status_code, 409)
                self.assertFalse(path.exists())


@unittest.skipUnless(os.environ.get("AGF_TEST_POSTGRES_DSN"),
                     "set AGF_TEST_POSTGRES_DSN to disposable test database")
class LifecyclePostgresTest(unittest.TestCase):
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

    def setup_plan(self, fixture="success", independent=False):
        self.migrate()
        raw = plan(fixture)
        if independent:
            raw["tasks"][1]["depends_on"] = []
        with self.repo() as repo:
            return ProjectService(repo).apply(raw)

    def claim(self, repo, key="one", agent="dev", worker="worker-a", lease=60, timeout=300):
        return WorkerService(repo).claim("lease-demo", agent, worker, key, lease, timeout)["lease"]

    def release_retry(self, job_id):
        with self.connect() as db:
            db.execute("UPDATE jobs SET retry_not_before=clock_timestamp()-interval '1 second' WHERE id=%s AND status='queued'", (job_id,))

    def task(self, repo, key="first"):
        return next(t for t in ProjectService(repo).show("lease-demo")["tasks"] if t["key"] == key)

    def test_manual_and_worker_share_durable_retry_cooldown(self):
        self.setup_plan("always-fail")
        with self.repo() as repo:
            job = self.task(repo)["job_id"]
            svc = WorkflowService(repo)
            self.assertEqual(svc.run(job)["status"], "queued")
            task = self.task(repo)
            self.assertTrue(task["retry_waiting"])
            self.assertFalse(task["ready"])
            self.assertGreater((datetime.fromisoformat(task["retry_not_before"])-repo.database_now()).total_seconds(), 0)
            with self.assertRaises(ConflictError):
                svc.run(job)
            self.assertIsNone(self.claim(repo))
            self.assertEqual(svc.show(job)["attempts"], 1)
        self.release_retry(job)
        with self.repo() as repo:
            lease = self.claim(repo)
            self.assertEqual(lease["fence"], 2)
            self.assertEqual(send(WorkerService(repo), lease)["status"], "queued")
            task = self.task(repo)
            seconds = (datetime.fromisoformat(task["retry_not_before"])-repo.database_now()).total_seconds()
            self.assertGreater(seconds, 2)
            self.assertLessEqual(seconds, 4)
            self.assertIsNone(self.claim(repo, key="two"))
        self.release_retry(job)
        with self.repo() as repo:
            third = self.claim(repo, key="two")
            self.assertEqual(third["fence"], 3)
            self.assertEqual(send(WorkerService(repo), third)["status"], "failed")
            self.assertIsNone(self.task(repo)["retry_not_before"])
            self.assertIsNone(self.claim(repo, key="three"))
            self.assertEqual(WorkflowService(repo).show(job)["attempts"], 3)

    def test_absolute_timeout_caps_heartbeat_and_reconciles_once(self):
        self.setup_plan()
        with self.repo() as repo:
            first = self.claim(repo, lease=60, timeout=10)
            self.assertEqual(first["expires_at"], first["deadline_at"])
            renewed = WorkerService(repo).heartbeat(first["attempt_id"], first["worker"], first["fence"])
            self.assertEqual(renewed["expires_at"], first["deadline_at"])
            with self.assertRaises(ConflictError):
                self.claim(repo, lease=60, timeout=11)
        # Set a coherent, past deadline in the isolated test schema.
        with self.connect() as db:
            db.execute("""UPDATE worker_attempts SET claimed_at=statement_timestamp()-interval '11 seconds',
                expires_at=statement_timestamp()-interval '1 second',deadline_at=statement_timestamp()-interval '1 second' 
                WHERE id=%s""", (first["attempt_id"],))
        with self.repo() as repo:
            worker = WorkerService(repo)
            with self.assertRaises(ConflictError):
                worker.heartbeat(first["attempt_id"], first["worker"], first["fence"])
            with self.assertRaises(ConflictError):
                send(worker, first)
            lifecycle = LifecycleService(repo)
            self.assertEqual(lifecycle.reconcile("lease-demo"), {"project":"lease-demo","expired":0,"timed_out":1})
            self.assertEqual(lifecycle.reconcile("lease-demo")["timed_out"], 0)
            self.assertEqual(repo.find_attempt(first["attempt_id"])["state"], "timed_out")
            self.assertTrue(self.task(repo)["retry_waiting"])
            self.assertIsNone(self.claim(repo, key="two"))
        self.release_retry(first["job_id"])
        with self.repo() as repo:
            second = self.claim(repo, key="two", worker="worker-b")
            self.assertEqual(second["fence"], 2)
            with self.assertRaises(ConflictError):
                send(WorkerService(repo), first)
            self.assertEqual(send(WorkerService(repo), second)["status"], "awaiting_review")

    def test_pause_blocks_new_dispatch_but_allows_active_safe_completion(self):
        self.setup_plan(independent=True)
        with self.repo() as repo:
            first = self.claim(repo)
            other = self.task(repo, "second")["job_id"]
            lifecycle = LifecycleService(repo)
            self.assertTrue(lifecycle.set_paused("lease-demo", True)["changed"])
            self.assertFalse(lifecycle.set_paused("lease-demo", True)["changed"])
            self.assertEqual(ProjectService(repo).ready("lease-demo"), [])
            self.assertIsNone(self.claim(repo, key="qa", agent="qa"))
            with self.assertRaises(ConflictError):
                WorkflowService(repo).run(other)
        with self.repo() as repo:
            worker = WorkerService(repo)
            self.assertEqual(self.claim(repo)["attempt_id"], first["attempt_id"])
            worker.heartbeat(first["attempt_id"], first["worker"], first["fence"])
            receipt = send(worker, first)
            svc = WorkflowService(repo)
            svc.review(first["job_id"], "approve", receipt["sha256"], "reviewed")
            self.assertEqual(svc.run(first["job_id"])["status"], "complete")
            self.assertTrue(ProjectService(repo).show("lease-demo")["paused"])
            lifecycle = LifecycleService(repo)
            self.assertTrue(lifecycle.set_paused("lease-demo", False)["changed"])
            self.assertFalse(lifecycle.set_paused("lease-demo", False)["changed"])
            self.assertEqual([x["event"] for x in ProjectService(repo).show("lease-demo")["control_audit"]],
                             ["paused", "resumed"])
            self.assertEqual([x["key"] for x in ProjectService(repo).ready("lease-demo")], ["second"])

    def test_cancel_active_revokes_fence_and_blocks_descendants(self):
        self.setup_plan()
        with self.repo() as repo:
            lease = self.claim(repo)
            lifecycle = LifecycleService(repo)
            self.assertTrue(lifecycle.cancel(lease["job_id"], "stop mock")["changed"])
            self.assertFalse(lifecycle.cancel(lease["job_id"], "duplicate")["changed"])
            self.assertEqual(repo.find_attempt(lease["attempt_id"])["state"], "canceled")
            view = WorkflowService(repo).show(lease["job_id"])
            self.assertEqual(view["status"], "canceled")
            self.assertIsNone(view["artifact"])
            self.assertEqual([a["detail"] for a in view["audit"] if a["event"] == "canceled"], ["stop mock"])
        with self.repo() as repo:
            worker = WorkerService(repo)
            with self.assertRaises(ConflictError):
                send(worker, lease)
            with self.assertRaises(ConflictError):
                worker.heartbeat(lease["attempt_id"], lease["worker"], lease["fence"])
            with self.assertRaises(ConflictError):
                WorkflowService(repo).run(lease["job_id"])
            self.assertEqual(LifecycleService(repo).reconcile("lease-demo")["expired"], 0)
            self.assertIsNone(self.claim(repo, key="two"))
            self.assertIsNone(self.claim(repo, agent="qa", key="qa"))
            self.assertEqual(self.task(repo, "second")["unmet_dependencies"], ["first"])

    def test_cancel_queued_cooldown_and_approved_preserves_artifact(self):
        self.setup_plan("fail-first", independent=True)
        with self.repo() as repo:
            svc = WorkflowService(repo)
            first, second = self.task(repo)["job_id"], self.task(repo,"second")["job_id"]
            svc.run(first)
            self.assertTrue(self.task(repo)["retry_waiting"])
            controls = LifecycleService(repo)
            controls.cancel(first, "stop retry")
            self.assertIsNone(self.task(repo)["retry_not_before"])
            self.assertIsNone(self.claim(repo, key="one"))
            lease = self.claim(repo, agent="qa", key="qa")
            receipt = send(WorkerService(repo), lease)
            svc.review(second, "approve", receipt["sha256"], "reviewed")
            before = svc.show(second)
            controls.cancel(second, "stop integration")
            after = svc.show(second)
            self.assertEqual(after["artifact"], before["artifact"])
            self.assertEqual(after["audit"][:-1], before["audit"])
            self.assertEqual(after["status"], "canceled")
            # Accepted prior receipt is only a replay; cannot undo cancellation.
            self.assertTrue(send(WorkerService(repo), lease)["replayed"])
            self.assertEqual(svc.show(second), after)

    def test_cancel_before_start_and_terminal_complete_conflict(self):
        self.setup_plan(independent=True)
        with self.repo() as repo:
            svc = WorkflowService(repo)
            first, second = self.task(repo)["job_id"], self.task(repo,"second")["job_id"]
            lifecycle = LifecycleService(repo)
            self.assertTrue(lifecycle.cancel(first, "stop")["changed"])
            self.assertEqual(svc.show(first)["attempts"], 0)
            svc.run(second)
            artifact = svc.show(second)["artifact"]
            svc.review(second, "approve", artifact["sha256"], "OK")
            svc.run(second)
            with self.assertRaises(ConflictError):
                lifecycle.cancel(second, "too late")
            standalone = svc.submit("legacy", "Hall")["id"]
            with self.assertRaises(ConflictError):
                lifecycle.cancel(standalone, "not a project")
            self.assertEqual(svc.run(standalone)["status"], "awaiting_review")

    def test_cancel_and_result_race_serializes(self):
        self.setup_plan()
        with self.repo() as repo:
            lease = self.claim(repo)
        barrier = Barrier(2)
        def result():
            with self.repo() as repo:
                barrier.wait(timeout=10)
                try:
                    return send(WorkerService(repo), lease)
                except ConflictError:
                    return None
        def cancel():
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return LifecycleService(repo).cancel(lease["job_id"], "cancel race")
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(result), pool.submit(cancel)
            receipt, canceled = a.result(), b.result()
        self.assertTrue(canceled["changed"])
        with self.repo() as repo:
            view = WorkflowService(repo).show(lease["job_id"])
            self.assertEqual(view["status"], "canceled")
            self.assertEqual(view["artifact"] is not None, receipt is not None)
            self.assertIsNone(repo.active_attempt(lease["job_id"]))

    def test_control_and_cancel_rollback(self):
        self.setup_plan()
        with self.repo() as repo:
            control = LifecycleService(repo)
            with patch.object(repo, "append_project_control", side_effect=RuntimeError("injected")):
                with self.assertRaises(RuntimeError):
                    control.set_paused("lease-demo", True)
            self.assertFalse(ProjectService(repo).show("lease-demo")["paused"])
            lease = self.claim(repo)
            with patch.object(repo, "append_audit", side_effect=RuntimeError("injected")):
                with self.assertRaises(RuntimeError):
                    control.cancel(lease["job_id"], "injected")
            self.assertEqual(repo.find_attempt(lease["attempt_id"])["state"], "active")
            self.assertEqual(WorkflowService(repo).show(lease["job_id"])["status"], "leased")

    def test_migrate_v3_live_attempt_preserves_lease_and_plan(self):
        from game_factory.postgres_migrations import load_migrations
        old = load_migrations()[:3]
        with patch("game_factory.postgres_migrations.load_migrations", return_value=old):
            self.assertEqual(self.migrate()["newly_applied"], [1,2,3])
        parsed = parse_plan(plan())
        with self.connect() as db, db.transaction():
            pid = db.execute("INSERT INTO projects(project_key,name,plan_sha256) VALUES (%s,%s,%s) RETURNING id",
                             (parsed.key, parsed.name, parsed.sha256)).fetchone()["id"]
            for agent in parsed.agents:
                db.execute("INSERT INTO agents VALUES (%s,%s,%s,%s)", (pid, agent.key, agent.role, list(agent.capabilities)))
            ids = {}
            for task in parsed.tasks:
                ids[task.key] = db.execute("INSERT INTO jobs(request_key,brief,fixture,status,attempts) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                        ("old-"+task.key, task.brief, task.fixture, "leased" if task.key=="first" else "queued", 1 if task.key=="first" else 0)).fetchone()["id"]
                db.execute("INSERT INTO tasks VALUES (%s,%s,%s,%s)", (pid, task.key, task.agent, ids[task.key]))
            db.execute("INSERT INTO task_dependencies VALUES (%s,'second','first')", (pid,))
            old_row = db.execute("""INSERT INTO worker_attempts(job_id,fence,worker_key,claim_key,lease_seconds,claimed_at,expires_at,state)
                 VALUES (%s,1,'worker-a','one',60,clock_timestamp(),clock_timestamp()+interval '60 seconds','active') RETURNING *""", (ids["first"],)).fetchone()
        with self.assertRaises(MigrationError):
            with self.repo():
                pass
        self.assertEqual(self.migrate()["newly_applied"], [4, 5, 6])
        with self.repo() as repo:
            current = repo.find_attempt(old_row["id"])
            self.assertEqual({k:current[k] for k in old_row}, old_row)
            self.assertGreaterEqual(current["deadline_at"], current["expires_at"])
            self.assertTrue(ProjectService(repo).apply(plan())["replayed"])
            lease = self.claim(repo)
            self.assertTrue(lease["replayed"])
            self.assertEqual(lease["attempt_id"], old_row["id"])
            self.assertEqual(send(WorkerService(repo), lease)["status"], "awaiting_review")

    def test_http_control_endpoints_and_timeout_schema(self):
        import httpx
        from game_factory.api.app import create_app
        self.setup_plan()
        async def exercise():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(Path("unused.sqlite3"), repository_factory=self.repo)),
                                         base_url="http://127.0.0.1:8000/api/v1") as client:
                body = {"project":"lease-demo","agent":"dev","worker":"worker-a","claim_key":"one","timeout_seconds":20}
                self.assertTrue((await client.post("/projects/lease-demo/pause", json={})).json()["paused"])
                self.assertIsNone((await client.post("/workers/claim", json=body)).json()["lease"])
                self.assertFalse((await client.post("/projects/lease-demo/resume", json={})).json()["paused"])
                self.assertEqual((await client.post("/workers/claim", json={**body,"timeout_seconds":3601})).status_code, 422)
                lease = (await client.post("/workers/claim", json=body)).json()["lease"]
                self.assertIn("deadline_at", lease)
                response = await client.post(f"/jobs/{lease['job_id']}/cancel", json={"note":"stop"})
                self.assertEqual(response.json()["status"], "canceled")
                self.assertEqual((await client.post(f"/attempts/{lease['attempt_id']}/heartbeat",
                                                     json={"worker":lease["worker"],"fence":lease["fence"]})).status_code, 409)
                self.assertEqual((await client.post("/projects/lease-demo/reconcile", json={})).json()["expired"], 0)
        asyncio.run(exercise())
