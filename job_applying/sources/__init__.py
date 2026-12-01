from dataclasses import dataclass, field
import html
import re

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)


@dataclass
class Job:
    source: str          # greenhouse, lever, ashby, google, amazon, apple, netflix
    external_id: str
    company: str
    tier: str            # "A" or "B"
    title: str
    locations: list[str]
    url: str
    description: str = ""
    posted_at: str | None = None   # ISO date
    remote: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        return f"{self.source}:{self.company.lower()}:{self.external_id}"


_TAG = re.compile(r"<[^>]+>")


def strip_html(s: str | None) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", html.unescape(s)))).strip()
