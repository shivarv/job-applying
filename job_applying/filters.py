"""Decide whether a job is an AI/ML internship near Boston (or remote/US-wide)."""
import re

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
        return None
