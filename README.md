# Clinical Trial Dashboard — Project 3

Built for the **MS Clinical Research — AI Development Associate** role (Bangalore).

## What the job posting asks for (and what this project proves)

| Posting requirement | This project |
|---|---|
| Build dashboards | Summary cards, issues-by-type chart, issues + subjects tables |
| Data validation / anomaly detection | Reuses Project 1's rules — missing values, out-of-range vitals/labs, duplicate subjects |
| Databases (SQL) | SQLite: `subjects` and `issues` tables; the dashboard reads them with SQL |
| API development | `GET /api/dashboard` returns the same summary as JSON |
| Responsive interfaces | Cards in a row on desktop, 2 across on a phone (plain HTML + CSS) |
| Automation / reporting | Upload a CSV → validated → stored → shown, in one step |

## How to run

```bash
cd clinical-trial-dashboard
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
# Open http://127.0.0.1:5001 in your browser.
```

Then either upload a trial CSV, or click **"Try the sample data"**.

Sample data (`sample_data.csv`, 10 rows, fictional): 5 issues —
1 duplicate subject (S003 twice), 1 out-of-range set (S004: BP 185/110,
glucose 150), 1 missing glucose (S005). The dashboard shows all 5.

## How it works (in plain words)

1. **Upload** — the browser sends the CSV to `POST /upload`.
2. **Validate** — `validate_rows()` from Project 1 checks every row.
3. **Store (SQL)** — rows go into the `subjects` table, problems into the
   `issues` table, in `trial.db` (SQLite — a real database in one file).
4. **Show** — the dashboard page runs SQL (`SELECT … GROUP BY issue_type`,
   `SELECT … WHERE adverse_event …`) and draws the cards, chart and tables.

## What to say in an interview

> "I upload a trial CSV. My validation tool checks each row. I save the
> clean rows and the issues in a SQLite database. The dashboard page reads
> the database with SQL and shows the counts, the issues by type, and the
> adverse events — so a non-technical person can see what needs fixing
> without opening the file."

If they ask about SQL, the three queries to know are in `latest_summary()`
in `app.py`: latest upload, issues grouped by type, and adverse events.

## Files

- `app.py` — Flask app: upload, validation, SQLite storage, dashboard page, JSON API
- `sample_data.csv` — fictional 10-row trial file (same as Project 1)
- `requirements.txt` — Flask 3.1.3
- `trial.db` — created on first run; not committed to Git (see `.gitignore`)
