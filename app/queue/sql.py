from __future__ import annotations

CLAIM_JOBS_SQL = """
UPDATE jobs SET state = 'leased', attempts = attempts + 1,
       lease_token = gen_random_uuid(),
       lease_until = now() + interval '60 seconds'
WHERE id IN (
  SELECT j.id FROM jobs j
  WHERE j.state = 'ready' AND j.run_at <= now()
    AND NOT EXISTS (
      SELECT 1 FROM jobs p
      WHERE p.partition_key = j.partition_key AND p.id < j.id
        AND p.state IN ('ready','leased'))
  ORDER BY j.priority, j.run_at
  FOR UPDATE SKIP LOCKED
  LIMIT :limit)
RETURNING *;
""".strip()

COMPLETE_JOB_SQL = """
UPDATE jobs
SET state = :state,
    last_error = :last_error,
    lease_token = NULL,
    lease_until = NULL
WHERE id = :id AND lease_token = :lease_token AND state = 'leased'
RETURNING id;
""".strip()

HEARTBEAT_JOB_SQL = """
UPDATE jobs
SET lease_until = now() + interval '60 seconds'
WHERE id = :id AND lease_token = :lease_token AND state = 'leased'
RETURNING id;
""".strip()

REAP_EXPIRED_JOBS_SQL = """
UPDATE jobs
SET state = CASE WHEN attempts >= 5 THEN 'dead' ELSE 'ready' END,
    run_at = CASE
      WHEN attempts >= 5 THEN run_at
      ELSE now() + make_interval(secs => :backoff_seconds)
    END,
    lease_token = NULL,
    lease_until = NULL,
    last_error = COALESCE(last_error, 'lease_expired')
WHERE state = 'leased' AND lease_until < now()
RETURNING id, state, attempts;
""".strip()
