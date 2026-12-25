"""Digest-bound review and bounded revision lineage; no external uploads."""
import hashlib
import re

from ..domain import (Artifact, ConflictError, JobNotFoundError, JobStatus, MAX_ATTEMPTS,
                      ValidationError, review_status, validate_review_note)
from ..persistence import StorageError
from ..workers.domain import validate_id
from .ports import ArtifactRepository


class ArtifactService:
    def __init__(self, repo: ArtifactRepository):
        self.repo = repo

    def _job(self, job_id):
        validate_id(job_id)
        job = self.repo.find_job(job_id)
        if job is None:
            raise JobNotFoundError("job not found")
        return job

    def _revision(self, job_id, revision_id):
        validate_id(revision_id)
        row = self.repo.get_revision(job_id, revision_id)
        if row is None:
            raise JobNotFoundError("artifact revision not found")
        if hashlib.sha256(row["payload"].encode("utf-8")).hexdigest() != row["sha256"]:
            raise StorageError("artifact digest verification failed")
        return row

    @staticmethod
    def _validate_digest(sha256):
        if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ValidationError("invalid artifact digest")

    @staticmethod
    def _metadata(row):
        return {k: row[k] for k in ("id","job_id","revision_no","previous_id","attempt_number",
                    "attempt_id","source","sha256","byte_length","created_at","current",
                    "decision","reviewed_at","revision_requested_at")}

    def list(self, job_id):
        with self.repo.transaction(write=False):
            job = self._job(job_id)
            return {"job_id": job.id, "status": job.status.value,
                    "revisions": [self._metadata(r) for r in self.repo.list_revisions(job_id)]}

    def show(self, job_id, revision_id):
        with self.repo.transaction(write=False):
            self._job(job_id)
            row = self._revision(job_id, revision_id)
            return {**self._metadata(row), "media_type": "application/json", "content": row["payload"]}

    def review(self, job_id, revision_id, decision, sha256, note):
        self._validate_digest(sha256)
        note = validate_review_note(note)
        if decision not in ("approve", "reject"):
            raise ValidationError("unsupported review decision")
        repo = self.repo
        with repo.transaction():
            job = self._job(job_id)
            row = self._revision(job_id, revision_id)
            if row["sha256"] != sha256:
                raise ConflictError("review hash does not match the revision")
            if row["decision"] is not None:
                if (row["decision"], row["review_note"]) != (decision, note):
                    raise ConflictError("revision already has a different review")
                return {"revision_id": revision_id, "sha256": sha256,
                        "decision": decision, "replayed": True}
            if not row["current"]:
                raise ConflictError("revision is not the current candidate")
            state = review_status(job, Artifact(row["payload"], row["sha256"]), sha256, decision)
            repo.update_job(job.id, state, job.attempts)
            repo.append_audit(job.id, state.value, note)
            return {"revision_id": revision_id, "sha256": sha256, "decision": decision, "replayed": False}

    def revise(self, job_id, revision_id, sha256, note):
        self._validate_digest(sha256)
        note = validate_review_note(note)
        repo = self.repo
        with repo.transaction():
            job = self._job(job_id)
            row = self._revision(job_id, revision_id)
            if row["sha256"] != sha256:
                raise ConflictError("revision request hash does not match the artifact")
            if row["revision_requested_at"] is not None:
                if row["request_note"] != note:
                    raise ConflictError("revision already requested with different feedback")
                return {"revision_id": revision_id, "sha256": sha256, "replayed": True}
            if not row["current"] or row["decision"] != "reject" or job.status != JobStatus.REJECTED:
                raise ConflictError("only the current rejected revision may be revised")
            if job.attempts >= MAX_ATTEMPTS:
                raise ConflictError("job attempt budget exhausted")
            repo.request_revision(job.id, revision_id, note)
            repo.update_job(job.id, JobStatus.QUEUED, job.attempts)
            return {"revision_id": revision_id, "sha256": sha256, "replayed": False}
