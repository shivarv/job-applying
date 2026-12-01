# Job Applying: Plan (draft, needs your approval)

## Goal
1. **Find** AI engineer jobs every day.
2. **Store** them in one place with a status.
3. **Review** them in a web UI. Each job shows the **suggested resume** and the reason. Approve, reject, or change the resume.
4. **Apply** to approved jobs automatically **every night**, then report what happened.

## Flow
```
nightly job ─▶ fetch jobs ─▶ filter + score ─▶ DB (status: new)
                                                   │
                         you, in the UI ◀──────────┘
                         approve / reject / pick resume / edit answers
                                                   │
nightly job ─▶ apply to "approved" ─▶ applied | failed | needs_manual
                                                   │
                         morning summary in the UI (+ optional email)
```

## 1. Job sources
Use only legitimate public sources. No scraping of sites that ban bots.

| Source | How | Notes |
|---|---|---|
| Greenhouse boards | public JSON API `boards-api.greenhouse.io/v1/boards/<co>/jobs` | Used by most AI startups (Anthropic, Scale, etc.) |
| Lever boards | `api.lever.co/v0/postings/<co>` | |
| Ashby boards | `api.ashbyhq.com/posting-api/job-board/<co>` | OpenAI, many newer labs |
| Optional aggregators | Adzuna API, RemoteOK, HN "Who's Hiring" | Useful for wider coverage |
| **LinkedIn / Indeed** | **excluded from auto-apply** | Their terms ban automation and they use bot detection. They can be added as "link only" jobs that you apply to yourself |

Seed list: `companies.yaml`, about 100 AI companies to start, and you can edit it.

**Filter:** title matches *AI / ML / LLM / Applied Scientist / GenAI / Machine Learning Engineer*. Location, remote, and intern or full-time come from `config.yaml`. Duplicates are removed by URL plus company and title.

## 2. Storage
- **SQLite** file in `data/jobs.db`, local and gitignored.
- Tables: `jobs`, `resumes`, `applications` (attempts, screenshots, errors), `answers` (answer bank you can reuse).
- Job status: `new → approved | rejected → applying → applied | failed | needs_manual`.

## 3. Resume suggestion
- `resumes/` folder, gitignored. It starts with your `shiva-internship.pdf`, and you add more later.
- PDF text is extracted once and cached.
- For each job, Claude (`claude-sonnet-5-5`) scores every resume against the job description and returns `{best_resume, score 0–100, 1–2 line reason}`. If there's no API key, it falls back to keyword overlap.
- The UI shows the suggestion, and you can override it with a dropdown.

## 4. Review UI
Local web app at `http://localhost:8000`:
- **Inbox:** new jobs as cards showing title, company, location, posted date, fit score, suggested resume and reason. Buttons are **Approve**, **Reject**, and **Open posting**. Keyboard shortcuts `a` and `r` let you go through them fast.
- **Approved queue:** the form questions are fetched ahead of time and Claude drafts answers. **You review and edit the answers before the night run.** Nothing gets submitted with answers you haven't seen.
- **History:** applied, failed, and needs-manual jobs, each with a confirmation screenshot.
- **Settings:** your profile (name, email, phone, links, work authorization and sponsorship, standard answers) and the filters.

## 5. Nightly auto-apply
- **Runs on your Mac** through `launchd` at 1:00 AM (the Mac must be awake or plugged in, and the job can wake it with `pmset`).
- Uses Playwright in a real browser to fill **Greenhouse, Lever and Ashby** forms: uploads the chosen resume, fills your profile and the answers you approved, submits, and saves a screenshot.
- Safety rules:
  - At most **N applications per night** (default 15), with random delays between them.
  - **Dry-run mode** (fill but don't submit) stays on for the first nights so you can check the screenshots.
  - If there's a **CAPTCHA, a login wall, an unknown required question, or an unexpected form**, it does not guess or bypass. It marks the job `needs_manual` and adds the link so you can finish it yourself.
  - It never applies to a job twice.
- Morning summary: a page in the UI, with an optional email to you.

## 6. Tech stack
- **Python 3.12**: FastAPI backend, HTMX and Tailwind UI (one app, no separate frontend build).
- Playwright (Python) for applying, `pypdf` for resume text, Anthropic SDK for scoring and drafting answers.
- `.env` holds `ANTHROPIC_API_KEY` and is gitignored.

## 7. Repo layout
```
job_applying/
  sources/      greenhouse.py lever.py ashby.py
  scoring.py    resume matching
  appliers/     greenhouse.py lever.py ashby.py
  web/          FastAPI app + templates
  db.py  config.py
scripts/nightly.sh  launchd plist
companies.yaml  config.yaml  profile.example.yaml
```

## 8. Privacy ⚠️
The repo **`shivarv/job-applying` is PUBLIC**. Only code goes in it. Resumes, `profile.yaml`, the DB, screenshots and `.env` are all gitignored. This is also why it runs locally and not on GitHub Actions, since Actions logs and artifacts on a public repo are visible to everyone. You might want to make the repo private.

## 9. Build phases
1. **Fetch + store + UI inbox**, approve and reject only. *(you can start reviewing after this)*
2. **Resume scoring + suggestion** in the UI.
3. **Form pre-fetch + drafted answers** in the approved queue.
4. **Auto-apply in dry-run**, plus the nightly launchd job.
5. **Real submits**, once you've checked a few dry runs.

Each phase is its own PR off `main`.

## Questions for you
1. **Internships, full-time, or both?** Your resume is an internship one.
2. **Locations:** US-wide, Boston, remote only?
3. **Work authorization:** do you need sponsorship (for example F-1 / OPT / CPT)? Forms almost always ask this.
4. **Run locally on your Mac** (recommended) or on a server?
5. OK to use the **Claude API** (your key, roughly a few cents per day) for scoring and drafting answers?
6. Make the repo **private**?
