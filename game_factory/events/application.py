"""Consistent, redacted project snapshots and ordered event pages."""
from datetime import datetime

from ..domain import JobNotFoundError
from ..orchestration.domain import readiness, validate_key
from .domain import SCHEMA_VERSION, CursorResetError, check_cursor, parse_cursor, validate_limit, safe_payload
from .ports import EventRepository


class EventService:
    def __init__(self, repo: EventRepository):
        self.repo = repo

    def _project(self, key: str) -> dict:
        project = self.repo.find_project(validate_key(key))
        if project is None:
            raise JobNotFoundError("project not found")
        return project

    def snapshot(self, key: str) -> dict:
        # Every component and the cursor come from one repeatable-read DB
        # snapshot. Time-derived retry readiness is computed against as_of.
        with self.repo.transaction(write=False):
            project = self._project(key)
            pid = project["id"]
            as_of = self.repo.database_now()
            window = self.repo.event_window(pid)
            raw = self.repo.list_tasks(pid)
            for row in raw:
                row["retry_waiting"] = (row["retry_not_before"] is not None and
                                        datetime.fromisoformat(row["retry_not_before"]) > as_of)
            tasks = readiness(raw, paused=project["paused"])
            artifacts = {a["job_id"]: a for a in self.repo.list_snapshot_artifacts(pid)}
            leases = {a["job_id"]: a for a in self.repo.list_snapshot_leases(pid)}
            safe_tasks = []
            for row in tasks:
                safe = {field: row[field] for field in (
                    "key", "agent", "job_id", "status", "attempts", "depends_on",
                    "unmet_dependencies", "retry_not_before", "retry_waiting", "ready")}
                artifact = artifacts.get(row["job_id"])
                safe["artifact_sha256"] = artifact["sha256"] if artifact else None
                safe["artifact_revision_id"] = artifact["revision_id"] if artifact else None
                safe["active_attempt"] = leases.get(row["job_id"])
                safe_tasks.append(safe)
            return {"schema_version": SCHEMA_VERSION, "project": {
                        "key": project["key"], "paused": project["paused"]},
                    "cursor": str(window["last_seq"]), "as_of": as_of.isoformat(),
                    # Keys/capabilities are validated identifiers, not raw role descriptions.
                    "agents": [{"key": a["key"], "capabilities": a["capabilities"]}
                               for a in self.repo.list_agents(pid)],
                    "tasks": safe_tasks}

    def page(self, key: str, after: str = "0", limit: int = 128) -> dict:
        cursor = parse_cursor(after)
        validate_limit(limit)
        with self.repo.transaction(write=False):
            project = self._project(key)
            window = self.repo.event_window(project["id"])
            last, floor = window["last_seq"], window["retained_through"]
            check_cursor(cursor, last, floor)
            rows = self.repo.list_project_events(project["id"], cursor, limit)
            # Detect a missing row even if retention metadata is inconsistent.
            expected = min(limit, last - cursor)
            if len(rows) != expected or any(row["seq"] != cursor + i + 1 for i, row in enumerate(rows)):
                raise CursorResetError("event sequence gap; fetch a fresh snapshot")
            events = [{**row, "seq": str(row["seq"]), "project": project["key"],
                       "payload": safe_payload(row["kind"], row["payload"])} for row in rows]
            next_cursor = cursor + len(events)
            return {"schema_version": SCHEMA_VERSION, "project": key,
                    "events": events, "cursor": str(next_cursor), "high_watermark": str(last),
                    "retained_through": str(floor), "has_more": next_cursor < last}
