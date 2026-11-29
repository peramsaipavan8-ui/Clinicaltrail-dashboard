"""Clinical Trial Dashboard — Project 3 for MS Clinical Research.

What it does (matches the job posting):
  - Dashboards: shows trial data at a glance — subjects, issues, adverse events
  - Data validation: reuses Project 1's rules (missing values, out-of-range
    vitals/labs, duplicate subjects) and shows the results visually
  - Databases (SQL): stores every upload in SQLite — one table for subjects,
    one for issues — and the dashboard reads from SQL, not from the CSV
  - API development: GET /api/dashboard returns the same summary as JSON
  - Responsive interfaces: the page is one column on a phone, cards in a
    row on a desktop (plain HTML + CSS, no framework)

How to run:
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python app.py
    Open http://127.0.0.1:5001 in your browser.

How to explain it in an interview (keep it this simple):
  "I upload a trial CSV. My validation tool checks each row. I save the
  clean rows and the issues in a SQLite database. The dashboard page reads
  the database with SQL and shows the counts, the issues by type, and the
  adverse events — so a non-technical person can see what needs fixing
  without opening the file."
"""
import csv
import io
import os
import sqlite3
import sys
from datetime import datetime

from flask import Flask, jsonify, redirect, render_template_string, request, url_for

# Reuse Project 1's validation rules instead of copying them.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "clinical-data-validation-api"))
from validate import validate_rows  # noqa: E402

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "trial.db")
SAMPLE_CSV = os.path.join(BASE_DIR, "sample_data.csv")

# ---------------------------------------------------------------- database
# Two tables, on purpose: subjects = the data, issues = what is wrong with it.
# The dashboard never reads the CSV again — it reads these tables with SQL.
SCHEMA = """
CREATE TABLE IF NOT EXISTS uploads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT,
    uploaded_at TEXT,
    total_rows INTEGER,
    total_issues INTEGER
);
CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id INTEGER,
    subject_id TEXT, age INTEGER, sex TEXT, visit_date TEXT,
    systolic_bp INTEGER, diastolic_bp INTEGER, heart_rate INTEGER,
    lab_glucose REAL, adverse_event TEXT
);
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id INTEGER,
    subject_id TEXT, issue_type TEXT, detail TEXT
);
"""


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def store_upload(filename, rows, report):
    """Save one validated upload: rows in subjects, problems in issues."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO uploads (filename, uploaded_at, total_rows, total_issues)"
        " VALUES (?, ?, ?, ?)",
        (filename, datetime.now().strftime("%Y-%m-%d %H:%M"),
         report["total_rows_checked"], report["total_issues_found"]))
    upload_id = cur.lastrowid
    for row in rows:
        cur.execute(
            "INSERT INTO subjects (upload_id, subject_id, age, sex, visit_date,"
            " systolic_bp, diastolic_bp, heart_rate, lab_glucose, adverse_event)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (upload_id, row.get("subject_id"), _int(row.get("age")),
             row.get("sex"), row.get("visit_date"), _int(row.get("systolic_bp")),
             _int(row.get("diastolic_bp")), _int(row.get("heart_rate")),
             _float(row.get("lab_glucose")), row.get("adverse_event")))
    for issue in report["issues"]:
        cur.execute(
            "INSERT INTO issues (upload_id, subject_id, issue_type, detail)"
            " VALUES (?, ?, ?, ?)",
            (upload_id, issue["subject"], issue["type"], issue["detail"]))
    conn.commit()
    conn.close()
    return upload_id


def _int(value):
    try:
        return int(value) if value not in ("", None) else None
    except (TypeError, ValueError):
        return None


def _float(value):
    try:
        return float(value) if value not in ("", None) else None
    except (TypeError, ValueError):
        return None


def latest_summary():
    """The dashboard numbers, all from SQL. Returns None before any upload."""
    conn = get_db()
    upload = conn.execute(
        "SELECT * FROM uploads ORDER BY id DESC LIMIT 1").fetchone()
    if upload is None:
        conn.close()
        return None
    upload_id = upload["id"]
    by_type = conn.execute(
        "SELECT issue_type, COUNT(*) AS n FROM issues WHERE upload_id = ?"
        " GROUP BY issue_type ORDER BY n DESC",
        (upload_id,)).fetchall()
    issues = conn.execute(
        "SELECT * FROM issues WHERE upload_id = ? ORDER BY id", (upload_id,)).fetchall()
    subjects = conn.execute(
        "SELECT * FROM subjects WHERE upload_id = ? ORDER BY subject_id",
        (upload_id,)).fetchall()
    adverse = conn.execute(
        "SELECT subject_id, adverse_event FROM subjects WHERE upload_id = ?"
        " AND adverse_event IS NOT NULL AND adverse_event != 'None' AND adverse_event != ''",
        (upload_id,)).fetchall()
    conn.close()
    total = upload["total_rows"] or 0
    clean = max(total - len({s["subject_id"] for s in subjects
                             if any(i["subject_id"] == s["subject_id"] for i in issues)}), 0)
    return {
        "filename": upload["filename"],
        "uploaded_at": upload["uploaded_at"],
        "total_rows": total,
        "total_issues": upload["total_issues"],
        "subjects_with_issues": len({i["subject_id"] for i in issues}),
        "clean_subjects": clean,
        "by_type": [{"type": r["issue_type"], "count": r["n"]} for r in by_type],
        "issues": [dict(r) for r in issues],
        "subjects": [dict(r) for r in subjects],
        "adverse_events": [dict(r) for r in adverse],
    }


# ------------------------------------------------------------------- pages
PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Clinical Trial Dashboard</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: Arial, sans-serif; margin: 0; color: #222; background: #f6f7f9; }
  header { background: #1f3b63; color: #fff; padding: 1rem; }
  header h1 { margin: 0; font-size: 1.3rem; }
  header p { margin: 0.3rem 0 0; opacity: 0.85; }
  main { max-width: 960px; margin: 0 auto; padding: 1rem; }
  .cards { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.75rem; }
  .card { background: #fff; border-radius: 8px; padding: 1rem; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  .card b { font-size: 1.8rem; display: block; }
  .card span { color: #555; font-size: 0.9rem; }
  .card.bad b { color: #b00020; }
  section { background: #fff; border-radius: 8px; padding: 1rem; margin-top: 1rem;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
  h2 { font-size: 1.1rem; margin: 0 0 0.75rem; }
  .bar-row { display: flex; align-items: center; gap: 0.5rem; margin: 0.4rem 0; }
  .bar-row label { width: 140px; font-size: 0.9rem; }
  .bar { flex: 1; background: #e8e8e8; border-radius: 4px; height: 18px; overflow: hidden; }
  .bar i { display: block; height: 100%; background: #1f3b63; }
  table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
  th, td { text-align: left; padding: 0.45rem 0.5rem; border-bottom: 1px solid #eee; }
  .wrap { overflow-x: auto; }
  form { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; }
  button { background: #1f3b63; color: #fff; border: none; padding: 0.6rem 1.2rem;
           font-size: 1rem; cursor: pointer; border-radius: 4px; }
  a { color: #1f3b63; }
  @media (max-width: 640px) { .cards { grid-template-columns: repeat(2, 1fr); } }
</style>
</head>
<body>
<header><h1>Clinical Trial Dashboard</h1>
<p>Upload a trial CSV — it is validated, stored in a database, and shown here.</p></header>
<main>
<section><form action="/upload" method="post" enctype="multipart/form-data">
  <input type="file" name="file" accept=".csv" required>
  <button type="submit">Upload &amp; validate</button>
  <a href="/api/sample">Try the sample data</a>
  <a href="/api/dashboard">View as JSON</a>
</form></section>
{% if s %}
<section><div class="cards">
  <div class="card"><b>{{ s.total_rows }}</b><span>rows checked</span></div>
  <div class="card"><b>{{ s.subjects|length }}</b><span>subjects</span></div>
  <div class="card bad"><b>{{ s.total_issues }}</b><span>issues found</span></div>
  <div class="card"><b>{{ s.adverse_events|length }}</b><span>adverse events</span></div>
</div>
<p style="color:#555">File: {{ s.filename }} &middot; {{ s.uploaded_at }} &middot;
{{ s.subjects_with_issues }} subject(s) have issues.</p></section>
<section><h2>Issues by type</h2>
{% for row in s.by_type %}
<div class="bar-row"><label>{{ row.type }}</label>
<div class="bar"><i style="width: {{ (row.count / s.total_issues * 100) if s.total_issues else 0 }}%"></i></div>
<b>{{ row.count }}</b></div>
{% else %}<p>No issues — data looks clean.</p>{% endfor %}</section>
<section><h2>Issues to fix</h2><div class="wrap"><table>
<tr><th>Subject</th><th>Type</th><th>Detail</th></tr>
{% for i in s.issues %}<tr><td>{{ i.subject_id }}</td><td>{{ i.issue_type }}</td><td>{{ i.detail }}</td></tr>
{% else %}<tr><td colspan="3">No issues.</td></tr>{% endfor %}</table></div></section>
<section><h2>Adverse events</h2><div class="wrap"><table>
<tr><th>Subject</th><th>Event</th></tr>
{% for a in s.adverse_events %}<tr><td>{{ a.subject_id }}</td><td>{{ a.adverse_event }}</td></tr>
{% else %}<tr><td colspan="2">None reported.</td></tr>{% endfor %}</table></div></section>
<section><h2>Subjects</h2><div class="wrap"><table>
<tr><th>ID</th><th>Age</th><th>Sex</th><th>Visit</th><th>BP</th><th>Heart rate</th><th>Glucose</th></tr>
{% for sub in s.subjects %}<tr><td>{{ sub.subject_id }}</td><td>{{ sub.age or '' }}</td>
<td>{{ sub.sex }}</td><td>{{ sub.visit_date }}</td>
<td>{{ sub.systolic_bp or '' }}/{{ sub.diastolic_bp or '' }}</td>
<td>{{ sub.heart_rate or '' }}</td><td>{{ sub.lab_glucose or '' }}</td></tr>
{% endfor %}</table></div></section>
{% else %}
<section><h2>No data yet</h2><p>Upload a CSV, or <a href="/api/sample">load the sample data</a> to see the dashboard.</p></section>
{% endif %}
</main></body></html>
"""


@app.route("/")
def home():
    return render_template_string(PAGE, s=latest_summary())


@app.route("/upload", methods=["POST"])
def upload():
    """Accept a CSV, validate it, store it in SQLite, show the dashboard."""
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded."}), 400
    uploaded = request.files["file"]
    if uploaded.filename == "":
        return jsonify({"error": "Empty filename."}), 400
    text = uploaded.read().decode("utf-8", errors="replace")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        return jsonify({"error": "CSV has no data rows."}), 400
    store_upload(uploaded.filename, rows, validate_rows(rows))
    return redirect(url_for("home"))


@app.route("/api/sample")
def sample():
    """Load the built-in sample data into the database, then show it."""
    with open(SAMPLE_CSV, newline="") as f:
        rows = list(csv.DictReader(f))
    store_upload("sample_data.csv", rows, validate_rows(rows))
    return redirect(url_for("home"))


@app.route("/api/dashboard")
def api_dashboard():
    """The same dashboard summary as JSON — for other tools to read."""
    summary = latest_summary()
    if summary is None:
        return jsonify({"error": "No data yet. Upload a CSV or visit /api/sample."}), 404
    return jsonify(summary)


if __name__ == "__main__":
    get_db()  # create the tables on first run
    app.run(host="127.0.0.1", port=5001, debug=False)
