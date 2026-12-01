import threading
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi import HTTPException
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import answers, cover, db
from ..config import PROFILE_FIELDS, chosen_resume, companies, profile, resumes, resumes_dir, save_profile, settings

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
         role: str = "", loc: str = "", msg: str = "", err: str = ""):
    cfg = settings()
    roles = {r["key"]: r for r in cfg.get("roles", [])}
    files = resumes()
    with db.connect() as con:
        rows = db.list_jobs(con, status, tier or None, company or None, ai or None, role or None, loc or None)
        all_companies = [r[0] for r in con.execute("SELECT DISTINCT company FROM jobs ORDER BY company")]
    for r in rows:
        info = roles.get(r["role"] or cfg.get("default_role"), {})
        r["role_label"] = info.get("label", "Other")
        suggested = info.get("resume")
        r["suggested_resume"] = suggested if suggested in files else (files[0] if files else None)
        r["resume_choice"] = r["resume"] if r["resume"] in files else r["suggested_resume"]
    return templates.TemplateResponse(request, "jobs.html", _ctx(
        request, jobs=rows, status=status, tier=tier, company=company, ai=ai, role=role, loc=loc, msg=msg, err=err,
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


# ---------- apply kit (approved jobs) ----------

def _job_or_404(con, job_id):
    job = db.get_job(con, job_id)
    if not job:
        raise HTTPException(404)
    return job


def _kit(request, job_id, error=None):
    cfg = settings()
    roles = {r["key"]: r for r in cfg.get("roles", [])}
    files = resumes()
    with db.connect() as con:
        job = _job_or_404(con, job_id)
        role = job["role"] or cfg.get("default_role")
        job["resume_choice"] = chosen_resume(job)
        rows, form_error = None, None
        if job["tier"] == "B":
            try:
                form = answers.load_form(con, job)
                rows = answers.resolve(con, form, job) if form is not None else None
            except Exception as e:
                form_error = f"Could not read the form: {e}"[:200]
        bank = answers.all_answers(con)
        last = db.last_application(con, job_id)
    letter = cover.fill(role, job["company"], cover._clean_title(job["title"]), job["why_company"] or "{why_company}")
    return templates.TemplateResponse(request, "_kit.html", {
        "j": job, "rows": rows, "ready": answers.ready(rows) if rows is not None else None,
        "form_error": form_error, "letter": letter, "template_path": str(cover.template_path(role)),
        "profile": profile(), "bank": bank, "error": error, "last": last,
        "running": job_id in _dry_runs})


@app.get("/jobs/{job_id:path}/kit", response_class=HTMLResponse)
def kit(request: Request, job_id: str):
    return _kit(request, job_id)


@app.post("/jobs/{job_id:path}/why", response_class=HTMLResponse)
def save_why(request: Request, job_id: str, why: str = Form("")):
    with db.connect() as con:
        con.execute("UPDATE jobs SET why_company=? WHERE id=?", (why.strip() or None, job_id))
    return _kit(request, job_id)


@app.post("/jobs/{job_id:path}/answer", response_class=HTMLResponse)
def save_answer(request: Request, job_id: str, question: str = Form(...), answer: str = Form("")):
    if answer.strip():
        with db.connect() as con:
            answers.save(con, question, answer)
    return _kit(request, job_id)


@app.post("/jobs/{job_id:path}/refresh-form", response_class=HTMLResponse)
def refresh_form(request: Request, job_id: str):
    with db.connect() as con:
        con.execute("UPDATE jobs SET form_json=NULL WHERE id=?", (job_id,))
    return _kit(request, job_id)


@app.get("/jobs/{job_id:path}/cover.pdf")
def cover_pdf(job_id: str):
    with db.connect() as con:
        job = _job_or_404(con, job_id)
    if not job["why_company"]:
        raise HTTPException(400, "Write the 'Why this company' line first.")
    path = cover.render(job)
    return FileResponse(path, media_type="application/pdf",
                        filename=f"cover-letter-{job['company'].lower()}.pdf",
                        content_disposition_type="inline")


@app.get("/files/resume/{name}")
def resume_file(name: str):
    if name not in resumes():
        raise HTTPException(404)
    return FileResponse(resumes_dir() / name, media_type="application/pdf", content_disposition_type="inline")


# ---------- settings ----------

@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, saved: str = ""):
    with db.connect() as con:
        bank = answers.all_answers(con)
    return templates.TemplateResponse(request, "settings.html", _ctx(
        request, status="settings", profile=profile(), fields=PROFILE_FIELDS, bank=bank, saved=saved))


@app.post("/settings/profile")
async def settings_profile(request: Request):
    form = await request.form()
    save_profile({k: str(form.get(k, "")).strip() for k in PROFILE_FIELDS})
    return RedirectResponse("/settings?saved=profile", status_code=303)


@app.post("/settings/answers")
def settings_answer(question: str = Form(...), answer: str = Form(...)):
    with db.connect() as con:
        answers.save(con, question, answer)
    return RedirectResponse("/settings?saved=answer#answers", status_code=303)


@app.post("/settings/answers/delete")
def settings_answer_delete(key: str = Form(...)):
    with db.connect() as con:
        answers.delete(con, key)
    return RedirectResponse("/settings#answers", status_code=303)


# ---------- dry runs ----------
_dry_runs: set[str] = set()


def _dry_run_thread(job_id):
    from ..apply.browser import dry_run
    try:
        dry_run(job_id)
    except Exception as e:
        with db.connect() as con:
            db.save_application(con, {"job_id": job_id, "mode": "dry_run", "result": "failed",
                                      "errors": [str(e)[:300]], "filled": [], "missing": [], "suggested": []})
    finally:
        _dry_runs.discard(job_id)


@app.post("/jobs/{job_id:path}/dry-run", response_class=HTMLResponse)
def start_dry_run(request: Request, job_id: str):
    if job_id not in _dry_runs:
        _dry_runs.add(job_id)
        threading.Thread(target=_dry_run_thread, args=(job_id,), daemon=True).start()
    return _kit(request, job_id)


@app.get("/runs", response_class=HTMLResponse)
def runs(request: Request):
    with db.connect() as con:
        apps = db.list_applications(con)
        nightly = db.last_nightly(con)
    return templates.TemplateResponse(request, "runs.html", _ctx(request, status="runs", apps=apps, nightly=nightly))


@app.get("/screens/{name}")
def screenshot(name: str):
    from ..apply.browser import SHOTS
    p = SHOTS / name
    if "/" in name or ".." in name or not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/png")


@app.post("/add")
def add_job(url: str = Form(...), title: str = Form(""), company: str = Form(""), location: str = Form("")):
    from urllib.parse import quote
    from ..add_link import add
    try:
        _, message = add(url, title, company, location)
        return RedirectResponse(f"/jobs?status=new&msg={quote(message)}", status_code=303)
    except ValueError as e:
        return RedirectResponse(f"/jobs?status=new&err={quote(str(e))}", status_code=303)
