"""Add a job you found yourself (LinkedIn, a company site, a friend's link) to the inbox.

Greenhouse, Lever and Ashby links are read automatically (and can be auto-applied).
Anything else, LinkedIn included, needs the title and company typed in, and you apply yourself."""
import asyncio
import hashlib
import re

import httpx

from . import db
from .filters import Filters
from .sources import Job, UA, strip_html


def _greenhouse(url):
    m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/jobs/(\d+)", url) or \
        re.search(r"greenhouse\.io/embed/job_app\?for=([\w-]+)&token=(\d+)", url)
    return (m.group(1), m.group(2)) if m else None


async def _from_ats(url: str) -> Job | None:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers={"User-Agent": UA}) as c:
        gh = _greenhouse(url)
        if gh:
            board, jid = gh
            d = (await c.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{jid}")).raise_for_status().json()
            loc = (d.get("location") or {}).get("name", "")
            return Job("greenhouse", str(d["id"]), board.capitalize(), "B", d["title"],
                       [s.strip() for s in loc.split(";") if s.strip()], d["absolute_url"], strip_html(d.get("content")),
                       (d.get("first_published") or d.get("updated_at") or "")[:10] or None, "remote" in loc.lower(),
                       {"board": board, "added": True})
        m = re.search(r"jobs\.lever\.co/([\w-]+)/([0-9a-f-]{36})", url)
        if m:
            board, pid = m.groups()
            p = (await c.get(f"https://api.lever.co/v0/postings/{board}/{pid}")).raise_for_status().json()
            cats = p.get("categories") or {}
            return Job("lever", p["id"], board.capitalize(), "B", p["text"],
                       cats.get("allLocations") or [cats.get("location") or ""], p["hostedUrl"],
                       p.get("descriptionPlain", ""), None, p.get("workplaceType") == "remote",
                       {"board": board, "added": True})
        m = re.search(r"jobs\.ashbyhq\.com/([\w.-]+)/([0-9a-f-]{36})", url)
        if m:
            board, jid = m.groups()
            jobs = (await c.get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")).raise_for_status().json()["jobs"]
            j = next((x for x in jobs if x["id"] == jid), None)
            if j:
                return Job("ashby", j["id"], board.capitalize(), "B", j["title"].strip(),
                           [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []],
                           j["jobUrl"], j.get("descriptionPlain", ""), (j.get("publishedAt") or "")[:10] or None,
                           bool(j.get("isRemote")), {"board": board, "added": True})
    return None


def add(url: str, title: str = "", company: str = "", location: str = "") -> tuple[str, str]:
    """Returns (job id, message)."""
    url = url.strip()
    if not re.match(r"https?://", url):
        raise ValueError("Paste the full link, starting with https://")
    job = None
    try:
        job = asyncio.run(_from_ats(url))
    except httpx.HTTPError:
        job = None
    if job is None:
        if not (title.strip() and company.strip()):
            raise ValueError("This site can't be read automatically (LinkedIn can't). Type the job title and company too.")
        clean = re.sub(r"[?#].*$", "", url) if "linkedin.com" in url else url
        jid = hashlib.sha1(clean.encode()).hexdigest()[:12]
        job = Job("manual", jid, company.strip(), "A", title.strip(),
                  [location.strip()] if location.strip() else [], url, "", None,
                  "remote" in location.lower(), {"added": True})
    f = Filters()
    loc = f.location_match(job) or ("us_other" if not job.locations else None) or "elsewhere"
    with db.connect() as con:
        new = db.upsert(con, job, f.ai_match(job) or "added", loc, f.role(job.title))
        if not new:
            con.execute("UPDATE jobs SET status='new' WHERE id=? AND status='rejected'", (job.id,))
    how = "auto-apply" if job.tier == "B" else "you apply"
    return job.id, f"Added {job.company}: {job.title} ({how})." if new else f"Already in your list: {job.company}: {job.title}."
