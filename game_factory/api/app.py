"""FastAPI adapter over Foundation use cases. Local prototype, no network providers."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI, Header, Path as ApiPath, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..application import WorkflowService
from ..artifacts.application import ArtifactService
from ..artifacts.ports import ArtifactRepository
from ..events.application import EventService
from ..events.domain import CursorResetError
from ..events.ports import EventRepository
from .event_stream import stream_pages
from ..workers.application import WorkerService
from ..lifecycle.application import LifecycleService
from ..workers.ports import WorkerRepository
from ..domain import ConflictError, JobNotFoundError, ValidationError, WorkflowError
from ..sqlite_repository import open_repository
from ..persistence import RepositoryFactory, StorageError
from .contracts import (ApiError, ErrorEnvelope, Health, InputIssue, JobResult,
                        JobView, ReviewJob, RunJob, RunResult, SubmitJob, SubmitResult,
                        ClaimWorker, HeartbeatWorker, ResultWorker, LeaseView, ClaimView, ResultReceipt,
                        ProjectControl, PauseView, CancelJob, CancelView, ReconcileView, WorkerKey,
                        ProjectSnapshot, EventPage, ArtifactHistory, ArtifactContent,
                        RevisionRequest, RevisionReceipt, ReviewReceipt)

JobId = Annotated[int, ApiPath(gt=0, le=2**63 - 1)]
ERRORS = {
    403: {"model": ErrorEnvelope, "description": "Cross-origin mutation denied"},
    404: {"model": ErrorEnvelope, "description": "Job not found"},
    409: {"model": ErrorEnvelope, "description": "Workflow conflict"},
    415: {"model": ErrorEnvelope, "description": "JSON required"},
    422: {"model": ErrorEnvelope, "description": "Validation failed"},
    503: {"model": ErrorEnvelope, "description": "Storage unavailable"},
}


def error_contracts(*statuses: int):
    return {status: ERRORS[status] for status in statuses}


def error_response(status: int, code: str, message: str,
                   issues: list[InputIssue] | None = None) -> JSONResponse:
    error = ErrorEnvelope(error=ApiError(code=code, message=message, issues=issues or []))
    return JSONResponse(status_code=status, content=error.model_dump(mode="json"),
                        headers={"Cache-Control": "no-store"})


def create_app(db_path: Path, *, repository_factory: RepositoryFactory | None = None) -> FastAPI:
    """Construct without creating a database; each synchronous use case owns
    and closes one connection in the same executing thread.
    """
    app = FastAPI(title="Agentic Game Factory — Foundation API", version="0.1.0",
                  description="Local development only. Mock jobs; no real AI or remote workers. "
                              "No authentication yet; never expose this prototype.",
                  debug=False, redoc_url=None)
    db_path = Path(db_path).resolve()

    def repository():
        return repository_factory() if repository_factory is not None else open_repository(db_path)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def local_mutation_guard(request: Request, call_next):
        # No CORS. Require same-origin (when a browser supplies Origin) and
        # explicit JSON so a cross-site simple form cannot trigger a mutation.
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("origin")
            if origin is not None:
                try:
                    parsed = urlsplit(origin)
                    same_origin = (parsed.scheme == request.url.scheme and
                                   parsed.netloc == request.url.netloc and
                                   not parsed.path and not parsed.query and not parsed.fragment)
                except ValueError:
                    same_origin = False
                if not same_origin:
                    return error_response(403, "cross_origin_denied", "Cross-origin mutations are disabled")
            media = request.headers.get("content-type", "").partition(";")[0].strip().lower()
            if media != "application/json":
                return error_response(415, "json_required", "Content-Type must be application/json")
        response = await call_next(request)
        if request.url.path.startswith("/api/") or request.url.path == "/health":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(WorkflowError)
    async def workflow_error(_request: Request, exc: WorkflowError):
        if isinstance(exc, JobNotFoundError):
            return error_response(404, "job_not_found", str(exc))
        if isinstance(exc, CursorResetError):
            return error_response(409, "event_cursor_reset", str(exc))
        if isinstance(exc, ConflictError):
            return error_response(409, "workflow_conflict", str(exc))
        if isinstance(exc, ValidationError):
            return error_response(422, "validation_failed", str(exc))
        return error_response(400, "workflow_error", str(exc))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, exc: RequestValidationError):
        # Do not echo submitted briefs/review notes or raw exception context.
        issues = [InputIssue(location=list(e["loc"]), type=e["type"]) for e in exc.errors()]
        return error_response(422, "validation_failed", "Request does not match the API contract", issues)

    @app.exception_handler(StorageError)
    @app.exception_handler(sqlite3.Error)
    async def storage_error(_request: Request, _exc: Exception):
        return error_response(503, "storage_unavailable", "Local storage is unavailable")

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        response = error_response(exc.status_code, "http_error", str(exc.detail))
        if exc.headers:
            response.headers.update(exc.headers)
        return response

    @app.get("/health", response_model=Health, tags=["health"])
    def health():
        # Liveness only: does not create/check the database.
        return Health()

    jobs = APIRouter(prefix="/api/v1/jobs", tags=["mock jobs"])

    @jobs.post("", response_model=SubmitResult, status_code=201,
               responses={200: {"model": SubmitResult, "description": "Idempotent replay"},
                          **error_contracts(403, 409, 415, 422, 503)})
    def submit_job(body: SubmitJob, response: Response):
        with repository() as repo:
            result = WorkflowService(repo).submit(body.key, body.brief, body.fixture)
        if result["replayed"]:
            response.status_code = 200
        return result

    @jobs.get("/{job_id}", response_model=JobView, responses=error_contracts(404, 422, 503))
    def show_job(job_id: JobId):
        with repository() as repo:
            return WorkflowService(repo).show(job_id)

    @jobs.post("/{job_id}/run", response_model=RunResult,
               responses=error_contracts(403, 404, 409, 415, 422, 503))
    def run_job(job_id: JobId, _body: RunJob):
        with repository() as repo:
            return WorkflowService(repo).run(job_id)

    @jobs.post("/{job_id}/review", response_model=JobResult,
               responses=error_contracts(403, 404, 409, 415, 422, 503))
    def review_job(job_id: JobId, body: ReviewJob):
        with repository() as repo:
            return WorkflowService(repo).review(job_id, body.decision, body.sha256, body.note)

    @contextmanager
    def workers():
        if repository_factory is None:
            raise ConflictError("worker leases require PostgreSQL")
        with repository() as repo:
            if not isinstance(repo, WorkerRepository):
                raise ConflictError("worker leases require PostgreSQL")
            yield repo

    worker_api = APIRouter(prefix="/api/v1", tags=["local mock workers"])
    worker_errors = error_contracts(403, 404, 409, 415, 422, 503)

    @worker_api.post("/workers/claim", response_model=ClaimView, responses=worker_errors)
    def claim_worker(body: ClaimWorker):
        with workers() as repo:
            return WorkerService(repo).claim(body.project, body.agent, body.worker, body.claim_key,
                                             body.lease_seconds, body.timeout_seconds)

    @worker_api.post("/attempts/{attempt_id}/heartbeat", response_model=LeaseView,
                     responses=worker_errors)
    def heartbeat_worker(attempt_id: JobId, body: HeartbeatWorker):
        with workers() as repo:
            return WorkerService(repo).heartbeat(attempt_id, body.worker, body.fence)

    @worker_api.post("/attempts/{attempt_id}/result", response_model=ResultReceipt,
                     responses=worker_errors)
    def result_worker(attempt_id: JobId, body: ResultWorker):
        with workers() as repo:
            return WorkerService(repo).result(attempt_id, body.worker, body.fence, body.outcome, body.sha256)

    @worker_api.post("/projects/{project}/pause", response_model=PauseView, responses=worker_errors)
    def pause_project(project: WorkerKey, _body: ProjectControl):
        with workers() as repo:
            return LifecycleService(repo).set_paused(project, True)

    @worker_api.post("/projects/{project}/resume", response_model=PauseView, responses=worker_errors)
    def resume_project(project: WorkerKey, _body: ProjectControl):
        with workers() as repo:
            return LifecycleService(repo).set_paused(project, False)

    @worker_api.post("/projects/{project}/reconcile", response_model=ReconcileView, responses=worker_errors)
    def reconcile_project(project: WorkerKey, _body: ProjectControl):
        with workers() as repo:
            return LifecycleService(repo).reconcile(project)

    @worker_api.post("/jobs/{job_id}/cancel", response_model=CancelView, responses=worker_errors)
    def cancel_job(job_id: JobId, body: CancelJob):
        with workers() as repo:
            return LifecycleService(repo).cancel(job_id, body.note)

    @contextmanager
    def event_reader():
        if repository_factory is None:
            raise ConflictError("project events require PostgreSQL")
        with repository() as repo:
            if not isinstance(repo, EventRepository):
                raise ConflictError("project events require PostgreSQL")
            yield EventService(repo)

    event_api = APIRouter(prefix="/api/v1/projects", tags=["project events"])
    read_errors = error_contracts(404, 409, 422, 503)
    CursorQuery = Annotated[str, Query(max_length=19)]
    PageLimit = Annotated[int, Query(ge=1, le=128)]

    @event_api.get("/{project}/snapshot", response_model=ProjectSnapshot, responses=read_errors)
    def read_snapshot(project: WorkerKey):
        with event_reader() as service:
            return service.snapshot(project)

    @event_api.get("/{project}/events", response_model=EventPage, responses=read_errors)
    def read_events(project: WorkerKey, after: CursorQuery = "0", limit: PageLimit = 128):
        with event_reader() as service:
            return service.page(project, after, limit)

    @event_api.get("/{project}/events/stream", response_class=StreamingResponse,
                   responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}},
                              **read_errors})
    async def stream_events(project: WorkerKey, after: CursorQuery = "0", limit: PageLimit = 128,
                            follow: bool = True,
                            last_event_id: Annotated[str | None, Header(alias="Last-Event-ID", max_length=19)] = None):
        # EventSource reconnect sends Last-Event-ID while retaining its URL.
        # The header takes precedence over the original URL cursor.
        start = last_event_id if last_event_id is not None else after

        def read_page(cursor):
            with event_reader() as service:
                return service.page(project, cursor, limit)

        first = await run_in_threadpool(read_page, start)
        return StreamingResponse(stream_pages(read_page, first, follow=follow),
                                 media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @contextmanager
    def artifacts():
        if repository_factory is None:
            raise ConflictError("artifact registry requires PostgreSQL")
        with repository() as repo:
            if not isinstance(repo, ArtifactRepository):
                raise ConflictError("artifact registry requires PostgreSQL")
            yield ArtifactService(repo)

    artifact_api = APIRouter(prefix="/api/v1/jobs", tags=["artifact registry"])

    @artifact_api.get("/{job_id}/artifacts", response_model=ArtifactHistory, responses=read_errors)
    def artifact_history(job_id: JobId):
        with artifacts() as service:
            return service.list(job_id)

    @artifact_api.get("/{job_id}/artifacts/{revision_id}", response_model=ArtifactContent, responses=read_errors)
    def artifact_content(job_id: JobId, revision_id: JobId):
        with artifacts() as service:
            return service.show(job_id, revision_id)

    @artifact_api.post("/{job_id}/artifacts/{revision_id}/review", response_model=ReviewReceipt, responses=worker_errors)
    def review_revision(job_id: JobId, revision_id: JobId, body: ReviewJob):
        with artifacts() as service:
            return service.review(job_id, revision_id, body.decision, body.sha256, body.note)

    @artifact_api.post("/{job_id}/artifacts/{revision_id}/revise", response_model=RevisionReceipt, responses=worker_errors)
    def request_revision(job_id: JobId, revision_id: JobId, body: RevisionRequest):
        with artifacts() as service:
            return service.revise(job_id, revision_id, body.sha256, body.note)

    app.include_router(artifact_api)
    app.include_router(jobs)
    app.include_router(worker_api)
    app.include_router(event_api)
    return app
