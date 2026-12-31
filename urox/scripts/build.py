"""Build the native Linux desktop in a dedicated, space-free worktree."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

from brand import generate

ROOT = Path(__file__).resolve().parents[2]
RESERVE = 33 * 1024**3


def enough_space():
    return shutil.disk_usage(ROOT).free >= RESERVE


def build():
    if " " in str(ROOT):
        sys.exit("Configure requires a dedicated worktree in a path without spaces")
    version = (ROOT / "browser/config/version.txt").read_text().strip()
    if not version.startswith("164."):
        sys.exit(f"Expected the 164 line, found {version}")
    if not enough_space():
        sys.exit("Insufficient free space for the build reserve")
    generate()
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("MOZ_ARTIFACT_"):
            del env[key]
    for variable, name in (("MOZBUILD_STATE_PATH", "state"), ("TMPDIR", "tmp")):
        directory = ROOT.parent / name
        directory.mkdir(exist_ok=True)
        env[variable] = str(directory)
    env.update(MOZCONFIG=str(ROOT / "urox/native.mozconfig"),
               MACH_TELEMETRY_NO_SUBMIT="1", CARGO_INCREMENTAL="0")
    return guarded(["./mach", "build", "-j4"], ROOT, env)


def guarded(command, workdir, env):
    if shutil.disk_usage(workdir).free < RESERVE:
        sys.exit("Insufficient free space for the build reserve")
    process = subprocess.Popen(command, cwd=workdir, env=env, start_new_session=True)
    try:
        while True:
            try:
                return process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                if shutil.disk_usage(workdir).free < RESERVE:
                    sys.exit("Stopped at disk reserve")
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()


if __name__ == "__main__":
    if sys.argv[1:] == ["--control"]:
        pin = "9daa6d541590e6429e0c7479999f485ef509bc89"
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        if head != pin or subprocess.check_output(["git", "status", "--porcelain"]):
            sys.exit("Control build requires a clean upstream checkout at the benchmark pin")
        sys.exit(guarded(["./mach", "build", "-j3"], Path.cwd(), os.environ))
    sys.exit(build())
