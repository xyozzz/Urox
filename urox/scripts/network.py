"""Collect a disposable Linux first-start Necko trace without remote control."""
import argparse
from datetime import datetime, timezone
import os
import re
from pathlib import Path
import subprocess
import tempfile
import time


def summarize(home, idle, end):
    hosts = {}
    pattern = re.compile(
        r"(Resolving host \[|nsHttp +Host: |nsHttp uri=https?://|"
        r"nsSocketTransport::Init \[[^\]]*? host=)([\w.-]+)", re.I
    )
    for log in home.glob("network*.moz_log"):
        with log.open(errors="replace") as lines:
            for line in lines:
                if not (result := pattern.search(line)):
                    continue
                stamp = datetime.fromisoformat(line[:26]).replace(tzinfo=timezone.utc)
                if stamp.timestamp() >= end:
                    continue
                phase = "first" if stamp.timestamp() < idle else "idle"
                if result[1].startswith("Resolving"):
                    kind = "DNS"
                elif result[1].startswith("nsSocketTransport"):
                    kind = "socket"
                else:
                    kind = "HTTP"
                hosts.setdefault(result[2], set()).add((phase, kind))
    for host in sorted(hosts):
        print(host, sorted(hosts[host]))


def capture(binary, seconds):
    home = Path(tempfile.mkdtemp(prefix="urox-audit-", dir="/dev/shm"))
    print(home, flush=True)
    profile = home / "profile"
    profile.mkdir()
    env = dict(os.environ, HOME=str(home), XDG_CACHE_HOME=str(home / "cache"),
               XDG_CONFIG_HOME=str(home / "config"), XDG_DATA_HOME=str(home / "data"),
               TMPDIR=str(home), MOZ_LOG_FILE=str(home / "network"),
               MOZ_LOG="timestamp,sync,nsHostResolver:5,nsHttp:5,nsSocketTransport:5")
    with (home / "stderr").open("w") as errors, subprocess.Popen(
        [binary.resolve(), "-no-remote", "-profile", profile],
        env=env, stdout=errors, stderr=errors
    ) as child:
        try:
            for phase, length in [("first", 30), ("idle", seconds)]:
                start = time.time()
                print(phase, start, flush=True)
                try:
                    child.wait(timeout=length)
                except subprocess.TimeoutExpired:
                    continue
                raise RuntimeError("Browser exited early")
            end = time.time()
            print("end", end, flush=True)
        finally:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
    summarize(home, start, end)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--idle", type=int, default=90)
    args = parser.parse_args()
    capture(args.binary, args.idle)
