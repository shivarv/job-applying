"""Answer bank: answers you give once are reused for the same question on every later form.

Nothing is filled from a guess without your OK: profile-based guesses are shown as
"suggested" until you save them."""
import json
import re

import httpx

from . import db
from .config import profile

STANDARD = {  # Greenhouse field names filled straight from the profile / chosen files
    "first_name": "first_name", "last_name": "last_name", "email": "email", "phone": "phone",
}
FILE_FIELDS = {"resume", "resume_text", "cover_letter", "cover_letter_text"}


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


def suggest(label: str, options: list[str], prof: dict) -> str | None:
    """A profile-based guess for common questions. Shown to you as 'suggested', never auto-saved."""
    l = norm(label)
    pick = lambda *words: next((o for o in options if any(w in o.lower() for w in words)), None)
    if "linkedin" in l:
        return prof["linkedin"]
    if "github" in l:
        return prof["github"]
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
    if any(w in l for w in ("gender", "race", "ethnicity", "veteran", "disability", "hispanic", "sexual orientation")):
        return pick("decline", "don't wish", "do not wish", "prefer not") if options else None
    if "university" in l or "school" in l:
        return prof["school"] if not options else pick(prof["school"].lower())
    if "graduat" in l and not options:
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


def resolve(con, form: list[dict], job: dict) -> list[dict]:
    """For each question: where its answer comes from and whether you still need to answer it."""
    prof = profile()
    bank = {r["key"]: r["answer"] for r in con.execute("SELECT key, answer FROM answers")}
    rows = []
    for q in form:
        row = dict(q)
        if q["name"] in STANDARD:
            row.update(source="profile", answer=prof[STANDARD[q["name"]]])
        elif q["name"] in FILE_FIELDS:
            if q["name"].endswith("_text"):
                continue
            row.update(source="file", answer="resume" if q["name"] == "resume" else "cover letter")
        elif norm(q["label"]) in bank:
            row.update(source="saved", answer=bank[norm(q["label"])])
        else:
            s = suggest(q["label"], q.get("options", []), prof)
            row.update(source="suggested" if s else "missing", answer=s or "")
        row["key"] = norm(q["label"])
        rows.append(row)
    return rows


def ready(rows: list[dict]) -> bool:
    """Every required question has an answer you have confirmed (profile, file or saved)."""
    return all(r["source"] in ("profile", "file", "saved") for r in rows if r["required"])
