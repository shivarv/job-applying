import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import DATA_DIR
from .sources import Job

DB_PATH = DATA_DIR / "jobs.db"
STATUSES = ("new", "approved", "rejected", "applying", "applied", "failed", "needs_manual")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  source TEXT, company TEXT, tier TEXT,
  title TEXT, locations TEXT, url TEXT, description TEXT,
  posted_at TEXT, remote INTEGER,
  ai_match TEXT, loc_match TEXT,
  status TEXT NOT NULL DEFAULT 'new',
  resume TEXT, notes TEXT,
  first_seen TEXT, last_seen TEXT, status_changed TEXT,
  extra TEXT
);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status);
CREATE TABLE IF NOT EXISTS answers (
  key TEXT PRIMARY KEY,          -- normalized question text
  question TEXT, answer TEXT, updated TEXT
);
CREATE TABLE IF NOT EXISTS applications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id TEXT, run_at TEXT, mode TEXT, result TEXT,   -- result: ready | needs_answers | failed | submitted
  screenshot TEXT, details TEXT
);
CREATE TABLE IF NOT EXISTS nightly_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, started TEXT, finished TEXT, summary TEXT
);
CREATE TABLE IF NOT EXISTS fetch_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started TEXT, finished TEXT, found INTEGER, new INTEGER, errors TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect():
    DATA_DIR.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(jobs)")}
    for col in ("role", "why_company", "form_json", "applied_at"):
        if col not in cols:
            con.execute(f"ALTER TABLE jobs ADD COLUMN {col} TEXT")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def upsert(con, job: Job, ai_match: str, loc_match: str, role: str) -> bool:
    """Insert or refresh a job. Returns True if it is new. Never touches status/resume."""
    t = now()
    cur = con.execute("SELECT 1 FROM jobs WHERE id=?", (job.id,))
    if cur.fetchone():
        con.execute(
            "UPDATE jobs SET title=?, locations=?, url=?, description=?, posted_at=?, remote=?,"
            " ai_match=?, loc_match=?, role=?, last_seen=? WHERE id=?",
            (job.title, json.dumps(job.locations), job.url, job.description, job.posted_at,
             int(job.remote), ai_match, loc_match, role, t, job.id))
        return False
    con.execute(
        "INSERT INTO jobs (id, source, company, tier, title, locations, url, description, posted_at,"
        " remote, ai_match, loc_match, role, first_seen, last_seen, status_changed, extra)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (job.id, job.source, job.company, job.tier, job.title, json.dumps(job.locations), job.url,
         job.description, job.posted_at, int(job.remote), ai_match, loc_match, role, t, t, t,
         json.dumps(job.extra)))
    return True


def set_status(con, job_id: str, status: str):
    if status not in STATUSES:
        raise ValueError(status)
    con.execute("UPDATE jobs SET status=?, status_changed=? WHERE id=?", (status, now(), job_id))
    if status == "applied":
        con.execute("UPDATE jobs SET applied_at=? WHERE id=? AND applied_at IS NULL", (now(), job_id))


def list_jobs(con, status: str, tier: str | None = None, company: str | None = None,
              ai: str | None = None, role: str | None = None, loc: str | None = None):
    q = "SELECT * FROM jobs WHERE status=?"
    args: list = [status]
    if tier:
        q += " AND tier=?"; args.append(tier)
    if company:
        q += " AND company=?"; args.append(company)
    if ai:
        q += " AND ai_match=?"; args.append(ai)
    if role:
        q += " AND role=?"; args.append(role)
    if loc == "near":
        q += " AND loc_match IN ('boston', 'remote')"
    elif loc:
        q += " AND loc_match=?"; args.append(loc)
    q += (" ORDER BY CASE loc_match WHEN 'boston' THEN 0 WHEN 'remote' THEN 1 WHEN 'us' THEN 2 ELSE 3 END, tier,"
          " CASE ai_match WHEN 'title' THEN 0 ELSE 1 END, posted_at DESC")
    rows = [dict(r) for r in con.execute(q, args)]
    for r in rows:
        r["locations"] = json.loads(r["locations"] or "[]")
    return rows


def get_job(con, job_id: str) -> dict | None:
    r = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not r:
        return None
    r = dict(r)
    r["locations"] = json.loads(r["locations"] or "[]")
    r["extra"] = json.loads(r["extra"] or "{}")
    return r


def counts(con) -> dict:
    return {r["status"]: r["n"] for r in con.execute("SELECT status, COUNT(*) n FROM jobs GROUP BY status")}


def last_run(con):
    r = con.execute("SELECT * FROM fetch_runs ORDER BY id DESC LIMIT 1").fetchone()
    return dict(r) if r else None


def drop_stale_new(con, kept_ids: set[str], ok_sources: set[str]) -> int:
    """Remove inbox jobs that no longer match (closed posting or filtered out now).
    Only for sources that fetched fine this run, and never for jobs you already acted on."""
    gone = [r["id"] for r in con.execute("SELECT id, source, company, extra FROM jobs WHERE status='new'")
            if r["id"] not in kept_ids and _source_key(r) in ok_sources
            and not json.loads(r["extra"] or "{}").get("added")]   # jobs you added by link stay
    con.executemany("DELETE FROM jobs WHERE id=?", [(i,) for i in gone])
    return len(gone)


def _source_key(r) -> str:
    return r["source"] if r["source"] in ("google", "amazon", "apple", "netflix") else f'{r["source"]}:{r["company"].lower()}'


def save_application(con, r: dict):
    con.execute("INSERT INTO applications (job_id, run_at, mode, result, screenshot, details) VALUES (?,?,?,?,?,?)",
                (r["job_id"], now(), r["mode"], r["result"], r.get("screenshot"), json.dumps(r)))


def last_application(con, job_id: str) -> dict | None:
    r = con.execute("SELECT * FROM applications WHERE job_id=? ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()
    if not r:
        return None
    r = dict(r); r["details"] = json.loads(r["details"] or "{}")
    return r


def list_applications(con, limit: int = 200) -> list[dict]:
    rows = []
    for r in con.execute("SELECT a.*, j.company, j.title, j.url FROM applications a LEFT JOIN jobs j ON j.id=a.job_id"
                         " ORDER BY a.id DESC LIMIT ?", (limit,)):
        r = dict(r); r["details"] = json.loads(r["details"] or "{}"); rows.append(r)
    return rows


def last_nightly(con) -> dict | None:
    r = con.execute("SELECT * FROM nightly_runs ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        return None
    r = dict(r); r["summary"] = json.loads(r["summary"] or "{}")
    return r
