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
    folder = Path(settings().get("resumes_dir", ROOT / "resumes")).expanduser()
    return sorted(p.name for p in folder.glob("*.pdf")) if folder.is_dir() else []
