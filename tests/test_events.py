"""Project event/outbox, cursor, snapshot and SSE acceptance gates."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

from game_factory.application import WorkflowService
from game_factory.domain import ValidationError
from game_factory.events.application import EventService
from game_factory.events.domain import (CursorResetError, check_cursor, event_frame,
                                        parse_cursor, reset_frame, safe_payload, validate_limit)
from game_factory.lifecycle.application import LifecycleService
from game_factory.orchestration.application import ProjectService
from game_factory.persistence import MigrationError, StorageError
from game_factory.workers.application import WorkerService
from test_workers import plan, send


class EventDomainTest(unittest.TestCase):
    def test_decimal_cursor_validation_and_bounds(self):
        for invalid in ("", "-1", "01", "1.0", " 0", "9223372036854775808", 1, "x"*20):
            with self.assertRaises(ValidationError):
                parse_cursor(invalid)
        self.assertEqual(parse_cursor("9223372036854775807"), 2**63-1)
        self.assertEqual(parse_cursor("0"), 0)
        for invalid in (0, 129, True):
            with self.assertRaises(ValidationError):
                validate_limit(invalid)
        check_cursor(5, 10, 5)
        check_cursor(10, 10, 5)
        for invalid in (4, 11):
            with self.assertRaises(CursorResetError):
                check_cursor(invalid, 10, 5)

    def test_sse_frame_and_payload_allowlist(self):
        frame = event_frame({"seq": "12", "payload": {"text":"a\nb"}})
        self.assertEqual(frame.splitlines()[:2], ["id: 12", "event: project_event"])
        self.assertEqual(json.loads(frame.splitlines()[2][6:])["payload"]["text"], "a\nb")
        self.assertNotIn("id:", reset_frame())
        self.assertEqual(safe_payload("task.state_changed", {"attempts":1, "note":"private"}), {"attempts":1})


@unittest.skipUnless(all(importlib.util.find_spec(n) for n in ("fastapi","httpx","pydantic")),
                     "install requirements-api.txt")
class EventTransportTest(unittest.IsolatedAsyncioTestCase):
    async def test_midstream_gap_reset_and_storage_error(self):
        from game_factory.api.event_stream import stream_pages
        first = {"events":[{"seq":"1"}],"cursor":"1","has_more":True}
        for error, reason in ((CursorResetError("gap"), "resnapshot_required"),
                              (StorageError("db"), "storage_unavailable")):
            def read(_):
                raise error
            frames = [frame async for frame in stream_pages(read, first, follow=True)]
            self.assertIn("id: 1", frames[1])
            self.assertIn("event: reset", frames[-1])
            self.assertIn(reason, frames[-1])
            self.assertNotIn("id:", frames[-1])

    async def test_sqlite_events_fail_without_creating_database(self):
        import httpx
        from game_factory.api.app import create_app
        with TemporaryDirectory() as directory:
            path = Path(directory) / "unused.sqlite3"
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(path)),
                                         base_url="http://127.0.0.1:8000") as client:
                for route in ("snapshot","events","events/stream?follow=false"):
                    response = await client.get("/api/v1/projects/demo/"+route)
                    self.assertEqual(response.status_code, 409)
                self.assertFalse(path.exists())


@unittest.skipUnless(os.environ.get("AGF_TEST_POSTGRES_DSN"),
                     "set AGF_TEST_POSTGRES_DSN to a disposable test database")
class EventPostgresTest(unittest.TestCase):
    def setUp(self):
        from game_factory.postgres_connection import connect_postgres
        from game_factory.postgres_migrations import migrate
        from game_factory.postgres_repository import open_postgres_repository
        dsn = os.environ["AGF_TEST_POSTGRES_DSN"]
        self.schema = "agf_test_" + uuid4().hex
        self.connect = partial(connect_postgres, dsn, self.schema)
        self.migrate = partial(migrate, dsn, schema=self.schema)
        self.repo = partial(open_postgres_repository, dsn, schema=self.schema)
        self.addCleanup(self.drop_schema)

    def drop_schema(self):
        from psycopg import sql
        with self.connect() as db:
            db.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(self.schema)))

    def setup_plan(self):
        self.migrate()
        raw = plan()
        raw["name"] = "PRIVATE-NAME"
        raw["agents"][0]["role"] = "PRIVATE-ROLE"
        raw["tasks"][0]["brief"] = "PRIVATE-BRIEF"
        with self.repo() as repo:
            return ProjectService(repo).apply(raw)

    def claim(self, repo, claim_key="one"):
        return WorkerService(repo).claim("lease-demo","dev","worker-a",claim_key)["lease"]

    def test_registration_safe_snapshot_and_project_isolation(self):
        project = self.setup_plan()
        with self.repo() as repo:
            events = EventService(repo)
            snap = events.snapshot("lease-demo")
            self.assertEqual(snap["cursor"], "5")
            self.assertEqual([t["key"] for t in snap["tasks"] if t["ready"]], ["first"])
            first = events.page("lease-demo", limit=2)
            self.assertTrue(first["has_more"])
            self.assertEqual(first["cursor"],"2")
            rest = events.page("lease-demo", first["cursor"])
            self.assertEqual([e["seq"] for e in first["events"]+rest["events"]], ["1","2","3","4","5"])
            self.assertFalse(rest["has_more"])
            self.assertNotIn("PRIVATE", json.dumps(snap))
            self.assertNotIn("PRIVATE", json.dumps(first)+json.dumps(rest))
            second = plan()
            second["key"] = "another"
            ProjectService(repo).apply(second)
            svc = WorkflowService(repo)
            standalone = svc.submit("standalone", "private")["id"]
            svc.run(standalone)
            self.assertEqual(events.snapshot("lease-demo")["cursor"], snap["cursor"])
            self.assertEqual(events.snapshot("another")["cursor"], "5")
            self.assertEqual(events.page("lease-demo",snap["cursor"])["events"], [])

    def test_all_mutation_events_and_idempotent_replay(self):
        self.setup_plan()
        with self.repo() as repo:
            es = EventService(repo)
            start = es.snapshot("lease-demo")["cursor"]
            lease = self.claim(repo)
            claimed = es.snapshot("lease-demo")
            self.assertEqual(claimed["tasks"][0]["active_attempt"]["attempt_id"], lease["attempt_id"])
            self.assertEqual(claimed["tasks"][0]["status"], "leased")
            self.assertTrue(self.claim(repo)["replayed"])
            self.assertEqual(es.snapshot("lease-demo")["cursor"], claimed["cursor"])
            WorkerService(repo).heartbeat(lease["attempt_id"],lease["worker"],lease["fence"])
            receipt = send(WorkerService(repo),lease)
            accepted = es.snapshot("lease-demo")
            self.assertEqual(accepted["tasks"][0]["artifact_sha256"],receipt["sha256"])
            self.assertIsNone(accepted["tasks"][0]["active_attempt"])
            self.assertTrue(send(WorkerService(repo),lease)["replayed"])
            self.assertEqual(es.snapshot("lease-demo")["cursor"], accepted["cursor"])
            svc = WorkflowService(repo)
            svc.review(lease["job_id"],"approve",receipt["sha256"],"PRIVATE-REVIEW-NOTE")
            svc.run(lease["job_id"])
            life = LifecycleService(repo)
            life.set_paused("lease-demo",True)
            paused = es.snapshot("lease-demo")
            self.assertTrue(paused["project"]["paused"])
            life.set_paused("lease-demo",True)
            self.assertEqual(es.snapshot("lease-demo")["cursor"],paused["cursor"])
            life.set_paused("lease-demo",False)
            second = paused["tasks"][1]["job_id"]
            life.cancel(second,"PRIVATE-CANCEL-NOTE")
            final = es.snapshot("lease-demo")
            page = es.page("lease-demo",start)
            kinds = {e["kind"] for e in page["events"]}
            states = {e["status"] for e in page["events"]}
            self.assertTrue({"attempt.claimed","attempt.renewed","attempt.closed","artifact.created",
                             "project.paused","project.resumed","task.state_changed"} <= kinds)
            self.assertTrue({"leased","awaiting_review","approved","complete","canceled"} <= states)
            self.assertEqual(page["cursor"],final["cursor"])
            self.assertNotIn("PRIVATE",json.dumps(page)+json.dumps(final))
            self.assertNotIn("worker-a",json.dumps(page)+json.dumps(final))
            self.assertEqual([t["status"] for t in final["tasks"]],["complete","canceled"])

    def test_state_and_outbox_rollback_without_cursor_gap(self):
        self.setup_plan()
        with self.repo() as repo:
            es = EventService(repo)
            before = es.snapshot("lease-demo")
            job = before["tasks"][0]["job_id"]
            with patch.object(repo,"append_audit",side_effect=RuntimeError("injected failure")):
                with self.assertRaises(RuntimeError):
                    self.claim(repo)
            after = es.snapshot("lease-demo")
            self.assertEqual(after["cursor"],before["cursor"])
            self.assertEqual(after["tasks"],before["tasks"])
            self.assertEqual(es.page("lease-demo",before["cursor"])["events"],[])
            lease = self.claim(repo)
            cursor = es.snapshot("lease-demo")["cursor"]
            with patch.object(repo,"close_attempt",side_effect=RuntimeError("injected failure")):
                with self.assertRaises(RuntimeError):
                    send(WorkerService(repo),lease)
            self.assertEqual(es.snapshot("lease-demo")["cursor"],cursor)
            self.assertIsNone(WorkflowService(repo).show(job)["artifact"])
            send(WorkerService(repo),lease)
            sequence = es.page("lease-demo",before["cursor"])["events"]
            self.assertEqual([int(e["seq"]) for e in sequence],
                             list(range(int(before["cursor"])+1,int(sequence[-1]["seq"])+1)))

    def test_repeatable_read_snapshot_matches_cursor_during_concurrent_writer(self):
        self.setup_plan()
        with self.repo() as reader:
            before = EventService(reader).snapshot("lease-demo")
            original = reader.event_window
            def interleave(pid):
                window = original(pid)
                with self.repo() as writer:
                    self.claim(writer)
                return window
            with patch.object(reader,"event_window",side_effect=interleave):
                during = EventService(reader).snapshot("lease-demo")
            self.assertEqual(during["cursor"],before["cursor"])
            self.assertEqual(during["tasks"],before["tasks"])
            after = EventService(reader).snapshot("lease-demo")
            self.assertEqual(after["tasks"][0]["status"],"leased")
            self.assertGreater(int(after["cursor"]),int(before["cursor"]))
            self.assertEqual(EventService(reader).page("lease-demo",during["cursor"])["cursor"], after["cursor"])

    def test_concurrent_event_writes_are_ordered_and_no_duplicate_sequences(self):
        self.setup_plan()
        barrier = Barrier(4)
        def pause(i):
            with self.repo() as repo:
                barrier.wait(timeout=10)
                return LifecycleService(repo).set_paused("lease-demo",bool(i%2))
        with ThreadPoolExecutor(max_workers=4) as pool:
            changes = list(pool.map(pause,range(4)))
        with self.repo() as repo:
            events = EventService(repo).page("lease-demo","5")["events"]
            self.assertEqual(len(events),sum(r["changed"] for r in changes))
            self.assertEqual([int(e["seq"]) for e in events],list(range(6,6+len(events))))

    def test_retention_gap_future_cursor_and_page_boundary(self):
        project = self.setup_plan()
        # Generate test-only events in a single disposable schema.
        with self.connect() as db, db.transaction():
            db.execute("""SELECT emit_project_event(%s,'project.baseline',NULL,NULL,NULL,NULL,NULL,'{}'::jsonb)
                          FROM generate_series(1,2050)""",(project["id"],))
        with self.repo() as repo:
            service = EventService(repo)
            snapshot = service.snapshot("lease-demo")
            self.assertEqual(snapshot["cursor"],"2055")
            with self.assertRaises(CursorResetError):
                service.page("lease-demo","0")
            with self.assertRaises(CursorResetError):
                service.page("lease-demo","2056")
            first = service.page("lease-demo","7",128)
            self.assertEqual(first["retained_through"],"7")
            self.assertEqual(first["events"][0]["seq"],"8")
            self.assertEqual(first["cursor"],"135")
            self.assertEqual(service.page("lease-demo","2055")["events"],[])
            self.assertEqual(service.page("lease-demo","2054")["events"][0]["seq"],"2055")
        with self.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) AS n FROM project_events").fetchone()["n"],2048)

    def test_unexpected_internal_gap_fails_closed(self):
        self.setup_plan()
        with self.connect() as db:
            db.execute("DELETE FROM project_events WHERE seq=3")
        with self.repo() as repo:
            with self.assertRaises(CursorResetError):
                EventService(repo).page("lease-demo","0")
            self.assertEqual(EventService(repo).snapshot("lease-demo")["cursor"],"5")

    def test_v4_migration_baseline_preserves_live_state_and_no_fabricated_events(self):
        from game_factory.postgres_migrations import load_migrations
        old = load_migrations()[:4]
        with patch("game_factory.postgres_migrations.load_migrations",return_value=old):
            self.assertEqual(self.migrate()["newly_applied"],[1,2,3,4])
        with patch("game_factory.postgres_repository.load_migrations",return_value=old):
            with self.repo() as repo:
                p = ProjectService(repo).apply(plan())
                svc = WorkflowService(repo)
                job = p["tasks"][0]["job_id"]
                svc.run(job)
                view = svc.show(job)
                # Simulate the v4 review implementation before the registry existed.
                with patch.object(repo,"validate_legacy_review"):
                    svc.review(job,"approve",view["artifact"]["sha256"],"PRIVATE-NOTE")
                svc.run(job)
                before = svc.show(job)
                claim = WorkerService(repo).claim("lease-demo","qa","worker-a","qa-one")["lease"]
        with self.assertRaises(MigrationError):
            with self.repo():
                pass
        self.assertEqual(self.migrate()["newly_applied"],[5,6])
        self.assertEqual(self.migrate()["newly_applied"],[])
        with self.repo() as repo:
            self.assertEqual(WorkflowService(repo).show(job),before)
            es = EventService(repo)
            snap = es.snapshot("lease-demo")
            self.assertEqual(snap["cursor"],"1")
            self.assertEqual(snap["tasks"][0]["status"],"complete")
            self.assertEqual(snap["tasks"][1]["active_attempt"]["attempt_id"],claim["attempt_id"])
            page = es.page("lease-demo")
            self.assertEqual([e["kind"] for e in page["events"]],["project.baseline"])
            self.assertNotIn("PRIVATE",json.dumps(snap)+json.dumps(page))

    def test_http_snapshot_poll_sse_header_reconnect_and_reset(self):
        import httpx
        from game_factory.api.app import create_app
        self.setup_plan()
        async def exercise():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(
                    app=create_app(Path("unused.sqlite3"), repository_factory=self.repo)),
                    base_url="http://127.0.0.1:8000/api/v1/projects/lease-demo") as client:
                snap = (await client.get("/snapshot")).json()
                self.assertEqual(snap["cursor"],"5")
                p1 = (await client.get("/events",params={"limit":2})).json()
                self.assertEqual(p1["cursor"],"2")
                response = await client.get("/events/stream",params={"after":"0","follow":"false","limit":2},
                                            headers={"Last-Event-ID":"2"})
                self.assertEqual(response.status_code,200,response.text)
                self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
                self.assertEqual(response.headers["cache-control"],"no-store")
                self.assertEqual([line[4:] for line in response.text.splitlines() if line.startswith("id: ")],["3","4"])
                next_response = await client.get("/events/stream",params={"after":"0","follow":"false"},
                                                 headers={"Last-Event-ID":"4"})
                self.assertEqual([line[4:] for line in next_response.text.splitlines() if line.startswith("id: ")],["5"])
                empty = await client.get("/events/stream",params={"after":"5","follow":"false"})
                self.assertNotIn("id:",empty.text)
                ahead = await client.get("/events",params={"after":"6"})
                self.assertEqual(ahead.status_code,409)
                self.assertEqual(ahead.json()["error"]["code"],"event_cursor_reset")
                invalid = await client.get("/events",params={"after":"-1"})
                self.assertEqual(invalid.status_code,422)
        asyncio.run(exercise())
