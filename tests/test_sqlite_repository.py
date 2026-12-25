"""Adapter-specific transaction and pre-refactor database compatibility gates."""
from contextlib import closing
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from game_factory.application import WorkflowService
from game_factory.domain import Artifact
from game_factory.sqlite_repository import open_repository


# Captured original Foundation schema before Step 18, independent of adapter SCHEMA.
LEGACY_SCHEMA = """
CREATE TABLE jobs (
    id INTEGER PRIMARY KEY,
    request_key TEXT NOT NULL UNIQUE,
    brief TEXT NOT NULL,
    fixture TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN
      ('queued','awaiting_review','approved','rejected','complete','failed')),
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE artifacts (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
    payload TEXT NOT NULL,
    sha256 TEXT NOT NULL
);
CREATE TABLE audit (
    seq INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    event TEXT NOT NULL,
    detail TEXT,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class SQLiteRepositoryTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.sqlite3"

    def test_existing_database_resumes_and_keeps_artifact_and_audit(self):
        output = {"brief": "Önceki sürüm eseri", "estimated_cost_usd": 0,
                  "kind": "scene_brief", "provider": "mock",
                  "review_checklist": ["The interaction is observable without an explanatory popup.",
                                       "The output can be independently reviewed before integration."],
                  "schema_version": 1}
        payload = json.dumps(output, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = "c622a66b5b4d7cda0aaeb2d8df1e5bb012675de49ba01e33d0075857d851d9e5"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(LEGACY_SCHEMA)
            db.execute("INSERT INTO jobs VALUES (1,?,?,?,'awaiting_review',1)",
                       ("legacy", output["brief"], "success"))
            db.execute("INSERT INTO artifacts VALUES (1,?,?)", (payload, digest))
            for event, detail in (("submitted", None), ("attempt_started", "1"),
                                  ("artifact_created", digest), ("awaiting_review", None)):
                db.execute("INSERT INTO audit(job_id,event,detail) VALUES (1,?,?)", (event, detail))
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        with open_repository(self.path) as repo:
            service = WorkflowService(repo)
            before = service.show(1)
            self.assertEqual(before["artifact"], {"payload": output, "sha256": digest})
            self.assertEqual(service.run(1)["status"], "awaiting_review")
            self.assertEqual(service.show(1), before)
            service.review(1, "approve", digest, "Old artifact accepted")
        with open_repository(self.path) as repo:
            service = WorkflowService(repo)
            self.assertEqual(service.run(1)["status"], "complete")
            after = service.show(1)
            self.assertEqual(after["artifact"], before["artifact"])
            self.assertEqual(after["audit"][:4], before["audit"])
            self.assertEqual([e["event"] for e in after["audit"][4:]], ["approved", "completed"])
            self.assertEqual(repo.find_artifact(1), Artifact(payload, digest))

    def test_sqlite_rolls_back_state_artifact_and_audit_together(self):
        with open_repository(self.path) as repo:
            service = WorkflowService(repo)
            key = service.submit("key", "Brief")["id"]
            before = service.show(key)
            append_audit = repo.append_audit

            def fail_after_artifact(job_id, event, detail=None):
                if event == "awaiting_review":
                    raise sqlite3.OperationalError("injected audit failure")
                append_audit(job_id, event, detail)

            with patch.object(repo, "append_audit", side_effect=fail_after_artifact):
                with self.assertRaises(sqlite3.OperationalError):
                    service.run(key)
            self.assertEqual(service.show(key), before)
            self.assertEqual(service.run(key), {"id": key, "status": "awaiting_review", "attempts": 1})
