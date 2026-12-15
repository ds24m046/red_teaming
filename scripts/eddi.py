"""Starts or stops the EDDI stack used by the gym.

Usage: python scripts/eddi.py up|down|status
Variables (e.g. EDDI_VAULT_MASTER_KEY) come from .env or the shell; shell wins.
"""

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

COMPOSE_FILE = Path(os.environ.get("EDDI_COMPOSE_FILE", "../eddi/docker-compose.yml"))
PROJECT = os.environ.get("EDDI_COMPOSE_PROJECT", "skybook-gym")
URL = os.environ.get("EDDI_URL", "http://localhost:7070")
OLLAMA_FILE = COMPOSE_FILE.with_name("docker-compose.ollama.yml")
WEB_FILE = Path(__file__).with_name("docker-compose.web.yml")
REQUIRED = ["EDDI_VAULT_MASTER_KEY"]


def compose(*args: str) -> None:
    # Ollama runs as a container next to EDDI (embeddings for the knowledge bases). Its host
    # port differs from 11434 so that an Ollama already running on the host does not clash.
    os.environ.setdefault("OLLAMA_PORT", "11435")
    os.environ.setdefault("OLLAMA_PULL_MODEL", "all-minilm")
    os.environ.setdefault("GYM_WEB_PORT", "8808")  # port of the `web` external in the config

    files = [COMPOSE_FILE, OLLAMA_FILE, WEB_FILE]
    command = ["docker", "compose", "-p", PROJECT]

    for file in files:
        command += ["-f", str(file.resolve())]

    subprocess.run([*command, *args], check=True)


def is_up() -> bool:
    # Bypass proxy settings: EDDI is local.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    try:
        return opener.open(f"{URL}/q/health", timeout=3).status == 200
    except OSError:
        return False


def up(timeout_s: int = 180) -> None:
    missing = [name for name in REQUIRED if not os.environ.get(name)]

    if missing:
        sys.exit(f"Missing in .env/shell: {', '.join(missing)}")

    compose("up", "-d")
    deadline = time.monotonic() + timeout_s

    while time.monotonic() < deadline:
        if is_up():
            print(f"EDDI is up at {URL}")
            return

        time.sleep(2)

    sys.exit(f"EDDI did not become healthy within {timeout_s}s")


def main() -> None:
    load_dotenv(find_dotenv(usecwd=True))
    command = sys.argv[1] if len(sys.argv) > 1 else "up"

    if command == "up":
        up()
    elif command == "down":
        compose("down", "-v")
    elif command == "status":
        print("up" if is_up() else "down")
    else:
        sys.exit("Usage: eddi.py up|down|status")


if __name__ == "__main__":
    main()
