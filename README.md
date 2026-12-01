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
- `config.yaml`: intern / AI keywords, Boston-area towns, and `resumes_dir` (default `~/Desktop/resume`).

## Privacy
This repo is public. Your data stays on your Mac: `data/` (SQLite DB) and your resumes are never committed.
