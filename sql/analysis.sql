-- Join each lab record to its test and choose the SLA for its priority.
CREATE VIEW request_metrics AS
WITH elapsed AS (
    SELECT r.record_id, r.site, t.test_name, r.priority, r.status,
           substr(r.received_at, 1, 7) AS received_month,
           CASE WHEN r.priority = 'Urgent' THEN t.urgent_sla_hours
                ELSE t.routine_sla_hours END AS sla_hours,
           (unixepoch(r.completed_at) - unixepoch(r.received_at)) / 60 AS tat_minutes,
           (unixepoch(r.started_at) - unixepoch(r.received_at)) / 60 AS queue_minutes,
           (unixepoch(r.completed_at) - unixepoch(r.started_at)) / 60 AS processing_minutes,
           (unixepoch((SELECT snapshot_at FROM settings)) - unixepoch(r.received_at)) / 60 AS age_minutes,
           r.repeat_flag
    FROM requests AS r
    JOIN test_catalog AS t ON r.test_code = t.test_code
)
SELECT *,
       CASE WHEN status = 'Completed' THEN CAST(tat_minutes > sla_hours * 60 AS INTEGER)
            END AS breached,
       CASE WHEN status <> 'Completed' THEN CAST(age_minutes > sla_hours * 60 AS INTEGER)
            END AS open_overdue
FROM elapsed;

-- Compare site/test groups. Only completed rows belong in the breach denominator.
CREATE VIEW site_test_summary AS
SELECT site, test_name,
       COUNT(*) AS requests,
       COUNT(tat_minutes) AS completed,
       SUM(COALESCE(breached, 0)) AS breaches,
       ROUND(100.0 * SUM(breached) / NULLIF(COUNT(tat_minutes), 0), 1) AS breach_pct,
       ROUND(AVG(CASE WHEN status = 'Completed' THEN queue_minutes END) / 60.0, 1)
           AS avg_queue_hours,
       ROUND(AVG(processing_minutes) / 60.0, 1) AS avg_processing_hours,
       COUNT(*) - COUNT(tat_minutes) AS open,
       SUM(COALESCE(open_overdue, 0)) AS open_overdue
FROM request_metrics
GROUP BY site, test_name;

-- Cohorts are based on receipt month. The latest cohort can have more open work.
CREATE VIEW monthly_summary AS
SELECT received_month,
       COUNT(*) AS requests,
       COUNT(tat_minutes) AS completed,
       SUM(COALESCE(breached, 0)) AS breaches,
       ROUND(100.0 * SUM(breached) / NULLIF(COUNT(tat_minutes), 0), 1) AS breach_pct,
       COUNT(*) - COUNT(tat_minutes) AS open
FROM request_metrics
GROUP BY received_month;
