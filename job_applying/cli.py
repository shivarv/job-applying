import argparse
import json
import logging


def main():
    p = argparse.ArgumentParser(prog="job-applying")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch", help="fetch new jobs now")
    n = sub.add_parser("nightly", help="fetch, then dry-run approved auto-apply jobs")
    n.add_argument("--skip-fetch", action="store_true")
    d = sub.add_parser("dry-run", help="dry-run one job's form now")
    d.add_argument("job_id")
    d.add_argument("--show", action="store_true", help="show the browser window")
    sub.add_parser("install-schedule", help="run `nightly` every night at 1:00 AM (launchd)")
    sub.add_parser("uninstall-schedule", help="stop the nightly run")
    s = sub.add_parser("serve", help="open the review UI")
    s.add_argument("--port", type=int, default=8000)
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if a.cmd == "fetch":
        from .fetch import run
        print(json.dumps(run(), indent=2))
    elif a.cmd == "nightly":
        from .nightly import run
        print(json.dumps(run(skip_fetch=a.skip_fetch), indent=2))
    elif a.cmd == "dry-run":
        from .apply.browser import dry_run
        print(json.dumps(dry_run(a.job_id, headless=not a.show), indent=2))
    elif a.cmd == "install-schedule":
        from .schedule import install
        install()
    elif a.cmd == "uninstall-schedule":
        from .schedule import uninstall
        uninstall()
    elif a.cmd == "serve":
        import uvicorn
        uvicorn.run("job_applying.web.app:app", host="127.0.0.1", port=a.port)
