-- Preserve v1/v2 jobs and review history. Lease state is authoritative in jobs;
-- attempt rows record immutable identities and terminal receipts.
ALTER TABLE jobs DROP CONSTRAINT jobs_status_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_status_check CHECK (status IN
    ('queued','leased','awaiting_review','approved','rejected','complete','failed'));

CREATE TABLE worker_attempts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id BIGINT NOT NULL REFERENCES tasks(job_id),
    fence BIGINT NOT NULL CHECK (fence BETWEEN 1 AND 3),
    worker_key TEXT NOT NULL,
    claim_key TEXT NOT NULL,
    lease_seconds INTEGER NOT NULL CHECK (lease_seconds BETWEEN 1 AND 300),
    claimed_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('active','expired','accepted')),
    outcome TEXT CHECK (outcome IN ('success','retryable_failure')),
    result_sha256 TEXT CHECK (result_sha256 ~ '^[0-9a-f]{64}$'),
    result_status TEXT CHECK (result_status IN ('awaiting_review','queued','failed')),
    closed_at TIMESTAMPTZ,
    UNIQUE (worker_key, claim_key),
    UNIQUE (job_id, fence),
    CHECK (expires_at > claimed_at),
    CHECK (
        (state = 'active' AND closed_at IS NULL AND outcome IS NULL AND result_sha256 IS NULL AND result_status IS NULL)
        OR (state = 'expired' AND closed_at IS NOT NULL AND outcome IS NULL AND result_sha256 IS NULL AND result_status IS NULL)
        OR (state = 'accepted' AND closed_at IS NOT NULL AND outcome IS NOT NULL AND result_status IS NOT NULL AND
            ((outcome = 'success' AND result_sha256 IS NOT NULL AND result_status = 'awaiting_review') OR
             (outcome = 'retryable_failure' AND result_sha256 IS NULL AND result_status IN ('queued','failed'))))
    )
);
CREATE UNIQUE INDEX worker_attempts_active_job_idx ON worker_attempts(job_id) WHERE state = 'active';
CREATE INDEX worker_attempts_expiry_idx ON worker_attempts(expires_at) WHERE state = 'active';
