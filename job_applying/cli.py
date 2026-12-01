import argparse
import json
import logging


def main():
    p = argparse.ArgumentParser(prog="job-applying")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch", help="fetch new jobs now")
    s = sub.add_parser("serve", help="open the review UI")
    s.add_argument("--port", type=int, default=8000)
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if a.cmd == "fetch":
        from .fetch import run
        print(json.dumps(run(), indent=2))
    elif a.cmd == "serve":
        import uvicorn
        uvicorn.run("job_applying.web.app:app", host="127.0.0.1", port=a.port)
