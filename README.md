# job-applying

Finds AI/ML **internships** around Boston (plus remote-US / US-wide), lets you review them in a local web page and pick a resume, and (in later phases) applies to the approved ones every night. See [PLAN.md](PLAN.md) for the full design.

## Run it
```bash
uv sync
uv run job-applying fetch    # look for new jobs now
uv run job-applying serve    # review page at http://localhost:8000
```

On the review page: **Approve** / **Reject**, pick the resume per job, or press **Fetch now**.
Keys: `j`/`k` move · `a` approve · `r` reject · `o` open posting.

## Configure
- `companies.yaml`: which companies to search (Tier A = FAANG, Tier B = Greenhouse/Lever/Ashby boards).
- `config.yaml`: intern / AI keywords, Boston-area towns, `resumes_dir` (default `~/Desktop/resume`),
  your degree level (hides PhD / undergrad / MBA-only roles), skipped title words (hardware, firmware…),
  and **role types**: each one has title keywords and the resume used for it by default.

Each job gets a role type (ML / Agentic AI, Software engineer, Forward-deployed / Solutions) and the
matching resume is pre-selected as "(suggested)". Change it per job from the dropdown.

## Approved jobs: the apply kit
Each approved job shows:
1. **Resume**: the file that will be used.
2. **Cover letter**: write one "Why this company?" line and the role's template from
   `~/Desktop/resume/cover-letters/cover-<role>.template.md` becomes a PDF for that job.
3. **Questions**
   - *Auto-apply jobs (Greenhouse):* every question on the form, filled from your profile or saved answers.
     Guesses are marked **suggested** and only count once you press **Confirm**. When all required questions
     are confirmed the job shows **Ready for nightly auto-apply**.
   - *FAANG jobs:* your profile and saved answers with **Copy** buttons, a link to apply, and **Mark applied**.

**Settings** holds your profile (`data/profile.yaml`, from `profile.example.yaml`) and all saved answers.

## Privacy
This repo is public. Your data stays on your Mac: `data/` (database, profile, generated cover letters) and your resumes are never committed.
