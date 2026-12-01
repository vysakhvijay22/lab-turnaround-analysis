# Why were lab tests running late?

I wanted a small project where I could follow a delay from the raw data to a dashboard. I used made-up lab requests from three sites. Each request has a time it came in, a time testing started and, if it was finished, a time testing ended.

## What I did

1. Cleaned the CSV in Python. It had 2,455 rows. I kept 2,400 and saved the other 55 in [an audit CSV](data/rejected_rows.csv) with a reason next to each row.
2. Used [SQL](sql/analysis.sql) to look up the deadline for each request. Routine and urgent tests can have different deadlines. I split the total time into waiting and testing.
3. Used the [clean CSV](data/request_metrics.csv) to build a Power BI report with filters for site, test, priority and month.

## What I found

388 of the 2,385 finished tests were late (16.3%). The median turnaround was 18.6 hours. There were also 15 open requests at the July 1 snapshot and one was already overdue. I counted open work separately from the late rate.

The example I'd show first is **Chennai → Water chemistry**. It had 122 late tests out of 198 finished. Tests waited **26.4 hours** on average before starting and took **8.5 hours** once they started. I planted the longer queue in the sample data to test whether the analysis could pick it up. In a real lab I'd check what happens between receiving a request and starting the test.

## Try it

Download this repo and open a terminal in the folder. These scripts use Python 3.11+ with SQLite 3.38+ and the standard library.

```bash
python analyze.py
python build_power_bi.py
```

Open **power-bi/Lab Turnaround.pbip** in a recent version of **Power BI Desktop for Windows**. If the cards open blank, try **Home → Refresh**. The report carries its own copy of the sample data, so there's no CSV path to set. Filter to Chennai and Water chemistry to see the example above.

You can also download and open [the HTML dashboard](dashboard/index.html) in a regular browser. To make the sample inputs again, run [generate_data.py](generate_data.py) before running the analysis.
