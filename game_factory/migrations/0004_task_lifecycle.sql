-- Add project execution controls and task retry timestamps without changing
-- plan digests, existing artifacts, attempts, or accepted receipts.
ALTER TABLE projects ADD COLUMN paused BOOLEAN NOT NULL DEFAULT FALSE;
CREATE TABLE project_control_audit (
    seq BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(id),
    event TEXT NOT NULL CHECK (event IN ('paused','resumed')),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX project_control_audit_project_idx ON project_control_audit(project_id,seq);

ALTER TABLE jobs DROP CONSTRAINT jobs_status_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_status_check CHECK (status IN
    ('queued','leased','awaiting_review','approved','rejected','complete','failed','canceled'));
ALTER TABLE jobs ADD COLUMN retry_not_before TIMESTAMPTZ;
ALTER TABLE jobs ADD CONSTRAINT jobs_retry_queue_check CHECK (retry_not_before IS NULL OR status='queued');

ALTER TABLE worker_attempts ADD COLUMN timeout_seconds INTEGER NOT NULL DEFAULT 300
    CHECK (timeout_seconds BETWEEN 1 AND 3600);
ALTER TABLE worker_attempts ADD COLUMN deadline_at TIMESTAMPTZ;
-- Grandfather any existing lease horizon; do not shorten a previously
-- authorized lease or rewrite its receipt.
UPDATE worker_attempts SET deadline_at=GREATEST(expires_at, claimed_at+interval '300 seconds');
ALTER TABLE worker_attempts ALTER COLUMN deadline_at SET NOT NULL;
ALTER TABLE worker_attempts ADD CONSTRAINT worker_attempts_deadline_check CHECK (expires_at<=deadline_at);
ALTER TABLE worker_attempts DROP CONSTRAINT worker_attempts_state_check;
ALTER TABLE worker_attempts DROP CONSTRAINT worker_attempts_check1;
ALTER TABLE worker_attempts ADD CONSTRAINT worker_attempts_state_check
    CHECK (state IN ('active','expired','timed_out','canceled','accepted'));
ALTER TABLE worker_attempts ADD CONSTRAINT worker_attempts_receipt_check CHECK (
    (state='active' AND closed_at IS NULL AND outcome IS NULL AND result_sha256 IS NULL AND result_status IS NULL)
    OR (state IN ('expired','timed_out','canceled') AND closed_at IS NOT NULL
        AND outcome IS NULL AND result_sha256 IS NULL AND result_status IS NULL)
    OR (state='accepted' AND closed_at IS NOT NULL AND outcome IS NOT NULL AND result_status IS NOT NULL AND
        ((outcome='success' AND result_sha256 IS NOT NULL AND result_status='awaiting_review') OR
         (outcome='retryable_failure' AND result_sha256 IS NULL AND result_status IN ('queued','failed'))))
);
