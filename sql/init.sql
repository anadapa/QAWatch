CREATE TABLE IF NOT EXISTS projects (
    id BIGINT PRIMARY KEY,
    name VARCHAR(255),
    path_with_namespace VARCHAR(512) NOT NULL UNIQUE,
    web_url VARCHAR(1024),
    default_branch VARCHAR(255),
    visibility VARCHAR(50),
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS schedules (
    id BIGINT PRIMARY KEY,
    gitlab_schedule_id BIGINT UNIQUE,
    schedule_name VARCHAR(512),
    project_id BIGINT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    description VARCHAR(512),
    ref VARCHAR(255),
    branch VARCHAR(255),
    cron VARCHAR(255),
    cron_timezone VARCHAR(128),
    active BOOLEAN NOT NULL DEFAULT false,
    next_run_at TIMESTAMPTZ,
    owner_username VARCHAR(255),
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS pipelines (
    id BIGINT PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    iid INTEGER,
    sha VARCHAR(64),
    ref VARCHAR(255),
    source VARCHAR(64),
    status VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ,
    updated_at_gitlab TIMESTAMPTZ,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    duration DOUBLE PRECISION,
    coverage DOUBLE PRECISION,
    web_url VARCHAR(1024),
    user_username VARCHAR(255),
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS schedule_executions (
    id BIGSERIAL PRIMARY KEY,
    schedule_id BIGINT NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
    schedule_name VARCHAR(512),
    pipeline_id BIGINT NOT NULL UNIQUE REFERENCES pipelines(id) ON DELETE CASCADE,
    execution_date TIMESTAMPTZ,
    status VARCHAR(64) NOT NULL,
    duration DOUBLE PRECISION,
    commit_sha VARCHAR(64),
    branch VARCHAR(255),
    pass_count INTEGER NOT NULL DEFAULT 0,
    fail_count INTEGER NOT NULL DEFAULT 0,
    skip_count INTEGER NOT NULL DEFAULT 0,
    passed_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    skipped_count INTEGER NOT NULL DEFAULT 0,
    total_tests INTEGER NOT NULL DEFAULT 0,
    report_hash VARCHAR(64),
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS test_results (
    id BIGSERIAL PRIMARY KEY,
    execution_id BIGINT NOT NULL REFERENCES schedule_executions(id) ON DELETE CASCADE,
    test_name VARCHAR(512) NOT NULL,
    status VARCHAR(64) NOT NULL,
    failed_step TEXT,
    error_message TEXT,
    duration DOUBLE PRECISION,
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS jobs (
    id BIGINT PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    pipeline_id BIGINT NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
    name VARCHAR(512),
    stage VARCHAR(255) NOT NULL,
    status VARCHAR(64) NOT NULL,
    ref VARCHAR(255),
    branch VARCHAR(255),
    allow_failure BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    duration DOUBLE PRECISION,
    queued_duration DOUBLE PRECISION,
    coverage DOUBLE PRECISION,
    web_url VARCHAR(1024),
    runner_description VARCHAR(512),
    user_username VARCHAR(255),
    trace_summary TEXT,
    failure_reason VARCHAR(1024),
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS stages (
    id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    pipeline_id BIGINT NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    status VARCHAR(64) NOT NULL,
    duration DOUBLE PRECISION,
    job_count INTEGER NOT NULL DEFAULT 0,
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_stage_project_pipeline_name UNIQUE (project_id, pipeline_id, name)
);

CREATE TABLE IF NOT EXISTS metrics (
    id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    pipeline_id BIGINT NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
    job_id BIGINT REFERENCES jobs(id) ON DELETE CASCADE,
    scope_key VARCHAR(255) NOT NULL,
    name VARCHAR(255) NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    unit VARCHAR(64),
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_metric_scope_name UNIQUE (project_id, pipeline_id, scope_key, name)
);

CREATE TABLE IF NOT EXISTS artifacts (
    id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    pipeline_id BIGINT NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
    job_id BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    file_type VARCHAR(255),
    filename VARCHAR(512),
    size BIGINT,
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_artifact_job_file_type UNIQUE (job_id, filename, file_type)
);

CREATE TABLE IF NOT EXISTS failures (
    id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    pipeline_id BIGINT NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
    job_id BIGINT NOT NULL UNIQUE REFERENCES jobs(id) ON DELETE CASCADE,
    failure_reason VARCHAR(1024),
    log_summary TEXT,
    occurred_at TIMESTAMPTZ,
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS executions (
    id BIGSERIAL PRIMARY KEY,
    status VARCHAR(64) NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    projects_count INTEGER NOT NULL DEFAULT 0,
    pipelines_count INTEGER NOT NULL DEFAULT 0,
    jobs_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_pipelines_project_status_created ON pipelines(project_id, status, created_at);
CREATE INDEX IF NOT EXISTS ix_jobs_project_stage_status ON jobs(project_id, stage, status);
CREATE INDEX IF NOT EXISTS ix_schedules_project_ref ON schedules(project_id, ref);
CREATE INDEX IF NOT EXISTS ix_failures_reason_time ON failures(failure_reason, occurred_at);
CREATE INDEX IF NOT EXISTS ix_schedules_schedule_name ON schedules(schedule_name);
CREATE INDEX IF NOT EXISTS ix_schedule_executions_schedule_date ON schedule_executions(schedule_id, execution_date);
CREATE INDEX IF NOT EXISTS ix_schedule_executions_name_date ON schedule_executions(schedule_name, execution_date);
CREATE INDEX IF NOT EXISTS ix_test_results_execution_status ON test_results(execution_id, status);
