"""Cursor and event delivery rules, independent of database and HTTP."""
import json
import re

from ..domain import ConflictError, ValidationError

MAX_CURSOR = 2**63 - 1
MAX_PAGE = 128
SCHEMA_VERSION = 1


class CursorResetError(ConflictError):
    """Client must fetch a fresh snapshot before consuming more events."""


def parse_cursor(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0|[1-9][0-9]{0,18}", value):
        raise ValidationError("cursor must be a nonnegative decimal string")
    cursor = int(value)
    if cursor > MAX_CURSOR:
        raise ValidationError("cursor exceeds supported range")
    return cursor


def check_cursor(cursor: int, last: int, floor: int) -> None:
    if not floor <= cursor <= last:
        raise CursorResetError("cursor outside retained range; fetch a fresh snapshot")


def validate_limit(limit: int) -> int:
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValidationError("event page size must be 1–128")
    return limit


def event_frame(event: dict) -> str:
    # Fixed event name and numeric ID; JSON escapes newlines in data.
    return f"id: {event['seq']}\nevent: project_event\ndata: {json.dumps(event, ensure_ascii=True, separators=(',', ':'))}\n\n"


def reset_frame(reason: str = "resnapshot_required") -> str:
    return f"event: reset\ndata: {json.dumps({'reason': reason}, separators=(',', ':'))}\n\n"


# Defense in depth: even if an event writer later adds a new field, the
# read contract does not expose it until explicitly approved here.
SAFE_PAYLOAD_FIELDS = {
    "project.baseline": (),
    "project.created": ("paused",),
    "project.paused": ("paused",),
    "project.resumed": ("paused",),
    "agent.registered": (),
    "task.registered": ("attempts",),
    "task.state_changed": ("previous_status", "attempts", "retry_not_before"),
    "attempt.claimed": ("fence", "attempt_state", "expires_at", "deadline_at"),
    "attempt.renewed": ("fence", "attempt_state", "expires_at", "deadline_at"),
    "attempt.closed": ("fence", "attempt_state", "expires_at", "deadline_at"),
    "artifact.created": ("sha256", "revision_id", "revision_no"),
    "artifact.reviewed": ("sha256", "revision_id", "decision"),
    "artifact.revision_requested": ("sha256", "revision_id"),
}


def safe_payload(kind: str, payload: dict) -> dict:
    return {key: payload[key] for key in SAFE_PAYLOAD_FIELDS[kind] if key in payload}
