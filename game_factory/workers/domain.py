"""Pure validation and mock result contract for fenced worker attempts."""
from datetime import datetime
import re

from ..domain import Artifact, ConflictError, Job, JobStatus, ValidationError
from ..mock_provider import MockProvider, RetryableError

MAX_LEASE_SECONDS = 300
MAX_ID = 2**63 - 1


def validate_id(value: int) -> int:
    if type(value) is not int or not 1 <= value <= MAX_ID:
        raise ValidationError("invalid attempt identifier or fencing token")
    return value


def validate_duration(seconds: int) -> int:
    if type(seconds) is not int or not 1 <= seconds <= MAX_LEASE_SECONDS:
        raise ValidationError("lease must be 1–300 seconds")
    return seconds


def validate_result(outcome: str, sha256: str | None) -> None:
    if outcome == "success":
        if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ValidationError("success requires a lowercase SHA-256 digest")
    elif outcome != "retryable_failure" or sha256 is not None:
        raise ValidationError("retryable_failure requires a null digest")


def require_live(attempt: dict, job: Job, now: datetime) -> None:
    if (attempt["state"] != "active" or attempt["expires_at"] <= now or attempt["deadline_at"] <= now or
            job.status != JobStatus.LEASED or job.attempts != attempt["fence"]):
        raise ConflictError("lease is expired, closed or stale")


def mock_result(brief: str, fixture: str, fence: int) -> tuple[str, Artifact | None]:
    """Worker-side computation (no database, external tool or network)."""
    try:
        return "success", Artifact.from_output(MockProvider().generate(brief, fixture, fence))
    except RetryableError:
        return "retryable_failure", None
