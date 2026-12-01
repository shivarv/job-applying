from datetime import datetime

import httpx

from . import Job, UA, strip_html

API = "https://www.amazon.jobs/en/search.json"
QUERIES = ["intern", "machine learning intern", "applied scientist intern", "data scientist intern", "co-op"]


def _date(s: str | None) -> str | None:
    try:
        return datetime.strptime(s, "%B %d, %Y").date().isoformat()
    except (TypeError, ValueError):
        return None


async def fetch(client: httpx.AsyncClient, is_intern, **_) -> list[Job]:
    seen: dict[str, Job] = {}
    for q in QUERIES:
        for offset in range(0, 1000, 100):
            r = await client.get(API, headers={"User-Agent": UA}, params={
                "base_query": q, "normalized_country_code[]": "USA",
                "result_limit": 100, "offset": offset, "sort": "recent"})
            r.raise_for_status()
            jobs = r.json().get("jobs", [])
            for j in jobs:
                if j["id_icims"] in seen or not is_intern(j["title"]):
                    continue
                seen[j["id_icims"]] = Job(
                    source="amazon", external_id=j["id_icims"], company="Amazon", tier="A",
                    title=j["title"].strip(), locations=[j.get("normalized_location") or j.get("location", "")],
                    url="https://www.amazon.jobs" + j["job_path"],
                    description=strip_html(" ".join(j.get(k) or "" for k in
                                           ("description", "basic_qualifications", "preferred_qualifications"))),
                    posted_at=_date(j.get("posted_date")),
                )
            if len(jobs) < 100:
                break
    return list(seen.values())
