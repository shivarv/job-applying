import asyncio

import httpx

from . import Job, strip_html

API = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"


async def fetch(client: httpx.AsyncClient, token: str, is_intern) -> list[Job]:
    r = await client.get(API.format(token=token))
    r.raise_for_status()
    listing = [j for j in r.json().get("jobs", []) if is_intern(j["title"])]

    async def detail(j):
        d = await client.get(f"{API.format(token=token)}/{j['id']}")
        content = d.json().get("content", "") if d.status_code == 200 else ""
        loc = (j.get("location") or {}).get("name", "")
        return Job(
            source="greenhouse", external_id=str(j["id"]), company=token.capitalize(), tier="B",
            title=j["title"].strip(), locations=[s.strip() for s in loc.split(";") if s.strip()],
            url=j["absolute_url"], description=strip_html(content),
            posted_at=(j.get("first_published") or j.get("updated_at") or "")[:10] or None,
            remote="remote" in loc.lower(), extra={"board": token},
        )

    return list(await asyncio.gather(*(detail(j) for j in listing)))
