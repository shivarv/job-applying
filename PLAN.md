# Job Applying: Plan (v2, needs your approval)

## Your answers
| Question | Answer |
|---|---|
| Job type | **Internships only** (AI / ML) |
| Location | **Boston and the nearby area** (Cambridge, Waltham, Burlington, ~50 mi), plus internships open to "Remote, US" |
| Sponsorship | **Not needed.** Forms are answered "No" |
| Target companies | **FAANG first**, then companies of the same level |
| Where it runs | **Your Mac** |
| Claude API | **Not used.** Everything runs without an API key |
| Repo | Stays public. Code only, no personal data |

## Goal
1. **Find** AI/ML internships near Boston every day.
2. **Store** them with a status.
3. **Review** them in a local web UI that shows the **suggested resume**. Approve, reject, or change the resume.
4. **Apply** to approved jobs automatically **every night** where that's possible, and report results.

## ⚠️ The big catch: FAANG can't be fully auto-applied
Google, Amazon, Meta, Apple, Microsoft and Netflix all run their **own career sites**, and they:
- require you to **log in** to apply,
- use **bot detection and CAPTCHAs**,
- ban automated applications in their terms of use.

So the plan splits companies into two tiers:

| Tier | Companies | Fetch jobs | Apply |
|---|---|---|---|
| **A: FAANG** | Google, Amazon, Meta, Apple, Microsoft, Netflix | ✅ automatically, every night | **Assisted:** the UI gives you a one-click "Open & apply" with the chosen resume file and your saved answers ready to paste. You submit (about 2 min each) |
| **B: equivalent big tech / AI labs** on Greenhouse, Lever or Ashby (e.g. Stripe, Databricks, Airbnb, OpenAI, Anthropic, Pinterest, Robinhood, plus Boston-area companies) | ✅ automatically | ✅ **fully automatic every night** |

The final company list is checked at build time: every company in `companies.yaml` records which system it uses.

## 1. Job sources
- **Tier A:** each FAANG careers site has a public job search that its own pages use. One small fetcher per company, filtered to *intern* plus *AI/ML/LLM/data science/research* plus Boston-area or US-remote locations. If a site blocks the fetcher, that company falls back to a "check manually" link.
- **Tier B:** the public Greenhouse, Lever and Ashby job-board APIs.
- **Not included:** LinkedIn and Indeed, because their terms ban automation.
- Duplicates are removed by company plus title plus URL.

## 2. Storage
- **SQLite** file in `data/jobs.db`, gitignored.
- Tables: `jobs`, `resumes`, `applications` (attempts, screenshots, errors), `answers` (your saved answer bank).
- Status: `new → approved | rejected → applying → applied | failed | needs_manual`.

## 3. Resume suggestion (no AI API)
- `resumes/` is gitignored and starts with `shiva-internship.pdf`.
- The text of each resume and each job description is compared with **TF-IDF + keyword overlap**, weighted toward a skills list (Python, PyTorch, LLM, RAG, CV, NLP, etc.).
- The UI shows `best resume · score · "matched: pytorch, llm, rag…"`, and you can override it.
- With only one resume, the score shows how well that resume fits the job. Suggestions start to matter once you add more resumes.

## 4. Review UI (`http://localhost:8000`)
- **Inbox:** job cards showing company, tier badge, title, location, posted date, fit score, suggested resume and matched keywords. Buttons are **Approve**, **Reject** and **Open posting**, with keyboard shortcuts `a` and `r`.
- **Approved:**
  - Tier B: the form's questions are fetched ahead of time. Questions that match your **answer bank** are filled in, and any new ones are shown for you to answer once. That answer is then saved for future forms. **Nothing is submitted with an unanswered question.**
  - Tier A: an "Apply checklist" with the posting link, the resume to upload, and copy buttons for your saved answers.
- **History:** applied, failed and needs-manual jobs, with screenshots.
- **Settings:** profile (name, email, phone, LinkedIn, GitHub, school, graduation date, work authorization), answer bank, filters.

## 5. Nightly run (your Mac)
- A `launchd` job runs at 1:00 AM. If the Mac is plugged in, `pmset` can wake it.
- Step 1: fetch new jobs from both tiers.
- Step 2: auto-apply to approved **Tier B** jobs with Playwright: uploads the resume, fills the profile and answers, submits, and saves a screenshot.
- Safety rules:
  - At most **15 per night**, with random delays between them.
  - **Dry-run for the first nights:** it fills the forms but doesn't submit. You check the screenshots, then turn on real submits.
  - On a CAPTCHA, a login wall, an unknown required question or a changed form, it stops and marks the job `needs_manual` with a link. It never guesses and never bypasses anything.
  - It never applies to the same job twice.
- Morning summary page: how many jobs were found, how many applied, and what needs you.

## 6. Tech stack
Python 3.12 · FastAPI + HTMX + Tailwind (one app) · Playwright · pypdf · scikit-learn (TF-IDF) · SQLite. No API keys needed.

## 7. Repo layout
```
job_applying/
  sources/   google.py amazon.py meta.py apple.py microsoft.py netflix.py
             greenhouse.py lever.py ashby.py
  matching.py
  appliers/  greenhouse.py lever.py ashby.py
  web/       FastAPI app + templates
  db.py  config.py
scripts/  nightly.sh  com.shiva.jobapplying.plist
companies.yaml  config.yaml  profile.example.yaml
```

## 8. Privacy
The repo is public, so only code goes in it. `resumes/`, `profile.yaml`, `data/`, `screenshots/` and `.env` are gitignored.

## 9. Build phases (each its own PR off `main`)
1. **Fetchers (Tier A + B) + DB + Inbox UI** with approve and reject. *(you can start reviewing here)*
2. **Resume matching** in the UI.
3. **Profile + answer bank + Tier A apply checklist.**
4. **Tier B auto-apply in dry-run** + the nightly launchd job.
5. **Real submits**, once you've checked the dry runs.
