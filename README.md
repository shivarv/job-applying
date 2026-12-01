# job-applying

Finds AI/ML **internships** across the US (Boston-area and remote jobs listed first), lets you review them in a local web page and pick a resume, and (in later phases) applies to the approved ones every night. See [PLAN.md](PLAN.md) for the full design.

## Run it
```bash
uv sync
uv run job-applying fetch    # look for new jobs now
uv run job-applying serve    # review page at http://localhost:8000
```

Found a job on LinkedIn or elsewhere? Use **+ Add a job from a link** in the Inbox. Greenhouse, Lever and Ashby
links are read automatically; for other sites type the title and company.

On the review page: **Approve** / **Reject**, pick the resume per job, or press **Fetch now**.
Keys: `j`/`k` move · `a` approve · `r` reject · `o` open posting.

## Configure
- `companies.yaml`: which companies to search. "You apply": FAANG and Workday sites (NVIDIA, Adobe, Intel,
  Salesforce, State Street, Moderna, Boston Dynamics). "Auto-apply": Greenhouse / Lever / Ashby boards.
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

## Dry runs and the nightly job
For approved **auto-apply** jobs (Greenhouse, Lever, Ashby), a dry run opens the real application form
in Chrome (a separate, blank browser profile), reads every question, fills what it has answers for,
uploads the resume, and saves a full-page screenshot. **It never presses Submit.**

- **Dry run now** on a job's apply kit, or `uv run job-applying dry-run <job id> --show` to watch it.
- New questions from the form show up in the apply kit to answer once.
- **Runs** tab: every dry run with its screenshot, what it filled, and what still needs you.

The nightly job (`uv run job-applying nightly`) fetches new jobs, then dry-runs up to 15 approved
auto-apply jobs that aren't "ready" yet, with a random pause between them. Settings are under `apply:` in `config.yaml`.

```bash
uv run job-applying install-schedule     # run it every night at 1:00 AM (launchd)
uv run job-applying uninstall-schedule   # stop it
```
If the Mac is asleep at 1:00 AM, it runs when the Mac wakes. Log: `data/logs/nightly.log`.

**Settings** holds your profile (`data/profile.yaml`, from `profile.example.yaml`) and all saved answers.

## Privacy
This repo is public. Your data stays on your Mac: `data/` (database, profile, generated cover letters) and your resumes are never committed.
