"""Fetch jobs from every source, filter them, and save matches."""
import asyncio
import json
import logging

import httpx

from . import db
from .config import companies
from .filters import Filters
from .sources import amazon, apple, ashby, google, greenhouse, lever, netflix, workday

log = logging.getLogger("fetch")
TIER_A = {"google": google, "amazon": amazon, "apple": apple, "netflix": netflix}
ATS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby}


async def _gather(filters: Filters):
    cfg = companies()
    tasks: dict[str, asyncio.Task] = {}
    limits = httpx.Limits(max_connections=12)
    async with httpx.AsyncClient(timeout=30, limits=limits, follow_redirects=True) as client:
        for c in cfg.get("tier_a", []):
            tasks[c["name"]] = TIER_A[c["source"]].fetch(client, is_intern=filters.is_intern)
        for site in cfg.get("workday", []):
            tasks[f"workday:{site['name'].lower()}"] = workday.fetch(client, site, filters.is_intern)
        for ats, tokens in (cfg.get("tier_b") or {}).items():
            for t in tokens:
                tasks[f"{ats}:{t}"] = ATS[ats].fetch(client, t, filters.is_intern)
        names = list(tasks)
        results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    return dict(zip(names, results))


def run() -> dict:
    filters = Filters()
    started = db.now()
    results = asyncio.run(_gather(filters))
    found = new = 0
    errors = {}
    per_source = {}
    kept_ids: set[str] = set()
    ok_sources: set[str] = set()
    with db.connect() as con:
        for name, res in results.items():
            if isinstance(res, Exception):
                errors[name] = f"{type(res).__name__}: {res}"[:200]
                log.warning("%s failed: %s", name, errors[name])
                continue
            kept = 0
            for job in res:
                if not filters.level_ok(job.title):
                    continue
                ai, loc = filters.ai_match(job), filters.location_match(job)
                if not (ai and loc):
                    continue
                kept += 1
                found += 1
                kept_ids.add(job.id)
                new += db.upsert(con, job, ai, loc, filters.role(job.title))
            per_source[name] = {"interns": len(res), "kept": kept}
            if res:  # an empty answer may be a temporary block: keep its inbox jobs
                ok_sources.add(name.lower())
        removed = db.drop_stale_new(con, kept_ids, ok_sources)
        con.execute("INSERT INTO fetch_runs (started, finished, found, new, errors) VALUES (?,?,?,?,?)",
                    (started, db.now(), found, new, json.dumps(errors)))
    return {"found": found, "new": new, "removed": removed, "errors": errors, "per_source": per_source}
