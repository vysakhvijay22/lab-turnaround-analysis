"""Create a reproducible fictional laboratory operations export."""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
START = datetime(2026, 1, 1)
SNAPSHOT = datetime(2026, 7, 1)
TESTS = [
    ("T01", "Water chemistry", 36, 18, 8.0),
    ("T02", "Materials inspection", 30, 14, 6.0),
    ("T03", "Stability review", 48, 24, 13.0),
    ("T04", "Packaging checks", 24, 12, 5.0),
    ("T05", "Product release", 32, 16, 8.5),
]
SITES = ["Chennai", "Bengaluru", "Hyderabad"]


def write_csv(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def stamp(value):
    return value.isoformat(timespec="minutes", sep=" ") if value else ""


def main():
    (ROOT / "data").mkdir(exist_ok=True)
    rng = random.Random(42)
    records = []
    for index in range(1, 2401):
        received = START + timedelta(minutes=rng.randrange((SNAPSHOT - START).days * 1440))
        site = rng.choices(SITES, weights=[45, 32, 23])[0]
        code, _, _, _, work_hours = rng.choice(TESTS)
        priority = rng.choices(["Routine", "Urgent"], weights=[80, 20])[0]

        queue = rng.lognormvariate(2.05, 0.68)
        if site == "Chennai" and code == "T01":
            queue += rng.uniform(8, 28)
        if received.weekday() >= 5:
            queue += rng.uniform(3, 9)
        if priority == "Urgent":
            queue *= 0.55

        repeat = rng.random() < 0.07
        processing = work_hours * rng.lognormvariate(0, 0.35) * (1.5 if repeat else 1)
        started = received + timedelta(minutes=round(queue * 60))
        completed = started + timedelta(minutes=round(processing * 60))
        status = "Completed"
        if completed >= SNAPSHOT:
            status = "In progress" if started < SNAPSHOT else "Queued"
            completed = None
            repeat = False
            if status == "Queued":
                started = None

        records.append([
            f"R{index:05}", site, code, priority, stamp(received), stamp(started),
            stamp(completed), status, int(repeat),
        ])

    duplicates = rng.sample(records, 25)
    export = [record[:] for record in records]
    for offset, record in enumerate(rng.sample(records, 30), start=1):
        row = record[:]
        row[0] = f"X{offset:05}"
        if offset <= 10:
            row[4] = ""
        elif offset <= 20:
            row[2] = "T99"
        else:
            row[5] = stamp(START - timedelta(hours=1))
        export.append(row)
    export.extend(duplicates)
    rng.shuffle(export)

    fields = ["record_id", "site", "test_code", "priority", "received_at", "started_at",
              "completed_at", "status", "repeat_flag"]
    write_csv(ROOT / "data" / "lab_export.csv", fields, export)
    write_csv(ROOT / "data" / "test_catalog.csv",
              ["test_code", "test_name", "routine_sla_hours", "urgent_sla_hours"],
              [row[:4] for row in TESTS])
    print(f"Wrote {len(export):,} raw rows and {len(TESTS)} test definitions.")


if __name__ == "__main__":
    main()
