"""Foundation use cases depend on the repository contract, not SQLite or CLI."""
from dataclasses import asdict
from typing import Any

from .domain import (
    Artifact, Job, JobStatus, JobNotFoundError, ConflictError, run_action, start_attempt,
    retry_status, review_status, validate_replay, validate_review_note,
    validate_submission,
)
from .lifecycle.domain import retry_delay_seconds
from .mock_provider import MockProvider, RetryableError
from .ports import WorkflowRepository


class WorkflowService:
    def __init__(self, repository: WorkflowRepository):
        self.repository = repository

    def _job(self, job_id: int) -> Job:
        job = self.repository.find_job(job_id)
        if job is None:
            raise JobNotFoundError("job not found")
        return job

    def submit(self, key: str, brief: str, fixture: str = "success") -> dict[str, Any]:
        validate_submission(key, brief, fixture)
        repo = self.repository
        with repo.transaction():
            existing = repo.find_request(key)
            if existing:
                validate_replay(existing, brief, fixture)
                return {"id": existing.id, "status": existing.status.value, "replayed": True}
            job_id = repo.create_job(key, brief, fixture)
            repo.append_audit(job_id, "submitted")
            return {"id": job_id, "status": JobStatus.QUEUED.value, "replayed": False}

    def run(self, job_id: int) -> dict[str, Any]:
        repo = self.repository
        # Only a bounded side-effect-free mock can execute here. Real providers
        # require a leased attempt and execution outside the transaction.
        with repo.transaction():
            job = self._job(job_id)
            if job.status == JobStatus.LEASED:
                raise ConflictError("job is owned by a worker lease")
            if job.status == JobStatus.CANCELED:
                raise ConflictError("job was canceled")
            action = run_action(job.status)
            state, attempts = job.status, job.attempts
            if action == "complete":
                state = JobStatus.COMPLETE
                repo.update_job(job_id, state, attempts)
                repo.append_audit(job_id, "completed")
            elif action == "generate":
                reason = repo.dispatch_block_reason(job_id)
                if reason is not None:
                    raise ConflictError(reason)
                if repo.has_unmet_dependencies(job_id):
                    raise ConflictError("task dependencies must complete before execution")
                attempts = start_attempt(job)
                repo.update_job(job_id, state, attempts)
                repo.append_audit(job_id, "attempt_started", str(attempts))
                try:
                    output = MockProvider().generate(job.brief, job.fixture, attempts)
                except RetryableError as error:
                    state = retry_status(attempts)
                    repo.update_job(job_id, state, attempts)
                    if state == JobStatus.QUEUED:
                        repo.schedule_retry(job_id, retry_delay_seconds(attempts))
                    event = "retry_exhausted" if state == JobStatus.FAILED else "retry_scheduled"
                    repo.append_audit(job_id, event, str(error))
                else:
                    artifact = Artifact.from_output(output)
                    repo.insert_artifact(job_id, artifact)
                    state = JobStatus.AWAITING_REVIEW
                    repo.update_job(job_id, state, attempts)
                    repo.append_audit(job_id, "artifact_created", artifact.sha256)
                    repo.append_audit(job_id, "awaiting_review")
            return {"id": job_id, "status": state.value, "attempts": attempts}

    def review(self, job_id: int, decision: str, sha256: str, note: str) -> dict[str, Any]:
        note = validate_review_note(note)
        repo = self.repository
        with repo.transaction():
            job = self._job(job_id)
            repo.validate_legacy_review(job_id)
            state = review_status(job, repo.find_artifact(job_id), sha256, decision)
            repo.update_job(job_id, state, job.attempts)
            repo.append_audit(job_id, state.value, note)
            return {"id": job_id, "status": state.value}

    def show(self, job_id: int) -> dict[str, Any]:
        repo = self.repository
        with repo.transaction(write=False):
            job = self._job(job_id)
            artifact = repo.find_artifact(job_id)
            return {**asdict(job), "status": job.status.value,
                    "artifact": artifact.view() if artifact else None,
                    "audit": [asdict(entry) for entry in repo.list_audit(job_id)]}
