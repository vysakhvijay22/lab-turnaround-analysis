"""Validate the export, build a SQLite model, and update the dashboard."""
import csv
import json
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median

from generate_data import ROOT, SITES, SNAPSHOT, START, stamp

DATA = ROOT / "data"
DASHBOARD = ROOT / "dashboard"
DASHBOARD_DATA = "<!-- BEGIN DASHBOARD DATA -->"
DASHBOARD_DATA_END = "<!-- END DASHBOARD DATA -->"


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def validation_issue(row, test_codes):
    if not row["record_id"].strip():
        return "Missing record ID"
    if row["test_code"] not in test_codes:
        return "Unknown test code"
    if row["site"] not in SITES or row["priority"] not in {"Routine", "Urgent"}:
        return "Unknown site or priority"
    if not row["received_at"]:
        return "Missing receipt timestamp"

    timestamp_fields = ("received_at", "started_at", "completed_at")
    try:
        received, started, completed = [
            datetime.strptime(row[field], "%Y-%m-%d %H:%M") if row[field] else None
            for field in timestamp_fields
        ]
    except ValueError:
        return "Invalid timestamp format"
    event_times = [time for time in (received, started, completed) if time is not None]
    if event_times != sorted(event_times):
        return "Invalid timestamp order"
    if any(not START <= time < SNAPSHOT for time in event_times):
        return "Timestamp outside the reporting window"

    expected_status = {(False, False): "Queued", (True, False): "In progress",
                       (True, True): "Completed"}
    event_pattern = (started is not None, completed is not None)
    if expected_status.get(event_pattern) != row["status"]:
        return "Status and timestamps disagree"
    allowed_flags = {"0", "1"} if completed else {"0"}
    if row["repeat_flag"] not in allowed_flags:
        return "Invalid repeat flag"
    return None


def clean_rows(raw, test_codes):
    accepted, rejected = [], []
    unique = {}
    for row in raw:
        signature = tuple(row.values())
        unique.setdefault(row["record_id"], set()).add(signature)
    seen = set()
    for source_line, row in enumerate(raw, start=2):
        signature = tuple(row.values())
        if len(unique[row["record_id"]]) > 1:
            issue = "Conflicting record ID"
        elif signature in seen:
            issue = "Exact duplicate"
        else:
            issue = validation_issue(row, test_codes)
        seen.add(signature)
        if issue:
            rejected.append({"source_line": source_line, "reason": issue, **row})
        else:
            accepted.append(row)
    return accepted, rejected


def write_rows(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build_model(connection, clean, catalog):
    connection.executescript("""
        PRAGMA foreign_keys = ON;
        CREATE TABLE test_catalog (
            test_code TEXT PRIMARY KEY, test_name TEXT NOT NULL,
            routine_sla_hours INTEGER NOT NULL CHECK (routine_sla_hours > 0),
            urgent_sla_hours INTEGER NOT NULL CHECK (urgent_sla_hours > 0)
        );
        CREATE TABLE requests (
            record_id TEXT PRIMARY KEY, site TEXT NOT NULL,
            test_code TEXT NOT NULL REFERENCES test_catalog(test_code),
            priority TEXT NOT NULL, received_at TEXT NOT NULL,
            started_at TEXT, completed_at TEXT, status TEXT NOT NULL,
            repeat_flag INTEGER NOT NULL CHECK (repeat_flag IN (0, 1))
        );
        CREATE TABLE settings (snapshot_at TEXT NOT NULL);
    """)
    connection.execute("INSERT INTO settings VALUES (?)", (stamp(SNAPSHOT),))
    connection.executemany("""
        INSERT INTO test_catalog VALUES
        (:test_code, :test_name, :routine_sla_hours, :urgent_sla_hours)
    """, catalog)
    connection.executemany("""
        INSERT INTO requests VALUES
        (:record_id, :site, :test_code, :priority, :received_at,
         NULLIF(:started_at, ''), NULLIF(:completed_at, ''), :status, :repeat_flag)
    """, clean)
    connection.executescript((ROOT / "sql" / "analysis.sql").read_text(encoding="utf-8"))


def update_dashboard(rows, audit):
    columns = ["site", "test_name", "priority", "received_month", "tat_minutes",
               "queue_minutes", "processing_minutes", "breached", "open_overdue"]
    payload = {
        "columns": columns,
        "rows": [[row[column] for column in columns] for row in rows],
        "audit": dict(Counter(row["reason"] for row in audit)),
    }
    encoded = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).replace("<", "\\u003c")
    path = DASHBOARD / "index.html"
    before, rest = path.read_text(encoding="utf-8").split(DASHBOARD_DATA, 1)
    _, after = rest.split(DASHBOARD_DATA_END, 1)
    path.write_text(
        before + DASHBOARD_DATA + '\n<script type="application/json" id="dataset">'
        + encoded + '</script>\n' + DASHBOARD_DATA_END + after, encoding="utf-8")


def main():
    raw = read_csv(DATA / "lab_export.csv")
    catalog = read_csv(DATA / "test_catalog.csv")
    clean, audit = clean_rows(raw, {row["test_code"] for row in catalog})
    assert len(raw) == len(clean) + len(audit), "Raw rows should reconcile"
    write_rows(DATA / "rejected_rows.csv", ["source_line", "reason", *raw[0]], audit)
    with sqlite3.connect(":memory:") as connection:
        connection.row_factory = sqlite3.Row
        build_model(connection, clean, catalog)
        metrics = connection.execute("SELECT * FROM request_metrics ORDER BY record_id").fetchall()
        assert len(metrics) == len(clean), "The catalog join should preserve clean rows"
        for view, order in [("request_metrics", "record_id"),
                            ("site_test_summary", "site, test_name"),
                            ("monthly_summary", "received_month")]:
            query = connection.execute(f"SELECT * FROM {view} ORDER BY {order}")
            write_rows(DATA / f"{view}.csv", [column[0] for column in query.description],
                       (dict(row) for row in query))
    update_dashboard(metrics, audit)
    completed = [row for row in metrics if row["tat_minutes"] is not None]
    breaches = sum(row["breached"] for row in completed)
    print(f"{len(raw):,} raw rows → {len(metrics):,} accepted + {len(audit):,} excluded")
    print(f"{len(completed):,} completed | {breaches:,} SLA breaches | "
          f"{100 * breaches / len(completed):.1f}% breached | "
          f"{median(row['tat_minutes'] for row in completed) / 60:.1f} h median turnaround")
    print(f"{len(metrics) - len(completed)} open | "
          f"{sum(row['open_overdue'] or 0 for row in metrics)} open overdue")


if __name__ == "__main__":
    main()
