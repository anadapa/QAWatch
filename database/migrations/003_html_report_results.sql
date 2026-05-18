ALTER TABLE schedule_executions ADD COLUMN IF NOT EXISTS schedule_name VARCHAR(512);
ALTER TABLE schedule_executions ADD COLUMN IF NOT EXISTS passed_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE schedule_executions ADD COLUMN IF NOT EXISTS failed_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE schedule_executions ADD COLUMN IF NOT EXISTS skipped_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE schedule_executions ADD COLUMN IF NOT EXISTS total_tests INTEGER NOT NULL DEFAULT 0;
ALTER TABLE schedule_executions ADD COLUMN IF NOT EXISTS report_hash VARCHAR(64);

UPDATE schedule_executions
SET
    passed_count = pass_count,
    failed_count = fail_count,
    skipped_count = skip_count,
    total_tests = pass_count + fail_count + skip_count
WHERE total_tests = 0;

UPDATE schedule_executions se
SET schedule_name = s.schedule_name
FROM schedules s
WHERE s.id = se.schedule_id
  AND se.schedule_name IS NULL;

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

CREATE INDEX IF NOT EXISTS ix_schedule_executions_name_date ON schedule_executions(schedule_name, execution_date);
CREATE INDEX IF NOT EXISTS ix_test_results_execution_status ON test_results(execution_id, status);
