"""Atomic local worker coordination. External work never holds a DB transaction."""
from datetime import timedelta

from ..domain import ConflictError, JobNotFoundError, JobStatus, ValidationError, retry_status, start_attempt
from ..lifecycle.domain import DEFAULT_TIMEOUT_SECONDS, retry_delay_seconds, validate_timeout
from ..orchestration.domain import validate_key, readiness
from .domain import mock_result, require_live, validate_duration, validate_id, validate_result
from .ports import WorkerRepository


class WorkerService:
    def __init__(self, repo: WorkerRepository):
        self.repo = repo

    def _job(self, id):
        job = self.repo.find_job(id)
        if job is None:
            raise JobNotFoundError("job not found")
        return job

    def _attempt(self, attempt_id, worker, fence):
        validate_id(attempt_id)
        validate_id(fence)
        validate_key(worker)
        attempt = self.repo.find_attempt(attempt_id)
        if attempt is None:
            raise JobNotFoundError("attempt not found")
        if attempt["worker_key"] != worker or attempt["fence"] != fence:
            raise ConflictError("worker or fencing token does not match attempt")
        return attempt

    @staticmethod
    def _lease(attempt, job, replayed):
        return {"attempt_id": attempt["id"], "job_id": job.id, "fence": attempt["fence"],
                "project": attempt["project"], "agent": attempt["agent"],
                "task": attempt["task"], "worker": attempt["worker_key"],
                "expires_at": attempt["expires_at"].isoformat(),
                "deadline_at": attempt["deadline_at"].isoformat(),
                "brief": job.brief, "fixture": job.fixture, "replayed": replayed}

    @staticmethod
    def _receipt(attempt, replayed):
        return {"attempt_id": attempt["id"], "job_id": attempt["job_id"],
                "fence": attempt["fence"], "status": attempt["result_status"],
                "outcome": attempt["outcome"], "sha256": attempt["result_sha256"],
                "replayed": replayed}

    def reap(self, project_id, agent, now):
        """Called within the shared write transaction, never a nested one."""
        counts = {"expired": 0, "timed_out": 0}
        for attempt in self.repo.expired_attempts(project_id, agent, now):
            job = self._job(attempt["job_id"])
            if job.status != JobStatus.LEASED or job.attempts != attempt["fence"]:
                raise ConflictError("inconsistent active attempt")
            status = retry_status(job.attempts)
            # Classify by the original limiting deadline, not sweep time.
            kind = "timed_out" if attempt["expires_at"] >= attempt["deadline_at"] else "expired"
            self.repo.close_attempt(attempt["id"], now, state=kind)
            counts[kind] += 1
            self.repo.update_job(job.id, status, job.attempts)
            if status == JobStatus.QUEUED:
                self.repo.schedule_retry(job.id, retry_delay_seconds(job.attempts))
            self.repo.append_audit(job.id, "attempt_timed_out" if kind == "timed_out" else "lease_expired", str(attempt["fence"]))
            self.repo.append_audit(job.id, "retry_exhausted" if status == JobStatus.FAILED
                                   else "retry_scheduled", kind)
        return counts

    def claim(self, project, agent, worker, claim_key, lease_seconds=60,
              timeout_seconds=DEFAULT_TIMEOUT_SECONDS):
        for key in (project, agent, worker, claim_key):
            validate_key(key)
        validate_duration(lease_seconds)
        validate_timeout(timeout_seconds)
        repo = self.repo
        with repo.transaction():
            now = repo.database_now()  # after acquiring the shared database lock
            previous = repo.find_claim(worker, claim_key)
            if previous is not None:
                if (previous["project"], previous["agent"], previous["lease_seconds"], previous["timeout_seconds"]) != (
                        project, agent, lease_seconds, timeout_seconds):
                    raise ConflictError("claim key already used with different inputs")
                job = self._job(previous["job_id"])
                require_live(previous, job, now)
                return {"lease": self._lease(previous, job, True)}
            record = repo.find_project(project)
            if record is None:
                raise JobNotFoundError("project not found")
            if agent not in {a["key"] for a in repo.list_agents(record["id"])}:
                raise ValidationError("agent not found in project")
            self.reap(record["id"], agent, now)
            tasks = readiness(repo.list_tasks(record["id"]), paused=record["paused"])
            ready = next((t for t in tasks if t["agent"] == agent and t["ready"]), None)
            if ready is None:
                return {"lease": None}
            job = self._job(ready["job_id"])
            fence = start_attempt(job)
            now = repo.database_now()
            deadline = now + timedelta(seconds=timeout_seconds)
            id = repo.create_attempt(job.id, fence, worker, claim_key, lease_seconds, now,
                                     min(deadline, now + timedelta(seconds=lease_seconds)),
                                     timeout_seconds, deadline)
            repo.update_job(job.id, JobStatus.LEASED, fence)
            repo.append_audit(job.id, "attempt_started", str(fence))
            repo.append_audit(job.id, "lease_claimed", str(fence))
            return {"lease": self._lease(repo.find_attempt(id), job, False)}

    def heartbeat(self, attempt_id, worker, fence):
        repo = self.repo
        with repo.transaction():
            attempt = self._attempt(attempt_id, worker, fence)
            job = self._job(attempt["job_id"])
            now = repo.database_now()
            require_live(attempt, job, now)
            # Repeated heartbeats extend from the server clock, never accumulate
            # duration on top of the old expiry.
            expires = min(attempt["deadline_at"], max(attempt["expires_at"],
                          now + timedelta(seconds=attempt["lease_seconds"])))
            repo.renew_attempt(attempt_id, expires)
            return self._lease(repo.find_attempt(attempt_id), job, False)

    def result(self, attempt_id, worker, fence, outcome, sha256):
        validate_result(outcome, sha256)
        repo = self.repo
        with repo.transaction():
            attempt = self._attempt(attempt_id, worker, fence)
            if attempt["state"] == "accepted":
                if (attempt["outcome"], attempt["result_sha256"]) != (outcome, sha256):
                    raise ConflictError("attempt already accepted a different result")
                # A duplicate is a receipt only: never touches newer job state.
                return self._receipt(attempt, True)
            job = self._job(attempt["job_id"])
            require_live(attempt, job, repo.database_now())
            # The only supported output is the bounded deterministic fixture.
            # Recompute it here to verify the worker's digest, not to run a real provider.
            expected, artifact = mock_result(job.brief, job.fixture, fence)
            if (expected, artifact.sha256 if artifact else None) != (outcome, sha256):
                raise ConflictError("result does not match the mock fixture")
            now = repo.database_now()
            require_live(attempt, job, now)
            if artifact is not None:
                status = JobStatus.AWAITING_REVIEW
                repo.insert_artifact(job.id, artifact)
                repo.append_audit(job.id, "artifact_created", artifact.sha256)
                repo.append_audit(job.id, "awaiting_review")
            else:
                status = retry_status(job.attempts)
                repo.append_audit(job.id, "retry_exhausted" if status == JobStatus.FAILED
                                  else "retry_scheduled", "controlled mock failure")
            repo.update_job(job.id, status, job.attempts)
            if status == JobStatus.QUEUED:
                repo.schedule_retry(job.id, retry_delay_seconds(job.attempts))
            repo.close_attempt(attempt_id, now, state="accepted", outcome=outcome,
                               digest=sha256, result_status=status.value)
            return self._receipt(repo.find_attempt(attempt_id), False)
