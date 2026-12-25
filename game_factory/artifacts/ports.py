"""Immutable artifact registry persistence port (PostgreSQL only)."""
from typing import Protocol, runtime_checkable
from ..ports import WorkflowRepository


@runtime_checkable
class ArtifactRepository(WorkflowRepository, Protocol):
    def list_revisions(self, job_id: int) -> list[dict]: ...
    def get_revision(self, job_id: int, revision_id: int) -> dict | None: ...
    def request_revision(self, job_id: int, revision_id: int, note: str) -> None: ...
