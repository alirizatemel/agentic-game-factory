"""A no-network, SQLite-backed workflow with a durable human review gate."""

import argparse
import hashlib
import json
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    request_key TEXT NOT NULL UNIQUE,
    brief TEXT NOT NULL,
    fixture TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN
      ('queued','awaiting_review','approved','rejected','complete','failed')),
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS artifacts (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
    payload TEXT NOT NULL,
    sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
    seq INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    event TEXT NOT NULL,
    detail TEXT,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""
MAX_ATTEMPTS = 3


class WorkflowError(Exception):
    """A user-correctable workflow error."""


class RetryableError(Exception):
    """A bounded, expected provider failure."""


class MockProvider:
    """Deterministic, bounded, zero-cost fixture with no external tools."""

    def generate(self, brief, fixture, attempt):
        if fixture == "always-fail" or (fixture == "fail-first" and attempt == 1):
            raise RetryableError("controlled mock failure")
        return {
            "schema_version": 1,
            "kind": "scene_brief",
            "provider": "mock",
            "estimated_cost_usd": 0,
            "brief": brief,
            "review_checklist": [
                "The interaction is observable without an explanatory popup.",
                "The output can be independently reviewed before integration.",
            ],
        }


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        db.rollback()
        raise
    else:
        db.commit()


def audit(db, job_id, event, detail=None):
    db.execute(
        "INSERT INTO audit(job_id,event,detail) VALUES (?,?,?)",
        (job_id, event, detail),
    )


def find(db, job_id):
    job = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if job is None:
        raise WorkflowError("job not found")
    return job


def submit(db, args):
    if not args.key.strip() or not args.brief.strip():
        raise WorkflowError("key and brief must not be blank")
    if len(args.key) > 128 or len(args.brief) > 4096:
        raise WorkflowError("key/brief exceeds maximum length (128/4096)")
    with transaction(db):
        existing = db.execute(
            "SELECT * FROM jobs WHERE request_key=?", (args.key,)
        ).fetchone()
        if existing:
            if (existing["brief"], existing["fixture"]) != (args.brief, args.fixture):
                raise WorkflowError("request key already used with different inputs")
            return {"id": existing["id"], "status": existing["status"], "replayed": True}
        result = db.execute(
            "INSERT INTO jobs(request_key,brief,fixture,status) VALUES (?,?,?,'queued')",
            (args.key, args.brief, args.fixture),
        )
        job_id = result.lastrowid
        audit(db, job_id, "submitted")
        return {"id": job_id, "status": "queued", "replayed": False}


def set_status(db, job_id, status):
    db.execute("UPDATE jobs SET status=? WHERE id=?", (status, job_id))


def run(db, job_id):
    # The mock is bounded and side-effect-free. External providers must not
    # be called inside this writer transaction; they need a worker lease.
    with transaction(db):
        job = find(db, job_id)
        state = job["status"]
        attempts = job["attempts"]
        if state == "approved":
            set_status(db, job_id, "complete")
            audit(db, job_id, "completed")
            return {"id": job_id, "status": "complete", "attempts": attempts}
        if state != "queued":
            return {"id": job_id, "status": state, "attempts": attempts}
        attempts += 1
        db.execute("UPDATE jobs SET attempts=? WHERE id=?", (attempts, job_id))
        audit(db, job_id, "attempt_started", str(attempts))
        try:
            output = MockProvider().generate(job["brief"], job["fixture"], attempts)
        except RetryableError as error:
            state = "failed" if attempts >= MAX_ATTEMPTS else "queued"
            set_status(db, job_id, state)
            audit(db, job_id, "retry_exhausted" if state == "failed" else "retry_scheduled",
                  str(error))
        else:
            payload = json.dumps(output, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            db.execute(
                "INSERT INTO artifacts(job_id,payload,sha256) VALUES (?,?,?)",
                (job_id, payload, digest),
            )
            state = "awaiting_review"
            set_status(db, job_id, state)
            audit(db, job_id, "artifact_created", digest)
            audit(db, job_id, "awaiting_review")
        return {"id": job_id, "status": state, "attempts": attempts}


def review(db, args):
    note = args.note.strip()
    if not note or len(note) > 1024:
        raise WorkflowError("review requires a note of 1–1024 characters")
    with transaction(db):
        job = find(db, args.id)
        artifact = db.execute("SELECT sha256 FROM artifacts WHERE job_id=?", (args.id,)).fetchone()
        if job["status"] != "awaiting_review":
            raise WorkflowError("job is not awaiting review")
        if not artifact or args.sha256 != artifact["sha256"]:
            raise WorkflowError("review hash does not match the artifact")
        status = "approved" if args.decision == "approve" else "rejected"
        set_status(db, args.id, status)
        audit(db, args.id, status, note)
        return {"id": args.id, "status": status}


def show(db, job_id):
    # Take a consistent snapshot across the job, artifact and audit queries.
    db.execute("BEGIN")
    job = dict(find(db, job_id))
    artifact = db.execute(
        "SELECT payload,sha256 FROM artifacts WHERE job_id=?", (job_id,)
    ).fetchone()
    job["artifact"] = (
        {"payload": json.loads(artifact["payload"]), "sha256": artifact["sha256"]}
        if artifact else None
    )
    job["audit"] = [
        dict(row)
        for row in db.execute(
            "SELECT seq,event,detail,occurred_at FROM audit WHERE job_id=? ORDER BY seq",
            (job_id,),
        )
    ]
    return job


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=Path("factory.sqlite3"))
    sub = p.add_subparsers(dest="command", required=True)
    command = sub.add_parser("submit")
    command.add_argument("--key", required=True)
    command.add_argument("--brief", required=True)
    command.add_argument("--provider", choices=["mock"], default="mock")
    command.add_argument("--fixture", choices=["success", "fail-first", "always-fail"],
                         default="success")
    for name in ("run", "show", "review"):
        command = sub.add_parser(name)
        command.add_argument("id", type=int)
        if name == "review":
            command.add_argument("decision", choices=["approve", "reject"])
            command.add_argument("--sha256", required=True)
            command.add_argument("--note", required=True)
    return p


def main():
    args = parser().parse_args()
    try:
        with contextmanager_connection(args.db) as db:
            if args.command == "submit":
                result = submit(db, args)
            elif args.command == "run":
                result = run(db, args.id)
            elif args.command == "review":
                result = review(db, args)
            else:
                result = show(db, args.id)
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            return 1 if args.command == "run" and result["status"] == "failed" else 0
    except (WorkflowError, sqlite3.Error) as error:
        print(f"game-factory: {error}", file=sys.stderr)
        return 2


@contextmanager
def contextmanager_connection(path):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(SCHEMA)
        yield db
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
