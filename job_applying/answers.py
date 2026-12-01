"""Answer bank: answers you give once are reused for the same question on every later form.

Nothing is filled from a guess without your OK: profile-based guesses are shown as
"suggested" until you save them."""
import json
import re

import httpx

from . import db
from .config import profile



def norm(q: str) -> str:
    q = re.sub(r"<[^>]+>", " ", q or "").lower()
    q = re.sub(r"[^a-z0-9 ]+", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def all_answers(con) -> list[dict]:
    return [dict(r) for r in con.execute("SELECT * FROM answers ORDER BY question")]


def save(con, question: str, answer: str):
    con.execute("INSERT INTO answers (key, question, answer, updated) VALUES (?,?,?,?)"
                " ON CONFLICT(key) DO UPDATE SET answer=excluded.answer, question=excluded.question,"
                " updated=excluded.updated", (norm(question), question.strip(), answer.strip(), db.now()))


def delete(con, key: str):
    con.execute("DELETE FROM answers WHERE key=?", (key,))


DEMOGRAPHIC = ("gender", "race", "ethnicity", "veteran", "disability", "hispanic", "latino",
               "sexual orientation", "transgender", "pronoun")
DECLINE = ("decline", "don't wish", "do not wish", "dont wish", "prefer not", "choose not",
           "not to disclose", "not wish to answer", "i don't want")


def _pick(options: list[str], *words) -> str | None:
    return next((o for o in options if any(w in o.lower() for w in words)), None)


def standard(label: str, name: str, kind: str, options: list[str], prof: dict) -> tuple[str, str] | None:
    """Answers that come straight from your profile or files. Returns (answer, source)."""
    l, n = norm(label), (name or "").lower()
    if kind == "file":
        if "cover" in l or "cover" in n:
            return ("cover letter", "file")
        if any(w in l or w in n for w in ("resume", "cv", "attach")):
            return ("resume", "file")
        return None
    full = f"{prof['first_name']} {prof['last_name']}".strip()
    if n in ("first_name",) or l in ("first name", "first name preferred", "preferred first name", "legal first name"):
        return (prof["first_name"], "profile")
    if n in ("last_name",) or l in ("last name", "legal last name", "surname", "family name"):
        return (prof["last_name"], "profile")
    if n in ("name", "_systemfield_name") or l in ("name", "full name", "legal name", "your name"):
        return (full, "profile")
    if n in ("email", "_systemfield_email") or l in ("email", "email address", "e mail"):
        return (prof["email"], "profile")
    if n == "phone" or l in ("phone", "phone number", "mobile", "mobile phone", "telephone"):
        return (prof["phone"], "profile")
    if l == "country" or n == "country":
        return (prof["country"], "profile")
    if l in ("location city", "location", "current location", "city", "where are you located") or \
            n in ("candidate-location", "location", "currentlocation"):
        return (f"{prof['city']}, {prof['state']}", "profile")
    if "linkedin" in l or "linkedin" in n:
        return (prof["linkedin"], "profile")
    if "github" in l or "github" in n:
        return (prof["github"], "profile")
    if any(w in l for w in DEMOGRAPHIC):
        if options:
            o = _pick(options, *DECLINE)
            return (o, "profile") if o else None
        return None
    return None


def suggest(label: str, options: list[str], prof: dict) -> str | None:
    """A profile-based guess for common questions. Shown to you as 'suggested', never auto-saved."""
    l = norm(label)
    pick = lambda *words: next((o for o in options if any(w in o.lower() for w in words)), None)
    if l in ("website", "portfolio", "personal website") or "website" in l:
        return prof["website"] or prof["github"]
    if "sponsorship" in l and ("require" in l or "need" in l):
        if options:
            return pick("no") if prof["needs_sponsorship"].lower().startswith("n") else pick("yes")
        return "N/A" if prof["needs_sponsorship"].lower().startswith("n") else None
    if "authorized" in l and "work" in l:
        return pick("yes") if prof["work_authorized_us"].lower().startswith("y") else pick("no")
    if ("state" in l and ("reside" in l or "live" in l)) and options:
        return pick(prof["state"].lower())
    if "university" in l or "school" in l:
        return prof["school"] if not options else pick(prof["school"].lower())
    if "graduat" in l:
        m = re.search(r"([A-Za-z]+)\s+(\d{4})", prof["graduation"])
        if m and "year" in l:
            return (pick(m.group(2)) if options else m.group(2))
        if m and "month" in l:
            import calendar
            full = next((n for n in calendar.month_name if n and n.lower().startswith(m.group(1).lower()[:3])), m.group(1))
            return (pick(full.lower(), m.group(1).lower()) if options else full)
        if not options:
            return prof["graduation"]
    return None


# ---------- form questions per job ----------

async def _greenhouse_questions(board: str, gh_id: str) -> list[dict]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{gh_id}"
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(url, params={"questions": "true"})
        r.raise_for_status()
        d = r.json()
    out = []
    for q in d.get("questions", []):
        f = q["fields"][0]
        out.append({"label": re.sub(r"\s+", " ", q["label"]).strip(), "required": bool(q.get("required")),
                    "name": f["name"], "type": f["type"],
                    "options": [v["label"] for v in f.get("values", [])]})
    for q in d.get("location_questions", []) or []:
        f = (q.get("fields") or [{}])[0]
        out.append({"label": q.get("label", "Location"), "required": bool(q.get("required")),
                    "name": f.get("name", "location"), "type": f.get("type", "input_text"), "options": []})
    for section in d.get("demographic_questions", {}).get("questions", []) if isinstance(
            d.get("demographic_questions"), dict) else []:
        out.append({"label": section.get("label", ""), "required": False, "name": f"demo_{section.get('id')}",
                    "type": "multi_value_single_select",
                    "options": [a.get("label", "") for a in section.get("answer_options", [])], "demographic": True})
    return out


def load_form(con, job: dict, refresh: bool = False) -> list[dict] | None:
    """Questions on this job's application form, or None if the form can only be read in the browser."""
    if job["form_json"] and not refresh:
        return json.loads(job["form_json"])
    if job["source"] != "greenhouse":
        return None
    import asyncio
    gh_id = job["id"].rsplit(":", 1)[1]
    qs = asyncio.run(_greenhouse_questions(job["extra"].get("board") or job["company"].lower(), gh_id))
    con.execute("UPDATE jobs SET form_json=? WHERE id=?", (json.dumps(qs), job["id"]))
    return qs


def resolve(con, form: list[dict], job: dict | None = None) -> list[dict]:
    """For each question: its answer and where it comes from.
    source: profile | file | saved (all filled automatically) | suggested (needs Confirm) | missing."""
    prof = profile()
    bank = {r["key"]: r["answer"] for r in con.execute("SELECT key, answer FROM answers")}
    rows, seen = [], set()
    for q in form:
        if q["name"] in ("resume_text", "cover_letter_text"):
            continue
        kind = "file" if q["type"] == "input_file" else q["type"]
        row = dict(q, key=norm(q["label"]))
        if (row["key"], q["name"]) in seen:
            continue
        seen.add((row["key"], q["name"]))
        std = standard(q["label"], q["name"], kind, q.get("options", []), prof)
        if std and std[0]:
            row.update(answer=std[0], source=std[1])
        elif row["key"] in bank:
            row.update(answer=bank[row["key"]], source="saved")
        else:
            s_ = suggest(q["label"], q.get("options", []), prof)
            row.update(source="suggested" if s_ else "missing", answer=s_ or "")
        rows.append(row)
    return rows


def ready(rows: list[dict]) -> bool:
    """Every required question has an answer you have confirmed (profile, file or saved)."""
    return all(r["source"] in ("profile", "file", "saved") for r in rows if r["required"])
