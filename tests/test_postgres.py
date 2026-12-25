"""Opt-in real PostgreSQL gates; every integration test owns a random schema."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

from game_factory.application import WorkflowService
from game_factory.domain import Artifact, ConflictError
from game_factory.persistence import MigrationError, StorageError


class StorageSelectionTest(unittest.TestCase):
    def test_postgres_requires_explicit_dsn_without_sqlite_fallback(self):
        env = {k: v for k, v in os.environ.items() if k != "AGF_POSTGRES_DSN"}
        root = Path(__file__).resolve().parents[1]
        env["PYTHONPATH"] = str(root)
        with TemporaryDirectory() as directory:
            for command in (["game_factory", "--storage", "postgres", "show", "1"],
                            ["game_factory.migrate", "--check"]):
                result = subprocess.run([sys.executable, "-m", *command], cwd=directory,
                                        env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("AGF_POSTGRES_DSN", result.stderr)
                self.assertEqual(list(Path(directory).iterdir()), [])


@unittest.skipUnless(importlib.util.find_spec("psycopg"), "install requirements-api.txt")
class MigrationFilesTest(unittest.TestCase):
    def test_normalized_checksum_and_version_gap(self):
        from game_factory.postgres_migrations import load_migrations
        with TemporaryDirectory() as directory:
            path = Path(directory)
            first = path / "0001_first.sql"
            first.write_bytes(b"SELECT 1;\r\n")
            a = load_migrations(path)
            first.write_bytes(b"SELECT 1;\n")
            self.assertEqual(a, load_migrations(path))
            (path / "0003_gap.sql").write_bytes(b"SELECT 2;")
            with self.assertRaises(MigrationError):
                load_migrations(path)


@unittest.skipUnless(os.environ.get("AGF_TEST_POSTGRES_DSN"),
                     "set AGF_TEST_POSTGRES_DSN to a disposable test database")
class PostgreSQLTest(unittest.TestCase):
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

    def schema_exists(self):
        with self.connect() as db:
            return db.execute("SELECT to_regnamespace(%s) IS NOT NULL AS present",
                              (self.schema,)).fetchone()["present"]

    def test_migration_requires_explicit_apply_and_detects_tampering(self):
        from game_factory.postgres_migrations import check_schema, load_migrations
        with self.assertRaises(MigrationError):
            with self.repo():
                pass
        self.assertFalse(self.schema_exists())
        self.assertEqual(self.migrate()["newly_applied"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(self.migrate()["newly_applied"], [])
        self.assertEqual(check_schema(self.dsn, schema=self.schema)["current_version"], 6)
        with self.connect() as db:
            row = db.execute("SELECT version,name,checksum FROM schema_migrations").fetchone()
            self.assertEqual(row["checksum"], load_migrations()[0].checksum)
            db.execute("UPDATE schema_migrations SET checksum='tampered' WHERE version=1")
        with self.assertRaises(MigrationError):
            self.migrate()
        with self.assertRaises(MigrationError):
            with self.repo():
                pass

    def test_newer_history_rejected(self):
        self.migrate()
        with self.connect() as db:
            db.execute("INSERT INTO schema_migrations(version,name,checksum) VALUES (7,'future','future')")
        with self.assertRaises(MigrationError):
            self.migrate()
        with self.assertRaises(MigrationError):
            with self.repo():
                pass

    def test_failed_migration_rolls_back_all_ddl_and_ledger(self):
        from game_factory.postgres_migrations import Migration, load_migrations
        statement = "CREATE TABLE probe(id integer); SELECT invalid_column FROM probe;"
        broken = Migration(7, "broken", statement, hashlib.sha256(statement.encode()).hexdigest())
        initial = load_migrations()
        with patch("game_factory.postgres_migrations.load_migrations", return_value=initial + (broken,)):
            with self.assertRaises(StorageError):
                self.migrate()
        self.assertFalse(self.schema_exists())
        self.migrate()
        with patch("game_factory.postgres_migrations.load_migrations", return_value=initial + (broken,)):
            with self.assertRaises(StorageError):
                self.migrate()
        with self.connect() as db:
            self.assertIsNone(db.execute("SELECT to_regclass('probe') AS probe").fetchone()["probe"])
            self.assertEqual(db.execute("SELECT count(*) AS n FROM schema_migrations").fetchone()["n"], 6)

    def test_reconnect_digest_review_replay_and_completion(self):
        self.migrate()
        with self.repo() as repo:
            svc = WorkflowService(repo)
            key = svc.submit("key", "Konağın giriş salonu")["id"]
            self.assertEqual(svc.run(key)["status"], "awaiting_review")
            before = svc.show(key)
            self.assertEqual(Artifact.from_output(before["artifact"]["payload"]).sha256,
                             before["artifact"]["sha256"])
        with self.repo() as repo:
            svc = WorkflowService(repo)
            self.assertEqual(svc.show(key), before)
            self.assertTrue(svc.submit("key", "Konağın giriş salonu")["replayed"])
            with self.assertRaises(ConflictError):
                svc.submit("key", "Changed")
            self.assertEqual(svc.run(key)["status"], "awaiting_review")
            with self.assertRaises(ConflictError):
                svc.review(key, "approve", "0"*64, "Wrong")
            svc.review(key, "approve", before["artifact"]["sha256"], "OK")
        with self.repo() as repo:
            svc = WorkflowService(repo)
            self.assertEqual(svc.run(key)["status"], "complete")
            after = svc.show(key)
            self.assertEqual(after["artifact"], before["artifact"])
            self.assertEqual(after["audit"][:4], before["audit"])
            self.assertEqual([row["event"] for row in after["audit"][-2:]], ["approved", "completed"])

    def test_concurrent_submit_and_run_produce_one_artifact(self):
        self.migrate()
        barrier = Barrier(4)
        def submit(_):
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return WorkflowService(repo).submit("same", "Brief")
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(submit, range(4)))
        self.assertEqual(len({r["id"] for r in results}), 1)
        self.assertEqual(sum(not r["replayed"] for r in results), 1)
        key = results[0]["id"]
        def run(_):
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return WorkflowService(repo).run(key)
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertTrue(all(r["attempts"] == 1 and r["status"] == "awaiting_review"
                                for r in pool.map(run, range(4))))
        with self.repo() as repo:
            result = WorkflowService(repo).show(key)
            self.assertEqual(len(result["audit"]), 4)
            self.assertIsNotNone(result["artifact"])
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) AS n FROM artifacts").fetchone()["n"], 1)

    def test_failed_write_rolls_back_artifact_audit_and_job(self):
        self.migrate()
        with self.repo() as repo:
            svc = WorkflowService(repo)
            key = svc.submit("key", "Brief")["id"]
            before = svc.show(key)
            append = repo.append_audit
            def fail(job_id, event, detail=None):
                if event == "awaiting_review":
                    raise RuntimeError("injected")
                append(job_id, event, detail)
            with patch.object(repo, "append_audit", side_effect=fail):
                with self.assertRaises(RuntimeError):
                    svc.run(key)
            self.assertEqual(svc.show(key), before)
            self.assertEqual(svc.run(key)["attempts"], 1)

    def test_read_snapshot_does_not_mix_concurrent_states(self):
        self.migrate()
        with self.repo() as reader:
            key = WorkflowService(reader).submit("key", "Brief")["id"]
            with reader.transaction(write=False):
                self.assertEqual(reader.find_job(key).status.value, "queued")
                with self.repo() as writer:
                    WorkflowService(writer).run(key)
                self.assertEqual(reader.find_job(key).status.value, "queued")
                self.assertIsNone(reader.find_artifact(key))
                self.assertEqual(len(reader.list_audit(key)), 1)
            self.assertEqual(WorkflowService(reader).show(key)["status"], "awaiting_review")

    def test_retry_and_reject(self):
        self.migrate()
        with self.repo() as repo:
            svc = WorkflowService(repo)
            key = svc.submit("retry", "Brief", "always-fail")["id"]
            for state in ("queued", "queued", "failed", "failed"):
                self.assertEqual(svc.run(key)["status"], state)
            self.assertEqual(svc.show(key)["attempts"], 3)
            self.assertIsNone(svc.show(key)["artifact"])
            key = svc.submit("reject", "Brief", "fail-first")["id"]
            self.assertEqual(svc.run(key)["status"], "queued")
            self.assertEqual(svc.run(key)["status"], "awaiting_review")
            svc.review(key, "reject", svc.show(key)["artifact"]["sha256"], "Rejected")
            self.assertEqual(svc.run(key)["status"], "rejected")

    def test_api_and_repository_share_state_and_storage_errors(self):
        import httpx
        from game_factory.api.app import create_app
        async def exercise(path):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=create_app(path, repository_factory=self.repo)),
                base_url="http://127.0.0.1:8000",
            ) as client:
                unavailable = await client.post("/api/v1/jobs", json={"key": "api", "brief": "Brief"})
                self.assertEqual(unavailable.status_code, 503)
                self.assertEqual(unavailable.json()["error"]["code"], "storage_unavailable")
                self.migrate()
                created = await client.post("/api/v1/jobs", json={"key": "api", "brief": "Brief"})
                self.assertEqual(created.status_code, 201)
                key = created.json()["id"]
                with self.repo() as repo:
                    WorkflowService(repo).run(key)
                view = await client.get(f"/api/v1/jobs/{key}")
                self.assertEqual(view.status_code, 200)
                self.assertEqual(view.json()["status"], "awaiting_review")
                self.assertFalse(path.exists())
        with TemporaryDirectory() as directory:
            asyncio.run(exercise(Path(directory) / "unused.sqlite3"))
