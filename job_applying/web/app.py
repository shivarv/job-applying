import threading
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import db
from ..config import companies, resumes, settings

app = FastAPI(title="Job Applying")
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

_fetch = {"running": False, "result": None}


def _ctx(request, **kw):
    with db.connect() as con:
        kw.setdefault("counts", db.counts(con))
        kw.setdefault("last_run", db.last_run(con))
    return {"fetch": _fetch, **kw}


@app.get("/")
def home():
    return RedirectResponse("/jobs?status=new")


@app.get("/jobs", response_class=HTMLResponse)
def jobs(request: Request, status: str = "new", tier: str = "", company: str = "", ai: str = "",
         role: str = ""):
    cfg = settings()
    roles = {r["key"]: r for r in cfg.get("roles", [])}
    files = resumes()
    with db.connect() as con:
        rows = db.list_jobs(con, status, tier or None, company or None, ai or None, role or None)
        all_companies = [r[0] for r in con.execute("SELECT DISTINCT company FROM jobs ORDER BY company")]
    for r in rows:
        info = roles.get(r["role"] or cfg.get("default_role"), {})
        r["role_label"] = info.get("label", "Other")
        suggested = info.get("resume")
        r["suggested_resume"] = suggested if suggested in files else (files[0] if files else None)
        r["resume_choice"] = r["resume"] if r["resume"] in files else r["suggested_resume"]
    return templates.TemplateResponse(request, "jobs.html", _ctx(
        request, jobs=rows, status=status, tier=tier, company=company, ai=ai, role=role,
        roles=list(roles.values()), companies=all_companies,
        manual=companies().get("manual", []), resumes=files))


@app.post("/jobs/{job_id:path}/status", response_class=HTMLResponse)
def change_status(request: Request, job_id: str, status: str = Form(...)):
    with db.connect() as con:
        db.set_status(con, job_id, status)
    # Card disappears; nav counts refresh out-of-band.
    from urllib.parse import parse_qs, urlparse
    page = parse_qs(urlparse(request.headers.get("HX-Current-URL", "")).query).get("status", ["new"])[0]
    return templates.TemplateResponse(request, "_counts.html", _ctx(request, oob=True, status=page))


@app.post("/jobs/{job_id:path}/resume", response_class=HTMLResponse)
def change_resume(job_id: str, resume: str = Form(...)):
    with db.connect() as con:
        con.execute("UPDATE jobs SET resume=? WHERE id=?", (resume or None, job_id))
    return HTMLResponse("")


def _run_fetch():
    from ..fetch import run
    try:
        _fetch["result"] = run()
    except Exception as e:  # shown in the UI
        _fetch["result"] = {"errors": {"fetch": str(e)}, "found": 0, "new": 0}
    finally:
        _fetch["running"] = False


@app.post("/fetch", response_class=HTMLResponse)
def start_fetch(request: Request):
    if not _fetch["running"]:
        _fetch["running"] = True
        _fetch["result"] = None
        threading.Thread(target=_run_fetch, daemon=True).start()
    return templates.TemplateResponse(request, "_fetch.html", _ctx(request))


@app.get("/fetch", response_class=HTMLResponse)
def fetch_status(request: Request):
    return templates.TemplateResponse(request, "_fetch.html", _ctx(request))
