import hashlib
import unittest
from dataclasses import replace

from game_factory.domain import (
    Artifact, Job, JobStatus, MAX_ATTEMPTS, WorkflowError, review_status,
    retry_status, run_action, start_attempt, validate_replay,
    validate_review_note, validate_submission,
)


class DomainTest(unittest.TestCase):
    def setUp(self):
        self.job = Job(1, "hall", "Konağın giriş salonu", "success", JobStatus.QUEUED)

    def test_run_action_for_every_status(self):
        expected = {JobStatus.QUEUED: "generate", JobStatus.APPROVED: "complete"}
        for status in JobStatus:
            with self.subTest(status=status):
                self.assertEqual(run_action(status), expected.get(status, "noop"))

    def test_attempts_are_bounded(self):
        for count in range(MAX_ATTEMPTS):
            self.assertEqual(start_attempt(replace(self.job, attempts=count)), count + 1)
        for job in (replace(self.job, attempts=3), replace(self.job, attempts=-1),
                    replace(self.job, status=JobStatus.AWAITING_REVIEW)):
            with self.assertRaises(WorkflowError):
                start_attempt(job)
        self.assertEqual(retry_status(1), JobStatus.QUEUED)
        self.assertEqual(retry_status(2), JobStatus.QUEUED)
        self.assertEqual(retry_status(3), JobStatus.FAILED)

    def test_canonical_artifact_hash_and_payload(self):
        artifact = Artifact.from_output({"z": "İzmir", "a": 0})
        self.assertEqual(artifact.payload, '{"a":0,"z":"İzmir"}')
        self.assertEqual(artifact.sha256, hashlib.sha256(artifact.payload.encode("utf-8")).hexdigest())
        self.assertEqual(Artifact.from_output({"a": 0, "z": "İzmir"}), artifact)
        view = artifact.view()
        view["payload"]["a"] = 99
        self.assertEqual(artifact.view()["payload"]["a"], 0)

    def test_review_requires_awaiting_review_and_matching_artifact(self):
        job = replace(self.job, status=JobStatus.AWAITING_REVIEW)
        artifact = Artifact.from_output({"a": "hall"})
        for decision, status in (("approve", JobStatus.APPROVED), ("reject", JobStatus.REJECTED)):
            self.assertEqual(review_status(job, artifact, artifact.sha256, decision), status)
        for bad_job, bad_artifact, digest, decision in (
            (self.job, artifact, artifact.sha256, "approve"),
            (job, None, artifact.sha256, "approve"),
            (job, artifact, "wrong", "approve"),
            (job, artifact, artifact.sha256, "invalid"),
        ):
            with self.assertRaises(WorkflowError):
                review_status(bad_job, bad_artifact, digest, decision)

    def test_submission_validation_and_replay(self):
        validate_submission("a" * 128, "b" * 4096, "success")
        for key, brief, fixture in ((" ", "x", "success"), ("a", "", "success"),
                                    ("a" * 129, "b", "success"), ("a", "b" * 4097, "success"),
                                    ("a", "b", "external")):
            with self.assertRaises(WorkflowError):
                validate_submission(key, brief, fixture)
        validate_replay(self.job, self.job.brief, self.job.fixture)
        for brief, fixture in (("different", "success"), (self.job.brief, "fail-first")):
            with self.assertRaises(WorkflowError):
                validate_replay(self.job, brief, fixture)

    def test_review_note_validation(self):
        self.assertEqual(validate_review_note("  yes  "), "yes")
        self.assertEqual(validate_review_note("a" * 1024), "a" * 1024)
        for invalid in (" ", "a" * 1025):
            with self.assertRaises(WorkflowError):
                validate_review_note(invalid)
