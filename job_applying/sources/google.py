import json
import re
from datetime import datetime, timezone

import httpx

from . import Job, UA, strip_html

URL = "https://www.google.com/about/careers/applications/jobs/results"
DATA = re.compile(r"AF_initDataCallback\(\{key: 'ds:1', hash: '\d+', data:(.*?), sideChannel: \{\}\}\);</script>", re.S)
LOCATIONS = ["Cambridge, MA, USA", "Boston, MA, USA", "United States"]


def _txt(x):
    return x[1] if isinstance(x, list) and len(x) > 1 else ""


async def fetch(client: httpx.AsyncClient, is_intern, **_) -> list[Job]:
    seen: dict[str, Job] = {}
    for loc in LOCATIONS:
        for page in range(1, 30):
            r = await client.get(URL, headers={"User-Agent": UA}, params={
                "target_level": "INTERN_AND_APPRENTICE", "location": loc, "page": page})
            r.raise_for_status()
            m = DATA.search(r.text)
            rows = (json.loads(m.group(1))[0] if m else None) or []
            for j in rows:
                jid, title = str(j[0]), j[1]
                if jid in seen or not is_intern(title):
                    continue
                ts = (j[12] or [None])[0] if len(j) > 12 else None
                seen[jid] = Job(
                    source="google", external_id=jid, company="Google", tier="A", title=title,
                    locations=[l[0] for l in (j[9] or [])],
                    url=f"{URL}/{jid}",
                    description=strip_html(" ".join(_txt(j[i]) for i in (3, 4, 10, 19) if len(j) > i)),
                    posted_at=datetime.fromtimestamp(ts, timezone.utc).date().isoformat() if ts else None,
                )
            if len(rows) < 20:
                break
    return list(seen.values())
