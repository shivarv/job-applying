import json
import re
from datetime import datetime

import httpx

from . import Job, UA

URL = "https://jobs.apple.com/en-us/search"
DATA = re.compile(r'__staticRouterHydrationData = JSON.parse\((".*?")\);', re.S)


async def fetch(client: httpx.AsyncClient, is_intern, **_) -> list[Job]:
    seen: dict[str, Job] = {}
    for page in range(1, 30):
        r = await client.get(URL, headers={"User-Agent": UA}, params={
            "team": "internships-STDNT-INTRN", "location": "united-states-USA", "page": page})
        r.raise_for_status()
        m = DATA.search(r.text)
        if not m:
            break
        rows = json.loads(json.loads(m.group(1)))["loaderData"]["search"]["searchResults"]
        for j in rows:
            key = j["reqId"]
            if key in seen or not is_intern(j["postingTitle"]):
                continue
            locs = [l.get("name") for l in j.get("locations") or []]
            seen[key] = Job(
                source="apple", external_id=key, company="Apple", tier="A", title=j["postingTitle"],
                locations=[("United States" if l == "United States" else f"{l}, USA") for l in locs if l],
                url=f"https://jobs.apple.com/en-us/details/{j['positionId']}/{j['transformedPostingTitle']}",
                description=j.get("jobSummary", ""),
                posted_at=(j.get("postDateInGMT") or "")[:10] or None,
            )
        if len(rows) < 20:
            break
    return list(seen.values())
