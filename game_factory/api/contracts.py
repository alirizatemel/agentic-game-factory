"""Version 1 contracts for the local Foundation HTTP prototype.

These contracts describe Foundation jobs and local mock worker coordination.
"""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..domain import JobStatus

Fixture = Literal["success", "fail-first", "always-fail"]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
PositiveId = Annotated[int, Field(gt=0, le=2**63 - 1)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SubmitJob(RequestModel):
    key: Annotated[str, Field(min_length=1, max_length=128)]
    brief: Annotated[str, Field(min_length=1, max_length=4096)]
    fixture: Fixture = "success"
    provider: Literal["mock"] = "mock"

    @field_validator("key", "brief")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value


class RunJob(RequestModel):
    """Explicit empty JSON command; no provider parameters accepted."""


class ReviewJob(RequestModel):
    decision: Literal["approve", "reject"]
    sha256: Digest
    note: Annotated[str, Field(min_length=1, max_length=1024)]

    @field_validator("note")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    mode: Literal["mock"] = "mock"
    api_version: Literal["v1"] = "v1"


class JobResult(BaseModel):
    id: PositiveId
    status: JobStatus


class SubmitResult(JobResult):
    replayed: bool


class RunResult(JobResult):
    attempts: Annotated[int, Field(ge=0)]


class SceneBriefPayload(BaseModel):
    schema_version: Literal[1]
    kind: Literal["scene_brief"]
    provider: Literal["mock"]
    estimated_cost_usd: Literal[0]
    brief: str
    review_checklist: list[str]


class ArtifactView(BaseModel):
    payload: SceneBriefPayload
    sha256: Digest


class AuditView(BaseModel):
    seq: PositiveId
    event: str
    detail: str | None
    # Existing SQLite UTC timestamp format, kept to preserve CLI/API parity.
    occurred_at: str


class JobView(RunResult):
    request_key: str
    brief: str
    fixture: Fixture
    artifact: ArtifactView | None
    audit: list[AuditView]


class InputIssue(BaseModel):
    location: list[str | int]
    type: str


class ApiError(BaseModel):
    code: str
    message: str
    issues: list[InputIssue] = Field(default_factory=list)


class ErrorEnvelope(BaseModel):
    error: ApiError


WorkerKey = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]


class ClaimWorker(RequestModel):
    project: WorkerKey
    agent: WorkerKey
    worker: WorkerKey
    claim_key: WorkerKey
    lease_seconds: Annotated[int, Field(ge=1, le=300)] = 60
    timeout_seconds: Annotated[int, Field(ge=1, le=3600)] = 300


class HeartbeatWorker(RequestModel):
    worker: WorkerKey
    fence: PositiveId


class ResultWorker(HeartbeatWorker):
    outcome: Literal["success", "retryable_failure"]
    sha256: Digest | None = None


class LeaseView(BaseModel):
    attempt_id: PositiveId
    job_id: PositiveId
    fence: PositiveId
    project: str
    agent: str
    task: str
    worker: str
    expires_at: str
    deadline_at: str
    brief: str
    fixture: Fixture
    replayed: bool


class ClaimView(BaseModel):
    lease: LeaseView | None


class ResultReceipt(BaseModel):
    attempt_id: PositiveId
    job_id: PositiveId
    fence: PositiveId
    status: Literal["awaiting_review", "queued", "failed"]
    outcome: Literal["success", "retryable_failure"]
    sha256: Digest | None
    replayed: bool

    
class ProjectControl(RequestModel):
    """Explicit empty JSON command."""


class PauseView(BaseModel):
    project: str
    paused: bool
    changed: bool


class CancelJob(RequestModel):
    note: Annotated[str, Field(min_length=1, max_length=1024)]


class CancelView(BaseModel):
    id: PositiveId
    status: Literal["canceled"]
    changed: bool


class ReconcileView(BaseModel):
    project: str
    expired: Annotated[int, Field(ge=0)]
    timed_out: Annotated[int, Field(ge=0)]


EventCursor = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,18})$")]


class SnapshotProject(BaseModel):
    key: str
    paused: bool


class SnapshotAgent(BaseModel):
    key: str
    capabilities: list[str]


class SnapshotAttempt(BaseModel):
    job_id: PositiveId
    attempt_id: PositiveId
    fence: PositiveId
    expires_at: str
    deadline_at: str


class SnapshotTask(BaseModel):
    key: str
    agent: str
    job_id: PositiveId
    status: JobStatus
    attempts: Annotated[int, Field(ge=0)]
    depends_on: list[str]
    unmet_dependencies: list[str]
    retry_not_before: str | None
    retry_waiting: bool
    ready: bool
    artifact_sha256: Digest | None
    artifact_revision_id: PositiveId | None
    active_attempt: SnapshotAttempt | None


class ProjectSnapshot(BaseModel):
    schema_version: Literal[1]
    project: SnapshotProject
    cursor: EventCursor
    as_of: str
    agents: list[SnapshotAgent]
    tasks: list[SnapshotTask]


class ProjectEvent(BaseModel):
    schema_version: Literal[1]
    seq: EventCursor
    project: str
    kind: Literal["project.baseline", "project.created", "project.paused", "project.resumed",
                  "agent.registered", "task.registered", "task.state_changed", "attempt.claimed",
                  "attempt.renewed", "attempt.closed", "artifact.created", "artifact.reviewed",
                  "artifact.revision_requested"]
    task_key: str | None
    agent_key: str | None
    job_id: PositiveId | None
    attempt_id: PositiveId | None
    status: JobStatus | None
    occurred_at: str
    payload: dict[str, str | int | bool | None]


class EventPage(BaseModel):
    schema_version: Literal[1]
    project: str
    events: list[ProjectEvent]
    cursor: EventCursor
    high_watermark: EventCursor
    retained_through: EventCursor
    has_more: bool


class RevisionRequest(RequestModel):
    sha256: Digest
    note: Annotated[str, Field(min_length=1, max_length=1024)]


class ArtifactRevision(BaseModel):
    id: PositiveId
    job_id: PositiveId
    revision_no: Annotated[int, Field(ge=1, le=3)]
    previous_id: PositiveId | None
    attempt_number: Annotated[int, Field(ge=1, le=3)]
    attempt_id: PositiveId | None
    source: Literal["legacy", "direct", "worker"]
    sha256: Digest
    byte_length: Annotated[int, Field(ge=0)]
    created_at: str | None
    current: bool
    decision: Literal["approve", "reject"] | None
    reviewed_at: str | None
    revision_requested_at: str | None


class ArtifactHistory(BaseModel):
    job_id: PositiveId
    status: JobStatus
    revisions: list[ArtifactRevision]


class ArtifactContent(ArtifactRevision):
    media_type: Literal["application/json"]
    content: str


class RevisionReceipt(BaseModel):
    revision_id: PositiveId
    sha256: Digest
    replayed: bool


class ReviewReceipt(RevisionReceipt):
    decision: Literal["approve", "reject"]
