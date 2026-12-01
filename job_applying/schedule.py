"""Install / remove the macOS launchd job that runs `job-applying nightly` at 1:00 AM.

If the Mac is asleep at 1:00, launchd runs it as soon as the Mac wakes."""
import os
import plistlib
import shutil
import subprocess
from pathlib import Path

from .config import DATA_DIR, ROOT

LABEL = "com.jobapplying.nightly"
PLIST = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"


def _plist() -> dict:
    uv = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
    logs = DATA_DIR / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    return {
        "Label": LABEL,
        "ProgramArguments": [uv, "run", "--project", str(ROOT), "job-applying", "nightly"],
        "WorkingDirectory": str(ROOT),
        "StartCalendarInterval": {"Hour": 1, "Minute": 0},
        "StandardOutPath": str(logs / "nightly.log"),
        "StandardErrorPath": str(logs / "nightly.log"),
        "EnvironmentVariables": {"PATH": "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:" + str(Path(uv).parent)},
    }


def install():
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", domain, str(PLIST)], capture_output=True)
    PLIST.write_bytes(plistlib.dumps(_plist()))
    subprocess.run(["launchctl", "bootstrap", domain, str(PLIST)], check=True)
    print(f"Installed {PLIST}\nRuns every night at 1:00 AM. Log: {DATA_DIR / 'logs/nightly.log'}")


def uninstall():
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST)], capture_output=True)
    PLIST.unlink(missing_ok=True)
    print("Removed the nightly run.")
