import argparse
import json
import logging
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .domain.schema import DIGEST, Failure
from .services.local import Local


def demo(phase):
    out = Path("demo")
    out.mkdir(exist_ok=True)
    inputs = Path("tests/fixtures")
    names = {"A": 2, "old": 3} if phase == "start" else {"B": 0, "tie": 0, "bad": 0}
    if any((out / (name + ".json")).exists() for name in names):
        raise SystemExit("Samples exist. Reuse them, or move demo/ aside for a fresh run.")
    if phase == "followup":
        if not (out / "A.json").exists():
            raise SystemExit("Run demo --phase start first.")
        time.sleep(1.05)  # ensure strictly later than any resolution preceding this command
    now = datetime.now(UTC).replace(microsecond=0)
    for name, hours in names.items():
        path = name + ".json"
        data = json.loads((inputs / path).read_bytes())
        data["observed_at"] = (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with (out / path).open("x", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        print("demo/" + path, data["observed_at"])


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("demo").add_argument("--phase", choices=["start", "followup"], required=True)
    for op in ("serve", "replay"):
        p = sub.add_parser(op)
        p.add_argument("--mode", choices=["local", "aws"], default="local")
        if op == "replay":
            p.add_argument("--id", required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        if args.action == "demo":
            demo(args.phase)
        elif args.action == "serve":
            import uvicorn

            from .web.server import create_app

            app = create_app(args.mode)
            print(f"Finding Desk ({args.mode})  http://127.0.0.1:8765", flush=True)
            uvicorn.run(
                app, host="127.0.0.1", port=8765, access_log=False, proxy_headers=False, ws="none"
            )
        elif not DIGEST.fullmatch(args.id):
            parser.error("Invalid import ID.")
        elif args.mode == "aws":
            from .web.proxy import replay

            replay(args.id)
        else:
            r = Local(os.getenv("FD_DATA_DIR", ".local")).process(args.id, maintenance=True)
            print(r["id"], r["state"])
    except Failure as e:
        raise SystemExit(e.errors[0]["message"]) from None


if __name__ == "__main__":
    main()
