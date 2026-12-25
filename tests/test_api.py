"""HTTP contract tests (optional dependencies from requirements-api.txt)."""
import importlib.util
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HAS_API = all(importlib.util.find_spec(name) is not None
              for name in ("fastapi", "httpx", "uvicorn", "pydantic"))


@unittest.skipUnless(HAS_API, "install requirements-api.txt to run HTTP tests")
class ApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import httpx
        from game_factory.api.app import create_app

        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "api.sqlite3"
        self.app = create_app(self.path)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                        base_url="http://127.0.0.1:8000")
        self.addAsyncCleanup(self.client.aclose)

    async def submit(self, key="hall", brief="Konağın giriş salonu", **kwargs):
        return await self.client.post("/api/v1/jobs", json={"key": key, "brief": brief, **kwargs})

    async def run_job(self, key):
        return await self.client.post(f"/api/v1/jobs/{key}/run", json={})

    async def show(self, key):
        response = await self.client.get(f"/api/v1/jobs/{key}")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def review(self, key, digest, decision="approve", note="OK"):
        return await self.client.post(f"/api/v1/jobs/{key}/review",
                                      json={"sha256": digest, "decision": decision, "note": note})

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.json()["error"]["code"], code)
        self.assertEqual(response.headers.get("cache-control"), "no-store")

    async def test_health_docs_openapi_do_not_create_database(self):
        health = await self.client.get("/health")
        self.assertEqual(health.json(), {"status": "ok", "mode": "mock", "api_version": "v1"})
        self.assertEqual(health.headers.get("cache-control"), "no-store")
        schema = (await self.client.get("/openapi.json")).json()
        self.assertEqual(set(schema["paths"]), {"/health", "/api/v1/jobs", "/api/v1/jobs/{job_id}",
                                                "/api/v1/jobs/{job_id}/run", "/api/v1/jobs/{job_id}/review",
                                                "/api/v1/workers/claim", "/api/v1/attempts/{attempt_id}/heartbeat",
                                                "/api/v1/attempts/{attempt_id}/result", "/api/v1/projects/{project}/pause",
                                                "/api/v1/projects/{project}/resume", "/api/v1/projects/{project}/reconcile",
                                                "/api/v1/jobs/{job_id}/artifacts", "/api/v1/jobs/{job_id}/artifacts/{revision_id}",
                                                "/api/v1/jobs/{job_id}/artifacts/{revision_id}/review", "/api/v1/jobs/{job_id}/artifacts/{revision_id}/revise",
                                                "/api/v1/jobs/{job_id}/cancel", "/api/v1/projects/{project}/snapshot",
                                                "/api/v1/projects/{project}/events", "/api/v1/projects/{project}/events/stream"})
        self.assertIn("201", schema["paths"]["/api/v1/jobs"]["post"]["responses"])
        contract = Path(__file__).resolve().parents[1] / "contracts" / "foundation-api-v1.openapi.json"
        self.assertEqual(schema, json.loads(contract.read_text(encoding="utf-8")))
        self.assertEqual((await self.client.get("/docs")).status_code, 200)
        self.assertFalse(self.path.exists())

    async def test_submit_replay_and_conflict(self):
        created = await self.submit()
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json(), {"id": 1, "status": "queued", "replayed": False})
        replay = await self.submit()
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json(), {"id": 1, "status": "queued", "replayed": True})
        self.assert_error(await self.submit(brief="Changed"), 409, "workflow_conflict")
        self.assertEqual([e["event"] for e in (await self.show(1))["audit"]], ["submitted"])

    async def test_end_to_end_http_and_restart_preserve_digest(self):
        from game_factory.api.app import create_app
        import httpx
        from game_factory.domain import Artifact

        key = (await self.submit()).json()["id"]
        self.assertEqual((await self.run_job(key)).json()["status"], "awaiting_review")
        before = await self.show(key)
        artifact = before["artifact"]
        self.assertEqual(artifact["sha256"], Artifact.from_output(artifact["payload"]).sha256)
        self.assertEqual(artifact["payload"]["estimated_cost_usd"], 0)
        self.assertEqual((await self.run_job(key)).json()["status"], "awaiting_review")
        self.assert_error(await self.review(key, "0"*64), 409, "workflow_conflict")
        self.assertEqual(await self.show(key), before)
        self.assertEqual((await self.review(key, artifact["sha256"])).json()["status"], "approved")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(self.path)),
                                     base_url="http://localhost:8000") as second:
            self.assertEqual((await second.post(f"/api/v1/jobs/{key}/run", json={})).json()["status"], "complete")
            result = (await second.get(f"/api/v1/jobs/{key}")).json()
        self.assertEqual(result["artifact"], artifact)
        self.assertEqual([e["event"] for e in result["audit"]],
                         ["submitted", "attempt_started", "artifact_created", "awaiting_review",
                          "approved", "completed"])

    async def test_reject_remains_terminal(self):
        key = (await self.submit()).json()["id"]
        await self.run_job(key)
        digest = (await self.show(key))["artifact"]["sha256"]
        self.assertEqual((await self.review(key, digest, "reject")).json()["status"], "rejected")
        self.assert_error(await self.review(key, digest), 409, "workflow_conflict")
        self.assertEqual((await self.run_job(key)).json()["status"], "rejected")

    async def test_retry_exhaustion_is_workflow_status_not_http_error(self):
        key = (await self.submit(fixture="always-fail")).json()["id"]
        for attempt, state in ((1, "queued"), (2, "queued"), (3, "failed"), (3, "failed")):
            response = await self.run_job(key)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"id": key, "attempts": attempt, "status": state})
        self.assertIsNone((await self.show(key))["artifact"])

    async def test_validation_fails_closed_and_never_echoes_input(self):
        bodies = [{"key": "x", "brief": "private-brief", "provider": "openai"},
                  {"key": "x", "brief": "private-brief", "unknown": "secret"},
                  {"key": 12, "brief": "private-brief"},
                  {"key": " ", "brief": "private-brief"},
                  {"key": "x", "brief": "x"*4097},
                  {"key": "x", "brief": "private-brief", "fixture": "external"}]
        for body in bodies:
            with self.subTest(body=list(body)):
                response = await self.client.post("/api/v1/jobs", json=body)
                self.assert_error(response, 422, "validation_failed")
                self.assertNotIn("private-brief", response.text)
                self.assertNotIn("secret", response.text)
        self.assertFalse(self.path.exists())
        malformed = await self.client.post("/api/v1/jobs", content=b"{",
                                           headers={"Content-Type": "application/json"})
        self.assert_error(malformed, 422, "validation_failed")
        self.assert_error(await self.client.get("/api/v1/jobs/0"), 422, "validation_failed")
        self.assert_error(await self.client.get("/api/v1/jobs/9223372036854775808"), 422, "validation_failed")

    async def test_missing_job_and_review_validation(self):
        self.assert_error(await self.client.get("/api/v1/jobs/99"), 404, "job_not_found")
        self.assert_error(await self.run_job(99), 404, "job_not_found")
        self.assert_error(await self.review(99, "0"*64), 404, "job_not_found")
        key = (await self.submit()).json()["id"]
        self.assert_error(await self.review(key, "0"*64), 409, "workflow_conflict")
        await self.run_job(key)
        digest = (await self.show(key))["artifact"]["sha256"]
        self.assert_error(await self.review(key, "bad"), 422, "validation_failed")
        self.assert_error(await self.review(key, digest, note=" "), 422, "validation_failed")
        self.assert_error(await self.review(key, digest, decision="other"), 422, "validation_failed")

    async def test_browser_guards_and_no_cors(self):
        response = await self.client.post("/api/v1/jobs", data={"key": "x", "brief": "x"})
        self.assert_error(response, 415, "json_required")
        cross = await self.client.post("/api/v1/jobs", json={"key": "x", "brief": "x"},
                                       headers={"Origin": "https://external.example"})
        self.assert_error(cross, 403, "cross_origin_denied")
        self.assertNotIn("access-control-allow-origin", cross.headers)
        preflight = await self.client.options("/api/v1/jobs",
                      headers={"Origin": "https://external.example", "Access-Control-Request-Method": "POST"})
        self.assertNotIn("access-control-allow-origin", preflight.headers)
        bad_host = await self.client.get("/health", headers={"Host": "external.example"})
        self.assertEqual(bad_host.status_code, 400)
        self.assertFalse(self.path.exists())
        local = await self.client.post("/api/v1/jobs", json={"key": "x", "brief": "x"},
                                       headers={"Origin": "http://127.0.0.1:8000"})
        self.assertEqual(local.status_code, 201, local.text)
        invalid_run = await self.client.post("/api/v1/jobs/1/run", json={"provider": "openai"})
        self.assert_error(invalid_run, 422, "validation_failed")
        self.assertEqual((await self.show(1))["attempts"], 0)

    async def test_storage_failure_does_not_leak_paths(self):
        with patch("game_factory.api.app.open_repository",
                   side_effect=sqlite3.OperationalError("sensitive path /private/file")):
            response = await self.submit()
        self.assert_error(response, 503, "storage_unavailable")
        self.assertNotIn("sensitive", response.text)

    async def test_cli_and_api_share_existing_database(self):
        from game_factory.application import WorkflowService
        from game_factory.sqlite_repository import open_repository
        with open_repository(self.path) as repository:
            service = WorkflowService(repository)
            key = service.submit("cli", "Existing job")["id"]
            service.run(key)
            before = service.show(key)
        self.assertEqual(await self.show(key), before)
        digest = before["artifact"]["sha256"]
        self.assertEqual((await self.review(key, digest)).json()["status"], "approved")
        with open_repository(self.path) as repository:
            self.assertEqual(WorkflowService(repository).run(key)["status"], "complete")
