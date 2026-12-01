"""Open a job's application form in Chrome, read every question, and fill what we have answers for.

DRY RUN ONLY in this phase: the form is filled and screenshotted, never submitted."""
import json
import re
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

from .. import answers, cover, db
from ..config import DATA_DIR, chosen_resume, profile, resumes_dir
from ..sources import UA

SHOTS = DATA_DIR / "screenshots"

# Reads every visible question on the page. Tags elements with data-ja=<n> so Python can act on them.
EXTRACT = r"""
() => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return (r.width > 0 || r.height > 0 || e.type === 'file' || e.type === 'radio' || e.type === 'checkbox')
           && s.visibility !== 'hidden' && s.display !== 'none'; };
  const clean = t => (t || '').replace(/\s+/g, ' ').replace(/\s*[*✱]\s*$/, '').trim();
  const starred = t => /[*✱]\s*$/.test((t || '').split('\n')[0].trim()) || /[*✱]\s*$/.test((t || '').trim());
  // required shown only by a CSS class on the label (Ashby)
  const reqClass = el => !!el && /(^|[_\s-])required/i.test(typeof el.className === 'string' ? el.className : '');
  const markedRequired = e => {
    if (e.labels && e.labels[0] && reqClass(e.labels[0])) return true;
    const box = e.closest('fieldset, [class*="fieldEntry"], .application-question');
    return !!(box && [...box.querySelectorAll('label, legend')].some(l => !l.contains(e) && reqClass(l)));
  };
  // returns the raw label text (before cleaning) so a trailing * can mark the question required
  const rawLabelOf = e => {
    if (e.labels && e.labels[0] && e.labels[0].innerText.trim()) return e.labels[0].innerText;
    const al = e.getAttribute('aria-label'); if (al) return al;
    const lb = e.getAttribute('aria-labelledby');
    if (lb) { const t = lb.split(' ').map(id => (document.getElementById(id)||{}).innerText || '').join(' '); if (t.trim()) return t; }
    let a = e.parentElement;
    for (let i = 0; i < 6 && a; i++, a = a.parentElement) {
      const lab = a.querySelector(':scope > label, :scope > legend, :scope > .application-label, :scope > div > .text, [class*="label"]');
      if (lab && lab.innerText.trim()) return lab.innerText.split('\n')[0];
    }
    return '';
  };
  const rawGroupLabel = (inputs) => {
    let a = inputs[0].parentElement;
    while (a && !inputs.every(i => a.contains(i))) a = a.parentElement;
    const optText = new Set(inputs.map(i => clean(i.labels && i.labels[0] ? i.labels[0].innerText : '')));
    for (let i = 0; i < 5 && a; i++, a = a.parentElement) {
      const lg = a.querySelector('legend, .application-label, label:not(:has(input))');
      if (lg && clean(lg.innerText) && !optText.has(clean(lg.innerText))) return lg.innerText.split('\n')[0];
    }
    return '';
  };
  const esc = v => v.replace(/\\/g, '\\\\').replace(/"/g, '\\"');
  const stable = e => {
    if (e.id) return `[id="${esc(e.id)}"]`;
    if (e.name) { const same = document.querySelectorAll(`[name="${esc(e.name)}"]`);
      return same.length === 1 ? `[name="${esc(e.name)}"]` : null; }
    return null;
  };
  const out = []; let n = 0;
  const groups = {};
  for (const e of document.querySelectorAll('input, select, textarea')) {
    const t = (e.type || '').toLowerCase();
    if (['hidden', 'submit', 'button', 'search', 'image', 'reset'].includes(t)) continue;
    if ((e.name || '').startsWith('g-recaptcha') || (e.name || '').startsWith('h-captcha')) continue;
    if (!vis(e) && t !== 'file') continue;
    if (t === 'radio' || (t === 'checkbox' && e.name && document.querySelectorAll(`input[type=checkbox][name="${CSS.escape(e.name)}"]`).length > 1)) {
      (groups[e.name || e.id] ||= []).push(e); continue;
    }
    // dropdown widgets add a nameless hidden "required" input next to the real one: skip it
    if (!e.id && !e.name && e.tagName === 'INPUT' && t === 'text' && e.getAttribute('role') !== 'combobox') continue;
    const raw = t === 'checkbox' ? ((e.labels && e.labels[0] ? e.labels[0].innerText : '') || rawLabelOf(e)) : rawLabelOf(e);
    const label = clean(raw);
    const required = e.required || e.getAttribute('aria-required') === 'true' || starred(raw) || markedRequired(e);
    if (!label && t !== 'file') continue;
    const id = n++; e.setAttribute('data-ja', id);
    let kind = e.tagName === 'SELECT' ? 'select' : e.tagName === 'TEXTAREA' ? 'textarea'
             : e.getAttribute('role') === 'combobox' ? 'combobox' : t === 'file' ? 'file' : t === 'checkbox' ? 'checkbox' : 'text';
    const options = kind === 'select' ? [...e.options].map(o => clean(o.text)).filter(x => x && !/^(select|choose|--)/i.test(x)) : [];
    out.push({ja: String(id), sel: stable(e) || `[data-ja="${id}"]`, kind, label, required, name: e.name || e.id || '', options});
  }
  for (const [name, inputs] of Object.entries(groups)) {
    const id = n++;
    inputs.forEach((e, i) => e.setAttribute('data-ja', `${id}-${i}`));
    const graw = rawGroupLabel(inputs);
    out.push({ja: String(id), opt_sels: inputs.map((e, i) => stable(e) || `[data-ja="${id}-${i}"]`), kind: inputs[0].type === 'radio' ? 'radio' : 'checkboxes', label: clean(graw),
              required: inputs.some(e => e.required || e.getAttribute('aria-required') === 'true') || starred(graw) || markedRequired(inputs[0]),
              name, options: inputs.map(e => clean(e.labels && e.labels[0] ? e.labels[0].innerText : e.value))});
  }
  return out;
}
"""

KIND_TO_TYPE = {"text": "input_text", "textarea": "textarea", "file": "input_file", "checkbox": "checkbox",
                "select": "multi_value_single_select", "combobox": "multi_value_single_select",
                "radio": "multi_value_single_select", "checkboxes": "multi_value_multi_select"}


def form_url(job: dict) -> str:
    if job["source"] == "greenhouse":
        gh_id = job["id"].rsplit(":", 1)[1]
        return f"https://job-boards.greenhouse.io/embed/job_app?for={job['extra'].get('board')}&token={gh_id}"
    if job["source"] == "lever":
        return job["url"].rstrip("/") + "/apply"
    if job["source"] == "ashby":
        return job["url"].rstrip("/") + "/application"
    raise ValueError(f"{job['source']} jobs are applied to by you, not automatically")


def _open(page: Page, url: str):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    for t in ("Apply for this job", "Apply Now", "Apply"):
        b = page.get_by_role("button", name=t, exact=True)
        if b.count() and b.first.is_visible():
            b.first.click(); page.wait_for_timeout(2500); break


def _combobox_options(page: Page, el) -> list[str]:
    try:
        el.click(); page.wait_for_timeout(500)
        opts = page.locator("[role=option]:visible").all_inner_texts()[:80]
        page.keyboard.press("Escape")
        return [o.strip() for o in opts if o.strip()]
    except Exception:
        return []


def read_form(page: Page) -> list[dict]:
    fields = page.evaluate(EXTRACT)
    prof = profile()
    for f in fields:
        if f["kind"] == "combobox" and not answers.standard(f["label"], f["name"], f["kind"], [], prof):
            f["options"] = _combobox_options(page, page.locator(f["sel"]).first)
    return fields


def _choose(options: list[str], answer: str) -> int | None:
    a = answer.strip().lower()
    for i, o in enumerate(options):
        if o.strip().lower() == a:
            return i
    for i, o in enumerate(options):
        if a and (o.lower().startswith(a) or a in o.lower()):
            return i
    return None


def _fill(page: Page, f: dict, answer: str, files: dict) -> str | None:
    """Fill one field. Returns an error string, or None if it worked."""
    sel = f.get("sel") or f'[data-ja="{f["ja"]}"]'
    k = f["kind"]
    opt = lambda i: page.locator((f.get("opt_sels") or [])[i] if f.get("opt_sels") else f'[data-ja="{f["ja"]}-{i}"]').first
    if k == "file":
        path = files.get(answer)
        if not path:
            return f"no {answer} file"
        page.locator(sel).first.set_input_files(str(path)); page.wait_for_timeout(1500); return None
    if k in ("text", "textarea"):
        page.locator(sel).first.fill(answer); return None
    if k == "select":
        i = _choose(f["options"], answer)
        if i is None:
            return f"'{answer}' is not an option"
        page.locator(sel).first.select_option(label=f["options"][i]); return None
    if k == "combobox":
        el = page.locator(sel).first
        el.click(); el.fill(""); el.type(answer.split(",")[0], delay=40); page.wait_for_timeout(1500)
        opts = page.locator("[role=option]:visible")
        texts = opts.all_inner_texts()
        i = _choose(texts, answer)
        if i is None and texts:
            i = _choose(texts, answer.split(",")[0])
        if i is None:
            page.keyboard.press("Escape"); return f"no option matching '{answer}'"
        opts.nth(i).click(); page.wait_for_timeout(300); return None
    if k == "radio":
        i = _choose(f["options"], answer)
        if i is None:
            return f"'{answer}' is not an option"
        opt(i).check(force=True); return None
    if k == "checkboxes":
        for part in [p.strip() for p in answer.split(";") if p.strip()]:
            i = _choose(f["options"], part)
            if i is None:
                return f"'{part}' is not an option"
            opt(i).check(force=True)
        return None
    if k == "checkbox":
        if answer.strip().lower() in ("yes", "true", "checked", "agree", "i agree"):
            page.locator(sel).first.check(force=True)
        return None
    return f"unknown field type {k}"


def dry_run(job_id: str, headless: bool = True) -> dict:
    """Fill the form for one approved job without submitting. Saves the questions and a screenshot."""
    with db.connect() as con:
        job = db.get_job(con, job_id)
    if not job:
        raise ValueError(job_id)
    SHOTS.mkdir(parents=True, exist_ok=True)
    name = chosen_resume(job)
    files = {"resume": resumes_dir() / name} if name else {}
    if job["why_company"]:
        files["cover letter"] = cover.render(job)

    result = {"job_id": job_id, "mode": "dry_run", "filled": [], "missing": [], "errors": [], "suggested": []}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    shot = SHOTS / f"{re.sub(r'[^a-z0-9]+', '-', job_id.lower())}-{stamp}.png"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=headless)
        page = browser.new_page(user_agent=UA, viewport={"width": 1280, "height": 1000})
        page.set_default_timeout(8000)
        try:
            _open(page, form_url(job))
            fields = read_form(page)
            form = [{"label": f["label"], "required": f["required"], "name": f["name"],
                     "type": KIND_TO_TYPE[f["kind"]], "options": f["options"], "ja": f["ja"], "kind": f["kind"],
                     "sel": f.get("sel"), "opt_sels": f.get("opt_sels")}
                    for f in fields if (f["label"] or f["kind"] == "file") and not (
                        # e.g. Ashby's "autofill from resume" box: an extra, optional file input
                        f["kind"] == "file" and not f["required"]
                        and not answers.standard(f["label"], f["name"], "file", [], {}))]
            with db.connect() as con:
                con.execute("UPDATE jobs SET form_json=? WHERE id=?",
                            (json.dumps([{k: v for k, v in q.items() if k not in ("ja", "kind", "sel", "opt_sels")} for q in form]), job_id))
                rows = answers.resolve(con, form, job)
            for r in rows:
                if r["source"] in ("profile", "file", "saved") and r["answer"]:
                    if r["kind"] == "file" and r["answer"] not in files:
                        if r["required"]:
                            result["missing"].append(r["label"] or "file")
                        continue
                    try:
                        err = _fill(page, r, r["answer"], files)
                    except Exception as e:
                        err = f"{type(e).__name__}: {str(e).splitlines()[0]}"[:160]
                    (result["errors"].append(f'{r["label"]}: {err}') if err else result["filled"].append(r["label"]))
                elif r["required"]:
                    (result["suggested"] if r["source"] == "suggested" else result["missing"]).append(r["label"])
            result["captcha"] = bool(page.locator("iframe[src*='recaptcha'], iframe[src*='hcaptcha'], "
                                                  "[name^='g-recaptcha'], [name^='h-captcha']").count())
            page.wait_for_timeout(800)
            page.screenshot(path=str(shot), full_page=True)
            result["screenshot"] = shot.name
        except Exception as e:
            result["errors"].append(f"{type(e).__name__}: {e}"[:300])
            try:
                page.screenshot(path=str(shot), full_page=True); result["screenshot"] = shot.name
            except Exception:
                pass
        finally:
            browser.close()
    # never submitted in this phase
    if result["errors"] and not result["filled"]:
        result["result"] = "failed"
    elif result["missing"] or result["suggested"] or result["errors"]:
        result["result"] = "needs_answers"
    else:
        result["result"] = "ready"
    with db.connect() as con:
        db.save_application(con, result)
    return result
