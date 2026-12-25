"""Exercise the service without a database or CLI through its repository port."""
from contextlib import contextmanager
from dataclasses import replace
import unittest

from game_factory.application import WorkflowService
from game_factory.domain import AuditEntry, Job, JobStatus, WorkflowError


class MemoryRepository:
    """Single-threaded test double, not a production persistence adapter."""
    def __init__(self):
        self.jobs = {}
        self.artifacts = {}
        self.events = []
        self.active = None
        self.fail_event = None

    @contextmanager
    def transaction(self, *, write=True):
        assert self.active is None
        snapshot = (self.jobs.copy(), self.artifacts.copy(), self.events.copy())
        self.active = "write" if write else "read"
        try:
            yield
        except BaseException:
            self.jobs, self.artifacts, self.events = snapshot
            raise
        finally:
            self.active = None

    def find_request(self, key):
        assert self.active is not None
        return next((j for j in self.jobs.values() if j.request_key == key), None)

    def find_job(self, job_id):
        assert self.active is not None
        return self.jobs.get(job_id)

    def dispatch_block_reason(self, job_id):
        assert self.active == "write"
        return None

    def schedule_retry(self, job_id, seconds):
        assert self.active == "write"

    def has_unmet_dependencies(self, job_id):
        assert self.active == "write"
        return False

    def create_job(self, key, brief, fixture):
        assert self.active == "write"
        job_id = len(self.jobs) + 1
        self.jobs[job_id] = Job(job_id, key, brief, fixture, JobStatus.QUEUED)
        return job_id

    def update_job(self, job_id, status, attempts):
        assert self.active == "write"
        self.jobs[job_id] = replace(self.jobs[job_id], status=status, attempts=attempts)

    def validate_legacy_review(self, job_id):
        assert self.active == "write"

    def find_artifact(self, job_id):
        assert self.active is not None
        return self.artifacts.get(job_id)

    def insert_artifact(self, job_id, artifact):
        assert self.active == "write" and job_id not in self.artifacts
        self.artifacts[job_id] = artifact

    def append_audit(self, job_id, event, detail=None):
        assert self.active == "write"
        if event == self.fail_event:
            raise RuntimeError("test audit failure")
        self.events.append((job_id, AuditEntry(len(self.events) + 1, event, detail, "fixed")))

    def list_audit(self, job_id):
        assert self.active is not None
        return [event for key, event in self.events if key == job_id]


class ApplicationTest(unittest.TestCase):
    def setUp(self):
        self.repo = MemoryRepository()
        self.service = WorkflowService(self.repo)

    def test_mock_review_to_completion_independent_of_storage(self):
        key = self.service.submit("key", "Brief")["id"]
        self.assertTrue(self.service.submit("key", "Brief")["replayed"])
        self.assertEqual(self.service.run(key)["status"], "awaiting_review")
        before = self.service.show(key)
        self.assertEqual(self.service.run(key)["status"], "awaiting_review")
        with self.assertRaises(WorkflowError):
            self.service.review(key, "approve", "bad", "OK")
        self.assertEqual(self.service.show(key), before)
        self.service.review(key, "approve", before["artifact"]["sha256"], "OK")
        self.assertEqual(self.service.run(key)["status"], "complete")
        self.assertEqual(self.service.run(key)["status"], "complete")
        result = self.service.show(key)
        self.assertEqual(result["artifact"], before["artifact"])
        self.assertEqual([a["event"] for a in result["audit"]],
                         ["submitted", "attempt_started", "artifact_created",
                          "awaiting_review", "approved", "completed"])

    def test_unexpected_persistence_failure_rolls_back_and_can_retry(self):
        key = self.service.submit("key", "Brief")["id"]
        before = self.service.show(key)
        self.repo.fail_event = "awaiting_review"
        with self.assertRaises(RuntimeError):
            self.service.run(key)
        self.assertEqual(self.service.show(key), before)
        self.repo.fail_event = None
        self.assertEqual(self.service.run(key)["status"], "awaiting_review")

    def test_missing_jobs_and_invalid_fixture_fail_closed(self):
        for callback in (lambda: self.service.run(1), lambda: self.service.show(1),
                         lambda: self.service.review(1, "approve", "x", "OK"),
                         lambda: self.service.submit("key", "Brief", "openai")):
            with self.assertRaises(WorkflowError):
                callback()
        self.assertEqual(self.repo.jobs, {})
