-- Immutable content history. The v1 artifacts table remains the current
-- candidate projection, so existing CLI, job API and snapshot contracts work.
CREATE TABLE artifact_revisions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id BIGINT NOT NULL REFERENCES jobs(id),
    revision_no INTEGER NOT NULL CHECK (revision_no BETWEEN 1 AND 3),
    previous_id BIGINT,
    attempt_number INTEGER NOT NULL CHECK (attempt_number BETWEEN 1 AND 3),
    attempt_id BIGINT REFERENCES worker_attempts(id),
    source TEXT NOT NULL CHECK (source IN ('legacy','direct','worker')),
    payload TEXT NOT NULL,
    sha256 TEXT NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$' AND sha256=encode(pg_catalog.sha256(convert_to(payload,'UTF8')),'hex')),
    created_at TIMESTAMPTZ,
    UNIQUE (job_id,revision_no),
    UNIQUE (job_id,id),
    UNIQUE (job_id,attempt_number),
    UNIQUE (attempt_id),
    FOREIGN KEY (job_id,previous_id) REFERENCES artifact_revisions(job_id,id),
    CHECK ((revision_no=1 AND previous_id IS NULL) OR (revision_no>1 AND previous_id IS NOT NULL)),
    CHECK (source='legacy' OR (source='worker')=(attempt_id IS NOT NULL))
);

CREATE TABLE artifact_reviews (
    revision_id BIGINT PRIMARY KEY REFERENCES artifact_revisions(id),
    audit_seq BIGINT NOT NULL UNIQUE REFERENCES audit(seq),
    decision TEXT NOT NULL CHECK (decision IN ('approve','reject')),
    note TEXT NOT NULL,
    reviewed_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE artifact_revision_requests (
    revision_id BIGINT PRIMARY KEY REFERENCES artifact_reviews(revision_id),
    audit_seq BIGINT NOT NULL UNIQUE REFERENCES audit(seq),
    note TEXT NOT NULL,
    requested_at TIMESTAMPTZ NOT NULL
);

-- Recover exact bytes, attempt number, known worker identity link and audit
-- timestamps. Historical direct/worker origin is not guessed; no new events.
INSERT INTO artifact_revisions(job_id,revision_no,attempt_number,attempt_id,source,payload,sha256,created_at)
SELECT a.job_id,1,j.attempts,w.id,'legacy',a.payload,a.sha256,
    (SELECT min(occurred_at) FROM audit WHERE job_id=a.job_id AND event='artifact_created' AND detail=a.sha256)
FROM artifacts a JOIN jobs j ON j.id=a.job_id
LEFT JOIN worker_attempts w ON w.job_id=a.job_id AND w.fence=j.attempts
    AND w.state='accepted' AND w.outcome='success' AND w.result_sha256=a.sha256;

INSERT INTO artifact_reviews(revision_id,audit_seq,decision,note,reviewed_at)
SELECT r.id,e.seq,CASE e.event WHEN 'approved' THEN 'approve' ELSE 'reject' END,e.detail,e.occurred_at
FROM artifact_revisions r JOIN audit e ON e.job_id=r.job_id AND e.event IN ('approved','rejected');

ALTER TABLE artifacts ADD COLUMN revision_id BIGINT;
UPDATE artifacts a SET revision_id=r.id FROM artifact_revisions r WHERE r.job_id=a.job_id;
ALTER TABLE artifacts ALTER COLUMN revision_id SET NOT NULL;
ALTER TABLE artifacts ADD CONSTRAINT artifacts_revision_fk
    FOREIGN KEY(job_id,revision_id) REFERENCES artifact_revisions(job_id,id);

CREATE FUNCTION immutable_artifact_record() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
    RAISE EXCEPTION 'immutable artifact history';
END;
$$;
CREATE TRIGGER immutable_revisions BEFORE UPDATE OR DELETE ON artifact_revisions
FOR EACH ROW EXECUTE FUNCTION immutable_artifact_record();
CREATE TRIGGER immutable_reviews BEFORE UPDATE OR DELETE ON artifact_reviews
FOR EACH ROW EXECUTE FUNCTION immutable_artifact_record();
CREATE TRIGGER immutable_revision_requests BEFORE UPDATE OR DELETE ON artifact_revision_requests
FOR EACH ROW EXECUTE FUNCTION immutable_artifact_record();

CREATE FUNCTION register_artifact_revision() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE previous artifact_revisions%ROWTYPE; j jobs%ROWTYPE; worker_id BIGINT;
BEGIN
    SELECT * INTO STRICT j FROM jobs WHERE id=NEW.job_id;
    IF j.status NOT IN ('queued','leased') THEN
        RAISE EXCEPTION 'artifact generation requires a running attempt';
    END IF;
    SELECT * INTO previous FROM artifact_revisions WHERE job_id=NEW.job_id ORDER BY revision_no DESC LIMIT 1;
    IF previous.id IS NOT NULL AND NOT EXISTS
        (SELECT 1 FROM artifact_revision_requests WHERE revision_id=previous.id) THEN
        RAISE EXCEPTION 'revision requires an explicit request';
    END IF;
    IF j.status='leased' THEN
        SELECT id INTO STRICT worker_id FROM worker_attempts WHERE job_id=j.id AND fence=j.attempts AND state='active';
    END IF;
    INSERT INTO artifact_revisions(job_id,revision_no,previous_id,attempt_number,attempt_id,source,payload,sha256,created_at)
    VALUES(j.id,coalesce(previous.revision_no,0)+1,previous.id,j.attempts,worker_id,
        CASE WHEN worker_id IS NULL THEN 'direct' ELSE 'worker' END,NEW.payload,NEW.sha256,clock_timestamp())
    RETURNING id INTO NEW.revision_id;
    RETURN NEW;
END;
$$;
CREATE TRIGGER artifact_registry_insert BEFORE INSERT ON artifacts
FOR EACH ROW EXECUTE FUNCTION register_artifact_revision();

CREATE FUNCTION guard_artifact_projection() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
    IF TG_OP='DELETE' AND EXISTS (SELECT 1 FROM artifact_revision_requests WHERE revision_id=OLD.revision_id) THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'current artifact cannot be altered without a revision request';
END;
$$;
CREATE TRIGGER guard_artifacts BEFORE UPDATE OR DELETE ON artifacts
FOR EACH ROW EXECUTE FUNCTION guard_artifact_projection();

ALTER TABLE project_events DROP CONSTRAINT project_events_kind_check;
ALTER TABLE project_events ADD CONSTRAINT project_events_kind_check CHECK (kind IN
    ('project.baseline','project.created','project.paused','project.resumed',
     'agent.registered','task.registered','task.state_changed','attempt.claimed',
     'attempt.renewed','attempt.closed','artifact.created','artifact.reviewed','artifact.revision_requested'));

CREATE OR REPLACE FUNCTION artifact_event_trigger() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE t tasks%ROWTYPE; r artifact_revisions%ROWTYPE;
BEGIN
    SELECT * INTO t FROM tasks WHERE job_id=NEW.job_id;
    IF FOUND THEN
        SELECT * INTO STRICT r FROM artifact_revisions WHERE id=NEW.revision_id;
        PERFORM emit_project_event(t.project_id,'artifact.created',t.task_key,t.agent_key,
            NEW.job_id,r.attempt_id,NULL,jsonb_build_object('sha256',NEW.sha256,
                'revision_id',r.id,'revision_no',r.revision_no));
    END IF;
    RETURN NEW;
END;
$$;

-- Existing review endpoint records its decision in the same transaction.
-- The receipt binds that exact audit entry to its current immutable revision.
CREATE FUNCTION register_artifact_review() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE r artifact_revisions%ROWTYPE; t tasks%ROWTYPE; d TEXT;
BEGIN
    IF NEW.event NOT IN ('approved','rejected') THEN RETURN NEW; END IF;
    SELECT ar.* INTO STRICT r FROM artifacts a JOIN artifact_revisions ar ON ar.id=a.revision_id
        WHERE a.job_id=NEW.job_id;
    d=CASE NEW.event WHEN 'approved' THEN 'approve' ELSE 'reject' END;
    INSERT INTO artifact_reviews(revision_id,audit_seq,decision,note,reviewed_at) VALUES(r.id,NEW.seq,d,NEW.detail,NEW.occurred_at);
    SELECT * INTO t FROM tasks WHERE job_id=NEW.job_id;
    IF FOUND THEN
        PERFORM emit_project_event(t.project_id,'artifact.reviewed',t.task_key,t.agent_key,
            r.job_id,r.attempt_id,NEW.event,jsonb_build_object('revision_id',r.id,'sha256',r.sha256,'decision',d));
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER review_registry_after_audit AFTER INSERT ON audit
FOR EACH ROW EXECUTE FUNCTION register_artifact_review();

CREATE FUNCTION revision_request_event() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE r artifact_revisions%ROWTYPE; t tasks%ROWTYPE;
BEGIN
    SELECT * INTO STRICT r FROM artifact_revisions WHERE id=NEW.revision_id;
    SELECT * INTO t FROM tasks WHERE job_id=r.job_id;
    IF FOUND THEN
        PERFORM emit_project_event(t.project_id,'artifact.revision_requested',t.task_key,t.agent_key,
           r.job_id,r.attempt_id,NULL,jsonb_build_object('revision_id',r.id,'sha256',r.sha256));
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER revision_request_after_insert AFTER INSERT ON artifact_revision_requests
FOR EACH ROW EXECUTE FUNCTION revision_request_event();
