"""The nightly job: fetch new jobs, then dry-run the approved auto-apply ones."""
import json
import logging
import random
import time

from . import db
from .apply.browser import dry_run
from .config import settings
from .fetch import run as fetch_run

log = logging.getLogger("nightly")


def due_jobs(con, limit: int) -> list[str]:
    """Approved Tier B jobs whose form hasn't been checked yet, or whose last check wasn't 'ready'
    (answers may have been added since)."""
    rows = con.execute(
        "SELECT j.id, (SELECT result FROM applications a WHERE a.job_id=j.id ORDER BY a.id DESC LIMIT 1) last"
        " FROM jobs j WHERE j.status='approved' AND j.tier='B' ORDER BY j.status_changed").fetchall()
    return [r["id"] for r in rows if r["last"] != "ready"][:limit]


def run(skip_fetch: bool = False, delay: tuple[int, int] | None = None) -> dict:
    cfg = settings().get("apply", {})
    if cfg.get("mode", "dry_run") != "dry_run":
        raise SystemExit("Only dry_run mode exists in this phase; real submits are not built yet.")
    summary = {"started": db.now(), "fetch": None, "runs": []}
    if not skip_fetch:
        try:
            f = fetch_run()
            summary["fetch"] = {k: f[k] for k in ("found", "new", "removed", "errors")}
        except Exception as e:
            summary["fetch"] = {"errors": {"fetch": str(e)}}
    with db.connect() as con:
        ids = due_jobs(con, int(cfg.get("max_per_night", 15)))
    lo, hi = delay or cfg.get("delay_seconds", [20, 60])
    for n, job_id in enumerate(ids):
        if n:
            time.sleep(random.uniform(lo, hi))
        try:
            r = dry_run(job_id)
            summary["runs"].append({"job_id": job_id, "result": r["result"], "missing": len(r["missing"]) + len(r["suggested"])})
        except Exception as e:
            log.exception("dry run failed for %s", job_id)
            summary["runs"].append({"job_id": job_id, "result": "failed", "error": str(e)[:200]})
    summary["finished"] = db.now()
    with db.connect() as con:
        con.execute("INSERT INTO nightly_runs (started, finished, summary) VALUES (?,?,?)",
                    (summary["started"], summary["finished"], json.dumps(summary)))
    return summary
