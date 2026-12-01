from datetime import datetime, timezone

import httpx

from . import Job


async def fetch(client: httpx.AsyncClient, token: str, is_intern) -> list[Job]:
    r = await client.get(f"https://api.lever.co/v0/postings/{token}", params={"mode": "json"})
    r.raise_for_status()
    out = []
    for p in r.json():
        cats = p.get("categories") or {}
        if not (is_intern(p["text"]) or "intern" in (cats.get("commitment") or "").lower()):
            continue
        locs = cats.get("allLocations") or [cats.get("location") or ""]
        created = p.get("createdAt")
        out.append(Job(
            source="lever", external_id=p["id"], company=token.capitalize(), tier="B",
            title=p["text"].strip(), locations=[l for l in locs if l], url=p["hostedUrl"],
            description=p.get("descriptionPlain", "") + " " + " ".join(
                l.get("content", "") for l in p.get("lists", [])),
            posted_at=datetime.fromtimestamp(created / 1000, timezone.utc).date().isoformat() if created else None,
            remote=(p.get("workplaceType") == "remote"), extra={"board": token},
        ))
    return out
