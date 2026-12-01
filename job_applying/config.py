from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


def load_yaml(name: str) -> dict:
    return yaml.safe_load((ROOT / name).read_text())


def settings() -> dict:
    return load_yaml("config.yaml")


def companies() -> dict:
    return load_yaml("companies.yaml")


def resumes() -> list[str]:
    folder = resumes_dir()
    return sorted(p.name for p in folder.glob("*.pdf")) if folder.is_dir() else []


PROFILE_FIELDS = ["first_name", "last_name", "email", "phone", "city", "state", "country", "linkedin",
                  "github", "website", "school", "degree", "major", "graduation", "available",
                  "work_authorized_us", "needs_sponsorship", "eeo_answer"]


def resumes_dir() -> Path:
    return Path(settings().get("resumes_dir", ROOT / "resumes")).expanduser()


def profile() -> dict:
    p = DATA_DIR / "profile.yaml"
    src = p if p.exists() else ROOT / "profile.example.yaml"
    data = yaml.safe_load(src.read_text()) or {}
    return {k: str(data.get(k) or "") for k in PROFILE_FIELDS}


def save_profile(values: dict):
    DATA_DIR.mkdir(exist_ok=True)
    (DATA_DIR / "profile.yaml").write_text(yaml.safe_dump(
        {k: values.get(k, "") for k in PROFILE_FIELDS}, sort_keys=False, allow_unicode=True))


def chosen_resume(job: dict) -> str | None:
    """The resume for a job: your pick, else the role's resume, else the first PDF."""
    files = resumes()
    if job.get("resume") in files:
        return job["resume"]
    cfg = settings()
    role = job.get("role") or cfg.get("default_role")
    suggested = next((r.get("resume") for r in cfg.get("roles", []) if r["key"] == role), None)
    return suggested if suggested in files else (files[0] if files else None)
