from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


class FactoryCliTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "state.sqlite3"
        self.argv = [sys.executable, "-m", "game_factory", "--db", str(self.db)]

    def cli(self, *args, code=0):
        result = subprocess.run([*self.argv, *map(str, args)], capture_output=True, text=True,
                                encoding="utf-8", env=self.utf8_env(), timeout=15)
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout) if result.stdout else result.stderr

    @staticmethod
    def utf8_env():
        import os
        return {**os.environ, "PYTHONIOENCODING": "utf-8"}

    def submit(self, fixture="success"):
        return self.cli("submit", "--key", "hall-1", "--brief", "Konağın giriş salonu",
                        "--fixture", fixture)

    def artifact(self, job_id):
        return self.cli("show", job_id)["artifact"]

    def test_end_to_end_restart_gate_and_replay(self):
        job = self.submit()
        self.assertFalse(job["replayed"])
        job_id = job["id"]
        self.assertEqual(self.submit(), {"id": job_id, "status": "queued", "replayed": True})
        self.assertEqual(self.cli("run", job_id)["status"], "awaiting_review")
        artifact = self.artifact(job_id)
        canonical = json.dumps(artifact["payload"], ensure_ascii=False, sort_keys=True,
                               separators=(",", ":"))
        self.assertEqual(hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                         artifact["sha256"])
        self.assertEqual(artifact["payload"]["estimated_cost_usd"], 0)
        self.assertEqual(self.cli("run", job_id)["status"], "awaiting_review")
        self.cli("review", job_id, "approve", "--sha256", artifact["sha256"], "--note", "OK")
        self.assertEqual(self.cli("run", job_id)["status"], "complete")
        self.assertEqual(self.cli("run", job_id)["status"], "complete")
        self.assertEqual(self.artifact(job_id), artifact)
        self.assertEqual(
            [item["event"] for item in self.cli("show", job_id)["audit"]],
            ["submitted", "attempt_started", "artifact_created", "awaiting_review",
             "approved", "completed"],
        )

    def test_wrong_hash_fails_and_rejection_does_not_finish(self):
        job_id = self.submit()["id"]
        self.cli("run", job_id)
        self.cli("review", job_id, "approve", "--sha256", "wrong", "--note", "OK", code=2)
        self.assertEqual(self.cli("show", job_id)["status"], "awaiting_review")
        digest = self.artifact(job_id)["sha256"]
        self.cli("review", job_id, "reject", "--sha256", digest, "--note", "Redo")
        self.cli("review", job_id, "approve", "--sha256", digest, "--note", "OK", code=2)
        self.assertEqual(self.cli("run", job_id)["status"], "rejected")

    def test_retry_persists_then_succeeds(self):
        job_id = self.submit("fail-first")["id"]
        self.assertEqual(self.cli("run", job_id), {"id": job_id, "status": "queued", "attempts": 1})
        self.assertIsNone(self.artifact(job_id))
        self.assertEqual(self.cli("run", job_id)["attempts"], 2)
        self.assertIsNotNone(self.artifact(job_id))

    def test_retry_budget_exhausted(self):
        job_id = self.submit("always-fail")["id"]
        for attempt in (1, 2):
            self.assertEqual(self.cli("run", job_id)["attempts"], attempt)
        for _ in range(2):
            self.assertEqual(self.cli("run", job_id, code=1)["attempts"], 3)
        self.assertEqual(self.cli("show", job_id)["status"], "failed")
        self.assertIsNone(self.artifact(job_id))

    def test_concurrent_cli_run_creates_one_artifact(self):
        job_id = self.submit()["id"]
        with subprocess.Popen([*self.argv, "run", str(job_id)], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as first:
            self.cli("run", job_id)
            _, error = first.communicate(timeout=15)
            self.assertEqual(first.returncode, 0, error)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM artifacts").fetchone()[0], 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_conflicting_idempotency_key(self):
        self.submit()
        error = self.cli("submit", "--key", "hall-1", "--brief", "Different", code=2)
        self.assertIn("different inputs", error)

    def test_non_mock_provider_fail_closed(self):
        self.cli("submit", "--key", "hall-1", "--brief", "Hall", "--provider", "openai", code=2)
        self.assertFalse(self.db.exists())


if __name__ == "__main__":
    unittest.main()
