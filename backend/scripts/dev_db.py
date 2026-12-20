"""Run a project-local PostgreSQL (no Docker): python scripts/dev_db.py start|stop|status

Development only: listens on localhost and does not check passwords.
"""

import subprocess
import sys
from pathlib import Path

import pixeltable_pgserver

BACKEND = Path(__file__).resolve().parent.parent
DATA = BACKEND / ".pgdata"
BIN = Path(pixeltable_pgserver.__file__).parent / "pginstall" / "bin"
PORT = "5433"
DATABASES = ("incidentiq", "incidentiq_test")


def run(program: str, *args: str) -> int:
    return subprocess.run([BIN / program, *args], check=False).returncode


def start() -> int:
    if not DATA.exists():
        code = run(
            "initdb", "-D", str(DATA), "-U", "postgres", "--auth=trust", "-E", "UTF8", "--locale=C"
        )
        if code:
            return code
    if run("pg_ctl", "-D", str(DATA), "status") != 0:
        options = f"-p {PORT} -c listen_addresses=127.0.0.1 -c unix_socket_directories=''"
        log = str(DATA / "server.log")
        code = run("pg_ctl", "-D", str(DATA), "-w", "-l", log, "-o", options, "start")
        if code:
            return code
    connection = ["-h", "127.0.0.1", "-p", PORT, "-U", "postgres"]
    existing = subprocess.run(
        [BIN / "psql", *connection, "-Atc", "SELECT datname FROM pg_database"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    for name in DATABASES:
        if name not in existing and (code := run("createdb", *connection, name)):
            return code
    return 0


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command == "start":
        sys.exit(start())
    if command in ("stop", "status"):
        sys.exit(run("pg_ctl", "-D", str(DATA), command))
    sys.exit(__doc__)
