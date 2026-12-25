-- Transactional project-local event outbox. Historical operational state and
-- previous migration files remain intact. A baseline marker is not history.
CREATE TABLE project_event_streams (
    project_id BIGINT PRIMARY KEY REFERENCES projects(id),
    last_seq BIGINT NOT NULL DEFAULT 0 CHECK (last_seq >= 0),
    retained_through BIGINT NOT NULL DEFAULT 0 CHECK (retained_through >= 0 AND retained_through <= last_seq)
);

CREATE TABLE project_events (
    project_id BIGINT NOT NULL REFERENCES project_event_streams(project_id),
    seq BIGINT NOT NULL CHECK (seq > 0),
    schema_version INTEGER NOT NULL DEFAULT 1 CHECK (schema_version = 1),
    kind TEXT NOT NULL CHECK (kind IN
       ('project.baseline','project.created','project.paused','project.resumed',
        'agent.registered','task.registered','task.state_changed','attempt.claimed',
        'attempt.renewed','attempt.closed','artifact.created')),
    task_key TEXT,
    agent_key TEXT,
    job_id BIGINT,
    attempt_id BIGINT,
    status TEXT,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    payload JSONB NOT NULL CHECK (jsonb_typeof(payload)='object'),
    PRIMARY KEY (project_id, seq)
);

-- The per-project counter is updated transactionally (unlike sequences).
-- Concurrent writes serialize on this row, and rollback cannot leave a gap.
-- Keep the newest 2048 events/project; old audit tables remain intact.
CREATE FUNCTION emit_project_event(p_id BIGINT, p_kind TEXT, p_task TEXT,
    p_agent TEXT, p_job BIGINT, p_attempt BIGINT, p_status TEXT, p_payload JSONB)
RETURNS VOID LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE n BIGINT; floor_seq BIGINT;
BEGIN
    UPDATE project_event_streams
    SET last_seq=last_seq+1, retained_through=GREATEST(retained_through,last_seq+1-2048)
    WHERE project_id=p_id
    RETURNING last_seq,retained_through INTO STRICT n,floor_seq;
    INSERT INTO project_events(project_id,seq,kind,task_key,agent_key,job_id,attempt_id,status,payload)
    VALUES(p_id,n,p_kind,p_task,p_agent,p_job,p_attempt,p_status,p_payload);
    IF floor_seq > 0 THEN
        DELETE FROM project_events WHERE project_id=p_id AND seq<=floor_seq;
    END IF;
END;
$$;

-- Existing projects start at a single explicit baseline event. Do not
-- reconstruct past event timing from audit notes or invent transitions.
INSERT INTO project_event_streams(project_id) SELECT id FROM projects;
SELECT emit_project_event(id,'project.baseline',NULL,NULL,NULL,NULL,NULL,'{}'::jsonb)
FROM projects ORDER BY id;

CREATE FUNCTION project_event_trigger() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        INSERT INTO project_event_streams(project_id) VALUES(NEW.id);
        PERFORM emit_project_event(NEW.id,'project.created',NULL,NULL,NULL,NULL,NULL,
                                   jsonb_build_object('paused',NEW.paused));
    ELSIF NEW.paused IS DISTINCT FROM OLD.paused THEN
        PERFORM emit_project_event(NEW.id,
             CASE WHEN NEW.paused THEN 'project.paused' ELSE 'project.resumed' END,
             NULL,NULL,NULL,NULL,NULL,jsonb_build_object('paused',NEW.paused));
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER project_event_after_write AFTER INSERT OR UPDATE OF paused ON projects
FOR EACH ROW EXECUTE FUNCTION project_event_trigger();

CREATE FUNCTION agent_event_trigger() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
BEGIN
    PERFORM emit_project_event(NEW.project_id,'agent.registered',NULL,NEW.agent_key,
                               NULL,NULL,NULL,'{}'::jsonb);
    RETURN NEW;
END;
$$;
CREATE TRIGGER agent_event_after_insert AFTER INSERT ON agents
FOR EACH ROW EXECUTE FUNCTION agent_event_trigger();

CREATE FUNCTION task_event_trigger() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE j_status TEXT; j_attempts INTEGER;
BEGIN
    SELECT status,attempts INTO STRICT j_status,j_attempts FROM jobs WHERE id=NEW.job_id;
    PERFORM emit_project_event(NEW.project_id,'task.registered',NEW.task_key,NEW.agent_key,
                               NEW.job_id,NULL,j_status,jsonb_build_object('attempts',j_attempts));
    RETURN NEW;
END;
$$;
CREATE TRIGGER task_event_after_insert AFTER INSERT ON tasks
FOR EACH ROW EXECUTE FUNCTION task_event_trigger();

CREATE FUNCTION job_event_trigger() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE t tasks%ROWTYPE; a_id BIGINT;
BEGIN
    IF (NEW.status,NEW.attempts,NEW.retry_not_before) IS NOT DISTINCT FROM
       (OLD.status,OLD.attempts,OLD.retry_not_before) THEN
        RETURN NEW;
    END IF;
    SELECT * INTO t FROM tasks WHERE job_id=NEW.id;
    IF FOUND THEN
        SELECT id INTO a_id FROM worker_attempts WHERE job_id=NEW.id AND fence=NEW.attempts;
        PERFORM emit_project_event(t.project_id,'task.state_changed',t.task_key,t.agent_key,
            NEW.id,a_id,NEW.status,jsonb_build_object('previous_status',OLD.status,
                'attempts',NEW.attempts,'retry_not_before',NEW.retry_not_before));
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER job_event_after_update AFTER UPDATE OF status,attempts,retry_not_before ON jobs
FOR EACH ROW EXECUTE FUNCTION job_event_trigger();

CREATE FUNCTION attempt_event_trigger() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE t tasks%ROWTYPE; k TEXT;
BEGIN
    IF TG_OP='INSERT' THEN
        k='attempt.claimed';
    ELSIF NEW.state IS DISTINCT FROM OLD.state THEN
        k='attempt.closed';
    ELSIF NEW.expires_at IS DISTINCT FROM OLD.expires_at THEN
        k='attempt.renewed';
    ELSE
        RETURN NEW;
    END IF;
    SELECT * INTO STRICT t FROM tasks WHERE job_id=NEW.job_id;
    PERFORM emit_project_event(t.project_id,k,t.task_key,t.agent_key,NEW.job_id,NEW.id,NULL,
        jsonb_build_object('fence',NEW.fence,'attempt_state',NEW.state,
            'expires_at',NEW.expires_at,'deadline_at',NEW.deadline_at));
    RETURN NEW;
END;
$$;
CREATE TRIGGER attempt_event_after_write AFTER INSERT OR UPDATE OF state,expires_at ON worker_attempts
FOR EACH ROW EXECUTE FUNCTION attempt_event_trigger();

CREATE FUNCTION artifact_event_trigger() RETURNS TRIGGER
LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
DECLARE t tasks%ROWTYPE; a_id BIGINT;
BEGIN
    SELECT * INTO t FROM tasks WHERE job_id=NEW.job_id;
    IF FOUND THEN
        SELECT a.id INTO a_id FROM worker_attempts a JOIN jobs j ON j.id=a.job_id
          WHERE a.job_id=NEW.job_id AND a.fence=j.attempts;
        PERFORM emit_project_event(t.project_id,'artifact.created',t.task_key,t.agent_key,
           NEW.job_id,a_id,NULL,jsonb_build_object('sha256',NEW.sha256));
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER artifact_event_after_insert AFTER INSERT ON artifacts
FOR EACH ROW EXECUTE FUNCTION artifact_event_trigger();
