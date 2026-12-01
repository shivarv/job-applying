"""Workday career sites (NVIDIA, Adobe, Intel, State Street, ...). Applying needs a Workday
account, so these are 'you apply' jobs like FAANG."""
import asyncio
import random
import re

import httpx

from . import UA, Job, strip_html
from ..filters import NOT_US

PAGE = 20
MAX_PAGES = 40
_SEM = asyncio.Semaphore(2)   # shared by all Workday sites: they rate-limit per visitor


async def _req(client, method, url, **kw):
    for attempt in range(5):
        async with _SEM:
            r = await client.request(method, url, **kw)
            await asyncio.sleep(0.4)
        if r.status_code != 429:
            r.raise_for_status()
            return r
        await asyncio.sleep(4 * (attempt + 1) + random.random() * 2)
    r.raise_for_status()


async def fetch(client: httpx.AsyncClient, site: dict, is_intern) -> list[Job]:
    host, tenant, sid = site["host"], site["tenant"], site["site"]
    api = f"https://{host}/wday/cxs/{tenant}/{sid}"
    hj = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": UA}

    postings: dict[str, dict] = {}
    for text in ("intern", "co-op"):
        dry = 0
        for n in range(MAX_PAGES):
            r = await _req(client, "POST", f"{api}/jobs", headers=hj, json={
                "appliedFacets": {}, "limit": PAGE, "offset": n * PAGE, "searchText": text})
            rows = r.json().get("jobPostings", [])
            hits = [j for j in rows if is_intern(j["title"])]
            for j in hits:
                loc = j.get("locationsText", "")
                # skip only postings that are clearly outside the US; the rest get a detail check
                if not any(k in loc.lower() for k in NOT_US):
                    postings[j["externalPath"]] = j
            # results are by relevance: two pages in a row without internships means we're done
            dry = 0 if hits else dry + 1
            if len(rows) < PAGE or dry >= 2:
                break

    async def detail(path, j):
        try:
            r = await _req(client, "GET", api + path, headers={"Accept": "application/json", "User-Agent": UA})
        except httpx.HTTPError:
            return None
        d = r.json().get("jobPostingInfo", {})
        locs = [d.get("location") or j.get("locationsText", "")] + list(d.get("additionalLocations") or [])
        return Job(
            source="workday", external_id=d.get("jobReqId") or path.rsplit("_", 1)[-1], company=site["name"],
            tier="A", title=d.get("title") or j["title"], locations=[l for l in locs if l],
            url=d.get("externalUrl") or f"https://{host}/{sid}{path}",
            description=strip_html(d.get("jobDescription")), posted_at=d.get("startDate"),
            remote="remote" in " ".join(locs).lower(), extra={"workday": f"{host}|{tenant}|{sid}"},
        )

    jobs = await asyncio.gather(*(detail(p, j) for p, j in postings.items()))
    return [j for j in jobs if j]
