"""Run a CI command and publish a bounded diagnostic annotation on failure."""

import argparse
import json
import re
import subprocess
from pathlib import Path


def escape(text):
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]+", args.label):
        parser.error("Use a simple diagnostic label")
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("A command is required")
    result = subprocess.run(
        command,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    log = Path("work/ci-logs") / (args.label + ".log")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(result.stdout, encoding="utf-8")
    print(result.stdout, end="", flush=True)
    if result.returncode:
        print(
            f"::error title={args.label} failure::{escape(result.stdout[-3500:])}",
            flush=True,
        )
    else:
        if args.label in {"unit-tests", "notebooks"}:
            print(
                f"::notice title=IDSov {args.label}::" + escape(result.stdout[-1000:]),
                flush=True,
            )
        report = Path("work/verification/verification-report.json")
        if report.is_file() and args.label.startswith("offline"):
            value = json.loads(report.read_text())
            print(
                "::notice title=IDSov offline verification::"
                + escape(json.dumps(value, sort_keys=True)),
                flush=True,
            )
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
