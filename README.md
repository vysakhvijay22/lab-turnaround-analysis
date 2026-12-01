# Lab turnaround analysis

A lab manager can see that a request was late, but that alone doesn't say what to fix. I wanted to see if the delay happened before testing started or after it was already underway.

I used a small, fictional lab export with six months of requests from three sites. The dataset includes duplicate rows, bad dates and requests still open at the end of June. All sites, timestamps and results are part of a simulation. The generator deliberately adds longer queues for Chennai water chemistry to give the analysis a pattern to find.

## What came out of it

| Metric | Result |
| --- | ---: |
| Raw records | 2,455 |
| Accepted requests | 2,400 |
| Completed requests | 2,385 |
| Median turnaround | 18.6 hours |
| Completed past SLA | 388 of 2,385 (16.3%) |
| Open at the July 1 snapshot | 15 (1 overdue) |

Chennai water chemistry had **122 breaches from 198 completed requests** (61.6%). That was 31.4% of all breaches in the simulation. Its completed requests averaged **26.4 hours waiting for testing to start** and **8.5 hours after testing started**. In this scenario I'd review the handoff from receipt to test start first, then check start times against staffing and intake patterns before deciding what to change.

## Run it

Use Python 3.11 or newer with SQLite 3.38+ (check with `python -c "import sqlite3; print(sqlite3.sqlite_version)"`). The project uses the standard library and runs offline.

1. Run `python generate_data.py` to recreate the two input CSVs. This is optional because the files are included.
2. Run `python analyze.py`. It validates each row, keeps an audit of rejected rows, loads the clean records into SQLite and exports the results.
3. Open [dashboard/index.html](dashboard/index.html) locally in a browser. On GitHub, download the HTML first. Try **Chennai → Water chemistry** to reproduce the main finding, then switch between Routine and Urgent.

## Files

| File | What to look at |
| --- | --- |
| [data/lab_export.csv](data/lab_export.csv) and [data/test_catalog.csv](data/test_catalog.csv) | Fictional lab requests and SLA lookup values |
| [generate_data.py](generate_data.py) | Seeded synthetic data, test catalog and deliberate data errors |
| [analyze.py](analyze.py) | Duplicate IDs, timestamp checks, SQLite loading and export |
| [sql/analysis.sql](sql/analysis.sql) | How the test catalog join, elapsed times and SLA summaries work |
| [data/rejected_rows.csv](data/rejected_rows.csv) | Source line and exclusion reason for each of the 55 rows |
| [data/site_test_summary.csv](data/site_test_summary.csv) | Site/test results, completed counts and stage averages |
| [data/monthly_summary.csv](data/monthly_summary.csv) | Completed requests, breaches and open requests by receipt month |
| [data/request_metrics.csv](data/request_metrics.csv) | Clean request-level measures for a spreadsheet or BI tool |

## Metric definitions

- Each record represents one test request. The test catalog assigns separate routine and urgent SLA targets. SLA means service-level agreement.
- Turnaround is receipt to completion. Queue time is receipt to test start. Processing time is test start to completion. These are elapsed calendar hours.
- A completed request breaches if its turnaround is **greater than** the applicable SLA. The breach rate divides by completed requests only.
- An open request is overdue if its age at **1 July 2026, 00:00** exceeds its SLA. Month always means month received. Completed-only measures for June exclude requests that were still open at that snapshot.
- When identical copies occur, the first is kept if it passes validation. If the same ID has different versions, all versions are sent for review. The supplied export contains only exact duplicates.
