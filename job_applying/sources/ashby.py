import httpx

from . import Job


async def fetch(client: httpx.AsyncClient, token: str, is_intern) -> list[Job]:
    r = await client.get(f"https://api.ashbyhq.com/posting-api/job-board/{token}")
    r.raise_for_status()
    out = []
    for j in r.json().get("jobs", []):
        if not (is_intern(j["title"]) or j.get("employmentType") == "Intern"):
            continue
        locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        out.append(Job(
            source="ashby", external_id=j["id"], company=token.capitalize(), tier="B",
            title=j["title"].strip(), locations=[l for l in locs if l], url=j["jobUrl"],
            description=j.get("descriptionPlain", ""),
            posted_at=(j.get("publishedAt") or "")[:10] or None,
            remote=bool(j.get("isRemote")), extra={"board": token},
        ))
    return out
