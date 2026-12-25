"""Artifact history, digest-bound review, explicit retry and migration gates."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

from game_factory.application import WorkflowService
from game_factory.artifacts.application import ArtifactService
from game_factory.domain import ConflictError, JobNotFoundError, ValidationError
from game_factory.events.application import EventService
from game_factory.orchestration.application import ProjectService
from game_factory.lifecycle.application import LifecycleService
from game_factory.persistence import StorageError
from game_factory.workers.application import WorkerService
from test_workers import plan, send


@unittest.skipUnless(os.environ.get("AGF_TEST_POSTGRES_DSN"), "set explicit test DSN")
class ArtifactPostgresTest(unittest.TestCase):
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

    def setup_project(self):
        self.migrate()
        with self.repo() as repo:
            return ProjectService(repo).apply(plan())["tasks"][0]["job_id"]

    def reject(self, repo, job):
        svc, registry = WorkflowService(repo), ArtifactService(repo)
        svc.run(job)
        revision = registry.list(job)["revisions"][-1]
        registry.review(job,revision["id"],"reject",revision["sha256"],"PRIVATE-REVIEW")
        return revision

    def test_registry_immutable_bytes_legacy_review_and_history(self):
        self.migrate()
        with self.repo() as repo:
            workflow, registry = WorkflowService(repo), ArtifactService(repo)
            key = workflow.submit("key","Türkçe brief")["id"]
            self.assertEqual(registry.list(key)["revisions"],[])
            workflow.run(key)
            r = registry.list(key)["revisions"][0]
            self.assertEqual((r["revision_no"],r["attempt_number"],r["source"]),(1,1,"direct"))
            content = registry.show(key,r["id"])
            self.assertEqual(hashlib.sha256(content["content"].encode()).hexdigest(),r["sha256"])
            self.assertEqual(len(content["content"].encode()),r["byte_length"])
            workflow.review(key,"approve",r["sha256"],"ok")
            self.assertEqual(registry.list(key)["revisions"][0]["decision"],"approve")
            self.assertTrue(registry.review(key,r["id"],"approve",r["sha256"],"ok")["replayed"])
            workflow.run(key)
            with self.assertRaises(ConflictError):
                registry.revise(key,r["id"],r["sha256"],"no")
        for statement in ("UPDATE artifact_revisions SET payload='changed'",
                          "DELETE FROM artifact_reviews", "DELETE FROM artifacts"):
            with self.assertRaises(StorageError):
                with self.connect() as db:
                    db.execute(statement)
        with self.repo() as repo:
            self.assertEqual(ArtifactService(repo).show(key,r["id"])["content"],content["content"])

    def test_same_digest_stale_review_and_dependency_gate(self):
        job = self.setup_project()
        with self.repo() as repo:
            workflow,registry = WorkflowService(repo),ArtifactService(repo)
            r1 = self.reject(repo,job)
            receipt = registry.revise(job,r1["id"],r1["sha256"],"PRIVATE-REVISION")
            self.assertFalse(receipt["replayed"])
            self.assertIsNone(workflow.show(job)["artifact"])
            self.assertEqual(workflow.show(job)["status"],"queued")
            self.assertTrue(registry.revise(job,r1["id"],r1["sha256"],"PRIVATE-REVISION")["replayed"])
            with self.assertRaises(ConflictError):
                registry.revise(job,r1["id"],r1["sha256"],"different")
            workflow.run(job)
            r2 = registry.list(job)["revisions"][1]
            self.assertEqual((r2["previous_id"],r2["revision_no"],r2["attempt_number"]),(r1["id"],2,2))
            self.assertEqual(r2["sha256"],r1["sha256"]) # identical content does not imply identical revision
            with self.assertRaises(ConflictError):
                workflow.review(job,"approve",r1["sha256"],"stale legacy approval")
            with self.assertRaises(ConflictError):
                registry.review(job,r1["id"],"approve",r1["sha256"],"stale approval")
            with self.assertRaises(ConflictError):
                registry.review(job,r2["id"],"approve","0"*64,"wrong")
            self.assertTrue(registry.review(job,r1["id"],"reject",r1["sha256"],"PRIVATE-REVIEW")["replayed"])
            self.assertEqual(workflow.show(job)["status"],"awaiting_review")
            self.assertEqual(ProjectService(repo).ready("lease-demo","qa"),[])
            registry.review(job,r2["id"],"approve",r2["sha256"],"OK")
            self.assertEqual(ProjectService(repo).ready("lease-demo","qa"),[])
            workflow.run(job)
            self.assertEqual(len(ProjectService(repo).ready("lease-demo","qa")),1)
            snap = EventService(repo).snapshot("lease-demo")
            self.assertEqual(snap["tasks"][0]["artifact_revision_id"],r2["id"])
            events = EventService(repo).page("lease-demo")["events"]
            self.assertIn("artifact.revision_requested",{e["kind"] for e in events})
            self.assertNotIn("PRIVATE",json.dumps(snap)+json.dumps(events)+json.dumps(registry.list(job)))
            self.assertEqual(registry.show(job,r1["id"])["content"],registry.show(job,r2["id"])["content"])

    def test_worker_lineage_fences_and_old_result_replay(self):
        job = self.setup_project()
        with self.repo() as repo:
            workers,registry = WorkerService(repo),ArtifactService(repo)
            lease = workers.claim("lease-demo","dev","worker-a","one")["lease"]
            send(workers,lease)
            r1 = registry.list(job)["revisions"][0]
            self.assertEqual((r1["attempt_id"],r1["source"]),(lease["attempt_id"],"worker"))
            registry.review(job,r1["id"],"reject",r1["sha256"],"no")
            registry.revise(job,r1["id"],r1["sha256"],"again")
            second = workers.claim("lease-demo","dev","worker-a","two")["lease"]
            self.assertEqual(second["fence"],2)
            self.assertTrue(send(workers,lease)["replayed"])
            self.assertEqual(WorkflowService(repo).show(job)["status"],"leased")
            send(workers,second)
            r2 = registry.list(job)["revisions"][1]
            self.assertEqual((r2["attempt_id"],r2["previous_id"]),(second["attempt_id"],r1["id"]))

    def test_bound_attempts_and_paused_project(self):
        job = self.setup_project()
        with self.repo() as repo:
            registry = ArtifactService(repo)
            for n in range(1,4):
                r = self.reject(repo,job)
                self.assertEqual(r["attempt_number"],n)
                if n<3:
                    registry.revise(job,r["id"],r["sha256"],"again")
                    LifecycleService(repo).set_paused("lease-demo",True)
                    with self.assertRaises(ConflictError):
                        WorkflowService(repo).run(job)
                    self.assertIsNone(WorkerService(repo).claim("lease-demo","dev","w","claim"+str(n))["lease"])
                    LifecycleService(repo).set_paused("lease-demo",False)
            with self.assertRaises(ConflictError):
                registry.revise(job,r["id"],r["sha256"],"again")
            self.assertEqual(WorkflowService(repo).show(job)["attempts"],3)
            self.assertEqual(len(registry.list(job)["revisions"]),3)

    def test_atomic_rollback_and_concurrent_review(self):
        job = self.setup_project()
        with self.repo() as repo:
            workflow,registry = WorkflowService(repo),ArtifactService(repo)
            workflow.run(job)
            r = registry.list(job)["revisions"][0]
            before = EventService(repo).snapshot("lease-demo")
            with patch.object(repo,"append_audit",side_effect=RuntimeError("failure")):
                with self.assertRaises(RuntimeError):
                    registry.review(job,r["id"],"reject",r["sha256"],"no")
            self.assertEqual(EventService(repo).snapshot("lease-demo")["cursor"],before["cursor"])
            self.assertIsNone(registry.list(job)["revisions"][0]["decision"])
        barrier = Barrier(2)
        def review(_):
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return ArtifactService(repo).review(job,r["id"],"reject",r["sha256"],"no")
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(not receipt["replayed"] for receipt in pool.map(review,range(2))),1)
        with self.repo() as repo:
            registry = ArtifactService(repo)
            cursor = EventService(repo).snapshot("lease-demo")["cursor"]
            with patch.object(repo,"update_job",side_effect=RuntimeError("failure")):
                with self.assertRaises(RuntimeError):
                    registry.revise(job,r["id"],r["sha256"],"again")
            self.assertEqual(EventService(repo).snapshot("lease-demo")["cursor"],cursor)
            self.assertTrue(registry.list(job)["revisions"][0]["current"])
            self.assertIsNone(registry.list(job)["revisions"][0]["revision_requested_at"])
            self.assertEqual(WorkflowService(repo).show(job)["status"],"rejected")
        barrier = Barrier(2)
        def revise(_):
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return ArtifactService(repo).revise(job,r["id"],r["sha256"],"again")
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(not receipt["replayed"] for receipt in pool.map(revise,range(2))),1)
        with self.repo() as repo:
            self.assertEqual(WorkflowService(repo).show(job)["status"],"queued")
            self.assertEqual(sum(e["kind"]=="artifact.revision_requested" for e in
                                 EventService(repo).page("lease-demo",cursor)["events"]),1)

    def test_v5_upgrade_preserves_legacy_approval_and_worker_attempt(self):
        from game_factory.postgres_migrations import load_migrations
        old = load_migrations()[:5]
        with patch("game_factory.postgres_migrations.load_migrations",return_value=old):
            self.assertEqual(self.migrate()["newly_applied"],[1,2,3,4,5])
        with patch("game_factory.postgres_repository.load_migrations",return_value=old):
            with self.repo() as repo:
                job = ProjectService(repo).apply(plan())["tasks"][0]["job_id"]
                lease = WorkerService(repo).claim("lease-demo","dev","worker-a","one")["lease"]
                send(WorkerService(repo),lease)
                svc = WorkflowService(repo)
                with patch.object(repo,"validate_legacy_review"):
                    svc.review(job,"approve",svc.show(job)["artifact"]["sha256"],"old")
                svc.run(job)
                before = svc.show(job)
                with repo.transaction(write=False):
                    cursor = repo.event_window(1)["last_seq"]
        self.assertEqual(self.migrate()["newly_applied"],[6])
        self.assertEqual(self.migrate()["newly_applied"],[])
        with self.repo() as repo:
            self.assertEqual(WorkflowService(repo).show(job),before)
            r = ArtifactService(repo).list(job)["revisions"][0]
            self.assertEqual((r["source"],r["decision"],r["attempt_id"]),("legacy","approve",lease["attempt_id"]))
            self.assertEqual(EventService(repo).snapshot("lease-demo")["cursor"],str(cursor))

    def test_http_registry_scoping_and_replay(self):
        import httpx
        from game_factory.api.app import create_app
        job = self.setup_project()
        async def exercise():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(Path("unused.sqlite3"),
                    repository_factory=self.repo)),base_url="http://127.0.0.1:8000/api/v1/jobs") as c:
                root = f"/{job}/artifacts"
                await c.post(f"/{job}/run",json={})
                r = (await c.get(root)).json()["revisions"][0]
                url = f"{root}/{r['id']}"
                other = (await c.post("http://127.0.0.1:8000/api/v1/jobs",json={"key":"other","brief":"other"})).json()["id"]
                self.assertEqual((await c.get(f"/{other}/artifacts/{r['id']}")).status_code,404)
                self.assertEqual((await c.get(url)).status_code,200)
                body = {"decision":"reject","sha256":r["sha256"],"note":"private"}
                self.assertFalse((await c.post(url+"/review",json=body)).json()["replayed"])
                self.assertTrue((await c.post(url+"/review",json=body)).json()["replayed"])
                self.assertEqual((await c.post(url+"/revise",json={"sha256":r["sha256"],"note":"another"})).status_code,200)
                self.assertEqual((await c.post(url+"/revise",json={"sha256":"bad","note":"x"})).status_code,422)
        asyncio.run(exercise())


@unittest.skipUnless(all(importlib.util.find_spec(n) for n in ("fastapi","httpx","pydantic")), "install API")
class ArtifactTransportTest(unittest.IsolatedAsyncioTestCase):
    async def test_sqlite_registry_fails_closed(self):
        import httpx
        from game_factory.api.app import create_app
        with TemporaryDirectory() as directory:
            path = Path(directory)/"unused.sqlite3"
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(path)),
                                        base_url="http://127.0.0.1:8000/api/v1/jobs") as c:
                self.assertEqual((await c.get("/1/artifacts")).status_code,409)
                self.assertEqual((await c.post("/1/artifacts/1/revise",json={"sha256":"0"*64,"note":"x"})).status_code,409)
                self.assertFalse(path.exists())
