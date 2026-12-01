"""Decide whether a job is an AI/ML internship near Boston (or remote/US-wide)."""
import re

US_STATES = ("alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho "
             "illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota "
             "mississippi missouri montana nebraska nevada ohio oklahoma oregon pennsylvania tennessee texas utah "
             "vermont virginia wisconsin wyoming").split() + ["new hampshire", "new jersey", "new mexico", "new york",
             "north carolina", "north dakota", "rhode island", "south carolina", "south dakota", "west virginia",
             "washington", "district of columbia", "washington d.c", "washington, d.c"]
US_ABBR = ("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH "
           "OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC").split()
US_CITIES = ("seattle", "san francisco", "new york city", "nyc", "mountain view", "sunnyvale", "palo alto", "menlo park",
             "san jose", "santa clara", "cupertino", "redmond", "bellevue", "kirkland", "austin", "chicago", "los angeles",
             "san diego", "pittsburgh", "atlanta", "denver", "boulder", "arlington", "herndon", "raleigh", "durham",
             "portland", "salt lake", "miami", "dallas", "houston", "philadelphia", "detroit", "ann arbor", "madison",
             "minneapolis", "columbus", "phoenix", "irvine", "redwood city", "foster city", "san mateo", "oakland",
             "berkeley", "south san francisco", "jersey city", "hillsboro", "folsom", "santa monica", "culver city")
NOT_US = ("canada", "toronto", "ontario", "vancouver", "montreal", "quebec", "waterloo", ", on,", ", bc,", "mexico city",
          "united kingdom", "london", "india", "ireland", "dublin", "germany", "poland", "china", "singapore", "japan",
          "brazil", "israel", "remote (canada)", "emea", "apac")
_ABBR_RE = re.compile(r"(?:,|\b\w{2},)\s*(" + "|".join(US_ABBR) + r")\b(?!\s*,\s*ca(?:nada)?\b)")


def is_us(loc: str) -> bool:
    l = loc.lower().strip()
    if any(k in l for k in NOT_US) or re.search(r",\s*on\s*,?\s*ca\b", l):
        return False
    if any(k in l for k in ("united states", "usa", "u.s.", ", us", "us,", "us-", "us ")) or l in ("us", "remote, us"):
        return True
    if any(st in l for st in US_STATES) or any(c in l for c in US_CITIES):
        return True
    return bool(_ABBR_RE.search(loc))

from .config import settings
from .sources import Job


def _word_patterns(words: list[str]) -> re.Pattern:
    if not words:
        return re.compile("")
    parts = []
    for w in words:
        w = w.lower().strip()
        prefix = w.endswith("*")
        parts.append(r"\b" + re.escape(w.rstrip("*")) + ("" if prefix else r"\b"))
    return re.compile("|".join(parts), re.I)


class Filters:
    def __init__(self, cfg: dict | None = None):
        cfg = cfg or settings()
        self.cfg = cfg
        self.intern_re = _word_patterns(cfg["intern_keywords"])
        self.ai_re = _word_patterns(cfg["ai_keywords"])
        self.tech_re = _word_patterns(cfg.get("tech_title_keywords", []))
        self.exclude_re = _word_patterns(cfg.get("exclude_title_keywords", []))
        self.other_level_re = _word_patterns(cfg.get("exclude_levels", []))
        self.my_level_re = _word_patterns(cfg.get("my_level_keywords", []))
        self.roles = [(r["key"], _word_patterns(r["keywords"])) for r in cfg.get("roles", [])]
        self.default_role = cfg.get("default_role", "agentic-ai")
        self.boston = [b.lower() for b in cfg["boston_area"]]

    def is_intern(self, title: str) -> bool:
        return bool(self.intern_re.search(title))

    def level_ok(self, title: str) -> bool:
        """False for titles meant only for another degree level (e.g. 'PhD' for a Masters student)."""
        if self.exclude_re.pattern and self.exclude_re.search(title):
            return False
        if not self.other_level_re.pattern or not self.other_level_re.search(title):
            return True
        return bool(self.my_level_re.pattern and self.my_level_re.search(title))

    def role(self, title: str) -> str:
        for key, rx in self.roles:
            if rx.search(title):
                return key
        return self.default_role

    def ai_match(self, job: Job) -> str | None:
        """'title' if the title is AI/ML, 'description' if the description mentions it a lot."""
        if self.ai_re.search(job.title):
            return "title"
        if self.tech_re.search(job.title) and len(self.ai_re.findall(job.description or "")) >= 3:
            return "description"
        return None

    def location_match(self, job: Job) -> str | None:
        """'boston', 'remote' or 'us' (best one wins)."""
        locs = [l.lower() for l in job.locations]
        if any(b in l for l in locs for b in self.boston):
            return "boston"
        us = lambda l: any(k in l for k in ("united states", "usa", ", us", "us,", "us-", "u.s."))
        if self.cfg.get("keep_remote_us") and (job.remote or any("remote" in l for l in locs)):
            if any(us(l) or l.strip() == "remote" for l in locs) or not locs:
                return "remote"
        if self.cfg.get("keep_us_wide") and any(l.strip() in ("united states", "united states of america", "usa", "us")
                                                for l in locs):
            return "us"
        if self.cfg.get("keep_us_any") and any(is_us(l) for l in job.locations):
            return "us_other"
        return None
