"""Pure graph rules, and opt-in integration against a real PostgreSQL database."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import partial
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

from game_factory.application import WorkflowService
from game_factory.domain import Artifact, ConflictError, JobNotFoundError, ValidationError
from game_factory.orchestration.application import ProjectService
from game_factory.orchestration.domain import parse_plan, readiness, topological_order
from game_factory.orchestration.__main__ import read_plan
from game_factory.persistence import MigrationError, StorageError
from game_factory.mock_provider import MockProvider


def example():
    return {
        "key": "mansion", "name": "Project Mansion",
        "agents": [
            {"key": "developer", "role": "Developer", "capabilities": ["code", "mock"]},
            {"key": "qa", "role": "QA", "capabilities": ["test"]},
        ],
        "tasks": [
            {"key": "design", "agent": "developer", "brief": "Design hall"},
            {"key": "code", "agent": "developer", "brief": "Implement hall", "depends_on": ["design"]},
            {"key": "props", "agent": "developer", "brief": "Create mock props", "depends_on": ["design"]},
            {"key": "test", "agent": "qa", "brief": "Test hall", "depends_on": ["code", "props"]},
        ],
    }


class DagTest(unittest.TestCase):
    def test_deterministic_order_and_digest(self):
        plan = example()
        parsed = parse_plan(plan)
        self.assertEqual(topological_order({t.key: t.depends_on for t in parsed.tasks}),
                         ("design", "code", "props", "test"))
        plan["tasks"].reverse()
        plan["agents"].reverse()
        plan["agents"][1]["capabilities"].reverse()
        plan["tasks"][0]["depends_on"].reverse()
        self.assertEqual(parsed.sha256, parse_plan(plan).sha256)

    def test_reject_missing_self_cycle_and_disconnected_cycle(self):
        for graph in ({"a": ("missing",)}, {"a": ("a",)}, {"a": ("b",), "b": ("a",)},
                      {"root": (), "a": ("b",), "b": ("c",), "c": ("a",)}):
            with self.subTest(graph=graph), self.assertRaises(ValidationError):
                topological_order(graph)

    def test_reject_invalid_plans(self):
        edits = [
            lambda p: p["tasks"][0].update(agent="missing"),
            lambda p: p["tasks"][0].update(depends_on=["other"]),
            lambda p: p["tasks"][0].update(depends_on=["design"]),
            lambda p: p["tasks"][0].update(depends_on=["test"]),
            lambda p: p["tasks"][1].update(depends_on=["design", "design"]),
            lambda p: p["tasks"].append(deepcopy(p["tasks"][0])),
            lambda p: p["agents"].append(deepcopy(p["agents"][0])),
            lambda p: p["tasks"][0].update(fixture="real"),
            lambda p: p["tasks"][0].update(brief="\x00"),
            lambda p: p["tasks"][0].update(key="other:task"),
            lambda p: p.update(unknown=True),
        ]
        for edit in edits:
            with self.subTest(edit=edit):
                plan = example()
                edit(plan)
                with self.assertRaises(ValidationError):
                    parse_plan(plan)

    def test_long_chain_uses_no_recursion(self):
        graph = {f"n{i:04d}": (() if i == 0 else (f"n{i-1:04d}",)) for i in range(512)}
        self.assertEqual(topological_order(graph), tuple(graph))

    def test_ready_only_when_all_parents_complete(self):
        for status in ("queued", "awaiting_review", "approved", "rejected", "failed", "complete"):
            tasks = [{"key": "a", "status": status, "depends_on": []},
                     {"key": "b", "status": "queued", "depends_on": ["a"]}]
            result = readiness(tasks)
            self.assertEqual(result[1]["ready"], status == "complete")
            self.assertEqual(result[1]["unmet_dependencies"], [] if status == "complete" else ["a"])

    def test_json_duplicate_properties_rejected(self):
        with TemporaryDirectory() as dir:
            path = Path(dir) / "plan.json"
            path.write_text('{"key":"first","key":"second"}', encoding="utf-8")
            with self.assertRaises(ValidationError):
                read_plan(path)
            path.write_text(json.dumps(example()), encoding="utf-8-sig")
            self.assertEqual(read_plan(path), example())


@unittest.skipUnless(os.environ.get("AGF_TEST_POSTGRES_DSN"),
                     "set AGF_TEST_POSTGRES_DSN to a disposable test database")
class DagPostgresTest(unittest.TestCase):
    def setUp(self):
        from game_factory.postgres_connection import connect_postgres
        from game_factory.postgres_migrations import migrate
        from game_factory.postgres_repository import open_postgres_repository
        self.dsn = os.environ["AGF_TEST_POSTGRES_DSN"]
        self.schema = "agf_test_" + uuid4().hex
        self.connect = partial(connect_postgres, self.dsn, self.schema)
        self.migrate = partial(migrate, self.dsn, schema=self.schema)
        self.repo = partial(open_postgres_repository, self.dsn, schema=self.schema)
        self.addCleanup(self.drop_schema)

    def drop_schema(self):
        from psycopg import sql
        with self.connect() as db:
            db.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(self.schema)))

    def test_upgrade_v1_preserves_existing_review_and_artifact(self):
        from game_factory.postgres_migrations import load_migrations
        initial = load_migrations()[:1]
        with patch("game_factory.postgres_migrations.load_migrations", return_value=initial):
            self.assertEqual(self.migrate()["newly_applied"], [1])
        # Populate a genuine v1 schema independently of v4 write queries.
        artifact = Artifact.from_output(MockProvider().generate("Hall", "success", 1))
        with self.connect() as db, db.transaction():
            key = db.execute("INSERT INTO jobs(request_key,brief,fixture,status,attempts) VALUES "
                             "('legacy','Hall','success','awaiting_review',1) RETURNING id").fetchone()["id"]
            db.execute("INSERT INTO artifacts(job_id,payload,sha256) VALUES (%s,%s,%s)",
                       (key, artifact.payload, artifact.sha256))
            for event, detail in (("submitted", None), ("attempt_started", "1"),
                                  ("artifact_created", artifact.sha256), ("awaiting_review", None)):
                db.execute("INSERT INTO audit(job_id,event,detail) VALUES (%s,%s,%s)", (key,event,detail))
        with patch("game_factory.postgres_repository.load_migrations", return_value=initial):
            with self.repo() as repo:
                before = WorkflowService(repo).show(key)
        with self.assertRaises(MigrationError):
            with self.repo():
                pass
        self.assertEqual(self.migrate()["newly_applied"], [2, 3, 4, 5, 6])
        with self.repo() as repo:
            self.assertEqual(WorkflowService(repo).show(key), before)
        self.assertEqual(self.migrate()["newly_applied"], [])
        with self.repo() as repo:
            svc = WorkflowService(repo)
            self.assertEqual(svc.show(key), before)
            svc.review(key, "approve", before["artifact"]["sha256"], "OK")
            self.assertEqual(svc.run(key)["status"], "complete")

    def test_diamond_readiness_and_actual_execution_gate(self):
        self.migrate()
        with self.repo() as repo:
            plan = ProjectService(repo).apply(example())
            jobs = {t["key"]: t["job_id"] for t in plan["tasks"]}
            svc = WorkflowService(repo)
            with self.assertRaises(ConflictError):
                svc.run(jobs["test"])
            self.assertEqual(svc.show(jobs["test"])["attempts"], 0)
            self.assertEqual(len(svc.show(jobs["test"])["audit"]), 1)
            svc.run(jobs["design"])
            digest = svc.show(jobs["design"])["artifact"]["sha256"]
            svc.review(jobs["design"], "approve", digest, "OK")
            self.assertEqual(ProjectService(repo).ready("mansion"), [])
            svc.run(jobs["design"])
        with self.repo() as repo:
            projects = ProjectService(repo)
            self.assertEqual([t["key"] for t in projects.ready("mansion")], ["code", "props"])
            self.assertEqual(projects.ready("mansion", "qa"), [])
            svc = WorkflowService(repo)
            for name in ("code", "props"):
                job = jobs[name]
                svc.run(job)
                svc.review(job, "approve", svc.show(job)["artifact"]["sha256"], "OK")
                svc.run(job)
                if name == "code":
                    self.assertEqual([t["key"] for t in projects.ready("mansion")], ["props"])
            self.assertEqual([t["key"] for t in projects.ready("mansion", "qa")], ["test"])
            self.assertEqual(svc.run(jobs["test"])["status"], "awaiting_review")
            self.assertEqual(projects.ready("mansion"), [])

    def test_invalid_graph_and_mid_write_failure_leave_no_rows(self):
        self.migrate()
        bad = example()
        bad["tasks"][0]["depends_on"] = ["test"]
        with self.repo() as repo:
            with self.assertRaises(ValidationError):
                ProjectService(repo).apply(bad)
            with patch.object(repo, "create_dependency", side_effect=RuntimeError("injected")):
                with self.assertRaises(RuntimeError):
                    ProjectService(repo).apply(example())
        with self.connect() as db:
            for table in ("projects", "agents", "tasks", "task_dependencies", "jobs", "audit"):
                from psycopg import sql
                self.assertEqual(db.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(
                    sql.Identifier(table))).fetchone()["n"], 0)
        with self.repo() as repo:
            self.assertFalse(ProjectService(repo).apply(example())["replayed"])

    def test_concurrent_replay_and_different_plan_conflict(self):
        self.migrate()
        barrier = Barrier(4)
        def apply(_):
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return ProjectService(repo).apply(example())
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(apply, range(4)))
        self.assertEqual(sum(not p["replayed"] for p in results), 1)
        self.assertEqual(len({tuple(t["job_id"] for t in p["tasks"]) for p in results}), 1)
        with self.repo() as repo:
            plan = example()
            plan["name"] = "Changed"
            with self.assertRaises(ConflictError):
                ProjectService(repo).apply(plan)
            self.assertEqual(ProjectService(repo).show("mansion")["name"], "Project Mansion")
            self.assertEqual(len(ProjectService(repo).show("mansion")["tasks"]), 4)

    def test_failed_and_rejected_dependencies_do_not_release(self):
        self.migrate()
        with self.repo() as repo:
            for fixture in ("always-fail", "success"):
                plan = example()
                plan["key"] = fixture
                plan["tasks"][0]["fixture"] = fixture
                project = ProjectService(repo).apply(plan)
                jobs = {t["key"]: t["job_id"] for t in project["tasks"]}
                svc = WorkflowService(repo)
                if fixture == "always-fail":
                    for _ in range(3):
                        svc.run(jobs["design"])
                        # Advance cooldown only in this isolated test schema.
                        repo.db.execute("UPDATE jobs SET retry_not_before=clock_timestamp()-interval '1 second' WHERE id=%s AND status='queued'", (jobs["design"],))
                else:
                    svc.run(jobs["design"])
                    svc.review(jobs["design"], "reject", svc.show(jobs["design"])["artifact"]["sha256"], "No")
                self.assertEqual(ProjectService(repo).ready(fixture), [])
                with self.assertRaises(ConflictError):
                    svc.run(jobs["code"])

    def test_projects_isolated_and_database_cross_project_guard(self):
        self.migrate()
        with self.repo() as repo:
            p1 = ProjectService(repo).apply(example())
            second = example()
            second["key"] = "other"
            second["tasks"] = [{"key": "other", "agent": "qa", "brief": "Other"}]
            p2 = ProjectService(repo).apply(second)
            self.assertNotEqual(p1["id"], p2["id"])
            with self.assertRaises(JobNotFoundError):
                ProjectService(repo).show("absent")
        with self.assertRaises(StorageError):
            with self.repo() as repo, repo.transaction():
                repo.create_dependency(p1["id"], "code", "other")

    def test_existing_http_run_cannot_bypass_dependency_guard(self):
        import httpx
        from game_factory.api.app import create_app
        self.migrate()
        with self.repo() as repo:
            p = ProjectService(repo).apply(example())
        job = next(t["job_id"] for t in p["tasks"] if t["key"] == "test")
        async def exercise():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(
                    app=create_app(Path("unused.sqlite3"), repository_factory=self.repo)),
                    base_url="http://127.0.0.1:8000") as client:
                response = await client.post(f"/api/v1/jobs/{job}/run", json={})
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.json()["error"]["code"], "workflow_conflict")
                view = (await client.get(f"/api/v1/jobs/{job}")).json()
                self.assertEqual(view["attempts"], 0)
                self.assertIsNone(view["artifact"])
        asyncio.run(exercise())
