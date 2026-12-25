"""Deterministic lifecycle rules, independent of storage and transport."""
from ..domain import MAX_ATTEMPTS, JobStatus, ValidationError

DEFAULT_TIMEOUT_SECONDS = 300
MAX_TIMEOUT_SECONDS = 3600


def retry_delay_seconds(attempts: int) -> int:
    # The existing three-attempt budget is shared by manual and worker paths.
    # Attempts 1 and 2 wait 2 and 4 seconds. No fourth attempt.
    if type(attempts) is not int or not 1 <= attempts < MAX_ATTEMPTS:
        raise ValidationError("retry requires an available attempt")
    return 2 ** attempts


def validate_timeout(seconds: int) -> int:
    if type(seconds) is not int or not 1 <= seconds <= MAX_TIMEOUT_SECONDS:
        raise ValidationError("timeout must be 1–3600 seconds")
    return seconds


CANCELABLE = frozenset({JobStatus.QUEUED, JobStatus.LEASED,
                        JobStatus.AWAITING_REVIEW, JobStatus.APPROVED})


def validate_cancel_note(note: str) -> str:
    if not isinstance(note, str) or not note.strip() or len(note.strip()) > 1024 or "\x00" in note:
        raise ValidationError("cancellation requires a note of 1–1024 characters")
    try:
        note.encode("utf-8")
    except UnicodeError:
        raise ValidationError("invalid UTF-8 cancellation note") from None
    return note.strip()
