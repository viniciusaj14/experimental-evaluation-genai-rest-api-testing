#!/usr/bin/env python3
"""Run the preserved Petstore test suites with the repository's local container."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ["docker", "compose", "-f", "datasets/petstore-feasibility-pilot/config/docker-compose.yml"]
CONTRACT_URL = "http://127.0.0.1:18080/api/v3/openapi.json"
RUNNERS = {
    "manual": "runner.TestRunner",
    "chatgpt": "chatgpt.runner.ChatGPTTestRunner",
    "copilot": "copilot.runner.CopilotTestRunner",
}


def wait_for_petstore(timeout=120):
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with opener.open(CONTRACT_URL, timeout=3) as response:
                contract = json.load(response)
                if contract.get("openapi", "").startswith("3.") and "/pet" in contract.get("paths", {}):
                    return
        except (URLError, TimeoutError, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError(f"Petstore did not become ready at {CONTRACT_URL}. Check Docker Compose logs.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", nargs="?", choices=["all", *RUNNERS], default="all")
    parser.add_argument("--offline", action="store_true", help="Use only Maven dependencies already cached locally.")
    args = parser.parse_args()

    try:
        version = subprocess.check_output(["mvn", "--version"], cwd=ROOT, text=True)
        if not re.search(r"Java version:\s*21(?:[.,+\s-]|$)", version):
            raise RuntimeError("Maven must run with JDK 21. Check JAVA_HOME and mvn --version.")

        subprocess.run([*COMPOSE, "up", "-d", "petstore"], cwd=ROOT, check=True)
        wait_for_petstore()

        suites = RUNNERS if args.suite == "all" else [args.suite]
        failures = []
        for name in suites:
            print(f"\nRunning {name}: {RUNNERS[name]}", flush=True)
            command = ["mvn", *(["-o"] if args.offline else []), f"-Dtest={RUNNERS[name]}", "test"]
            if subprocess.run(command, cwd=ROOT).returncode:
                failures.append(name)

        print("\nMaven reports: target/surefire-reports/")
        print(f"To stop Petstore: {' '.join(COMPOSE)} stop petstore")
        if failures:
            raise RuntimeError(f"Failed suites: {', '.join(failures)}")
        return 0
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Reproduction failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
