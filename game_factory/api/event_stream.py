"""Bounded SSE adapter over the durable read-side event log."""
import asyncio
import time
from typing import Callable

from starlette.concurrency import run_in_threadpool

from ..domain import JobNotFoundError
from ..events.domain import CursorResetError, event_frame, reset_frame
from ..persistence import StorageError

POLL_SECONDS = 0.5
HEARTBEAT_SECONDS = 10.0
MAX_STREAM_SECONDS = 30.0


async def stream_pages(read_page: Callable[[str], dict], first: dict, *, follow: bool):
    """Every DB page is read in its own short-lived synchronous context.

    The first page was validated before HTTP headers. Cancellation/disconnect
    stops polling; no database transaction survives a yield or sleep.
    """
    started = last_heartbeat = time.monotonic()
    page = first
    yield ": connected\n\n"
    while True:
        for event in page["events"]:
            yield event_frame(event)
        cursor = page["cursor"]
        if not follow or time.monotonic() - started >= MAX_STREAM_SECONDS:
            return
        if not page["has_more"]:
            await asyncio.sleep(POLL_SECONDS)
        if time.monotonic() - started >= MAX_STREAM_SECONDS:
            return
        try:
            page = await run_in_threadpool(read_page, cursor)
        except (CursorResetError, JobNotFoundError):
            yield reset_frame()
            return
        except StorageError:
            yield reset_frame("storage_unavailable")
            return
        if not page["events"] and time.monotonic() - last_heartbeat >= HEARTBEAT_SECONDS:
            yield ": heartbeat\n\n"
            last_heartbeat = time.monotonic()
