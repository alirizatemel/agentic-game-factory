"""Control operations on project-linked jobs, serialized with worker claims."""
from ..domain import ConflictError, JobNotFoundError, JobStatus
from ..orchestration.domain import validate_key
from ..workers.domain import validate_id
from ..workers.application import WorkerService
from ..workers.ports import WorkerRepository
from .domain import CANCELABLE, validate_cancel_note


class LifecycleService:
    def __init__(self, repo: WorkerRepository):
        self.repo = repo

    def _project(self, key):
        value = self.repo.find_project(validate_key(key))
        if value is None:
            raise JobNotFoundError("project not found")
        return value

    def set_paused(self, key: str, paused: bool) -> dict:
        with self.repo.transaction():
            project = self._project(key)
            changed = project["paused"] != paused
            if changed:
                self.repo.set_project_paused(project["id"], paused)
                self.repo.append_project_control(project["id"], "paused" if paused else "resumed")
            return {"project": key, "paused": paused, "changed": changed}

    def cancel(self, job_id: int, note: str) -> dict:
        validate_id(job_id)
        note = validate_cancel_note(note)
        repo = self.repo
        with repo.transaction():
            job = repo.find_job(job_id)
            if job is None:
                raise JobNotFoundError("job not found")
            if not repo.is_project_job(job_id):
                raise ConflictError("lifecycle controls require a project task")
            if job.status == JobStatus.CANCELED:
                return {"id": job_id, "status": "canceled", "changed": False}
            if job.status not in CANCELABLE:
                raise ConflictError("terminal job cannot be canceled")
            attempt = repo.active_attempt(job_id)
            if job.status == JobStatus.LEASED:
                if attempt is None or attempt["fence"] != job.attempts:
                    raise ConflictError("inconsistent active attempt")
                repo.close_attempt(attempt["id"], repo.database_now(), state="canceled")
            elif attempt is not None:
                raise ConflictError("inconsistent active attempt")
            repo.update_job(job_id, JobStatus.CANCELED, job.attempts)
            repo.append_audit(job_id, "canceled", note)
            return {"id": job_id, "status": "canceled", "changed": True}

    def reconcile(self, key: str) -> dict:
        with self.repo.transaction():
            project = self._project(key)
            counts = WorkerService(self.repo).reap(project["id"], None, self.repo.database_now())
            return {"project": key, **counts}
