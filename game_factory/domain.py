"""Pure Foundation workflow rules. No transport, storage, or provider dependencies."""
from dataclasses import dataclass
from enum import StrEnum
import hashlib
import json
from typing import Any, Literal

MAX_ATTEMPTS = 3
FIXTURES = ("success", "fail-first", "always-fail")
RunAction = Literal["generate", "complete", "noop"]


class WorkflowError(Exception):
    """A user-correctable workflow error."""


class ValidationError(WorkflowError):
    """Invalid workflow input."""


class ConflictError(WorkflowError):
    """A request conflicts with the current job or artifact state."""


class JobNotFoundError(WorkflowError):
    """A requested job does not exist."""


class JobStatus(StrEnum):
    QUEUED = "queued"
    LEASED = "leased"
    AWAITING_REVIEW = "awaiting_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETE = "complete"
    FAILED = "failed"
    CANCELED = "canceled"


@dataclass(frozen=True, slots=True)
class Job:
    id: int
    request_key: str
    brief: str
    fixture: str
    status: JobStatus
    attempts: int = 0


@dataclass(frozen=True, slots=True)
class Artifact:
    """The exact persisted UTF-8 canonical JSON and its immutable digest."""
    payload: str
    sha256: str

    @classmethod
    def from_output(cls, output: dict[str, Any]) -> "Artifact":
        payload = json.dumps(output, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"))
        return cls(payload, hashlib.sha256(payload.encode("utf-8")).hexdigest())

    def view(self) -> dict[str, Any]:
        return {"payload": json.loads(self.payload), "sha256": self.sha256}


@dataclass(frozen=True, slots=True)
class AuditEntry:
    seq: int
    event: str
    detail: str | None
    occurred_at: str


def validate_submission(key: str, brief: str, fixture: str) -> None:
    if not key.strip() or not brief.strip():
        raise ValidationError("key and brief must not be blank")
    if len(key) > 128 or len(brief) > 4096:
        raise ValidationError("key/brief exceeds maximum length (128/4096)")
    if fixture not in FIXTURES:
        raise ValidationError("unsupported mock fixture")


def validate_replay(job: Job, brief: str, fixture: str) -> None:
    if (job.brief, job.fixture) != (brief, fixture):
        raise ConflictError("request key already used with different inputs")


def run_action(status: JobStatus) -> RunAction:
    if status == JobStatus.APPROVED:
        return "complete"
    if status == JobStatus.QUEUED:
        return "generate"
    return "noop"


def start_attempt(job: Job) -> int:
    if job.status != JobStatus.QUEUED or not 0 <= job.attempts < MAX_ATTEMPTS:
        raise ConflictError("job is not eligible for another attempt")
    return job.attempts + 1


def retry_status(attempts: int) -> JobStatus:
    return JobStatus.FAILED if attempts >= MAX_ATTEMPTS else JobStatus.QUEUED


def validate_review_note(note: str) -> str:
    note = note.strip()
    if not note or len(note) > 1024:
        raise ValidationError("review requires a note of 1–1024 characters")
    return note


def review_status(job: Job, artifact: Artifact | None, sha256: str,
                  decision: str) -> JobStatus:
    if job.status != JobStatus.AWAITING_REVIEW:
        raise ConflictError("job is not awaiting review")
    if artifact is None or sha256 != artifact.sha256:
        raise ConflictError("review hash does not match the artifact")
    if decision not in ("approve", "reject"):
        raise ValidationError("unsupported review decision")
    return JobStatus.APPROVED if decision == "approve" else JobStatus.REJECTED
