from datetime import datetime, timezone

import httpx

from . import Job, UA, strip_html

API = "https://explore.jobs.netflix.net/api/apply/v2/jobs"


async def fetch(client: httpx.AsyncClient, is_intern, **_) -> list[Job]:
    out: dict[str, Job] = {}
    for start in range(0, 500, 10):
        r = await client.get(API, headers={"User-Agent": UA}, params={
            "domain": "netflix.com", "query": "intern", "num": 10, "start": start})
        r.raise_for_status()
        rows = r.json().get("positions", [])
        for p in rows:
            if p["id"] in out or not is_intern(p["name"]):
                continue
            ts = p.get("t_create")
            out[str(p["id"])] = Job(
                source="netflix", external_id=str(p["id"]), company="Netflix", tier="A", title=p["name"],
                locations=[l.replace(",", ", ") for l in p.get("locations") or [p.get("location", "")]],
                url=p["canonicalPositionUrl"], description=strip_html(p.get("job_description")),
                posted_at=datetime.fromtimestamp(ts, timezone.utc).date().isoformat() if ts else None,
                remote=p.get("work_location_option") == "remote",
            )
        if len(rows) < 10:
            break
    return list(out.values())
