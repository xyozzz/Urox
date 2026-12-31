"""Experimental Linux session. All profiles and downloads disappear on exit."""
import argparse
import json
import os
from pathlib import Path
import re
import resource
import shutil
import sys

ROOT = "/tmp/urox"
PROFILE = ROOT + "/profile"
PREFS = {
    "urox.temporary": True,
    "privacy.userContext.enabled": True,
    "permissions.isolateBy.userContext": True,
    "browser.cache.disk.enable": False,
    "browser.cache.memory.enable": True,
    "browser.sessionstore.resume_from_crash": False,
    "browser.sessionstore.max_tabs_undo": 0,
    "browser.sessionstore.max_windows_undo": 0,
    "browser.sessionstore.privacy_level": 2,
    "browser.formfill.enable": False,
    "signon.rememberSignons": False,
    "places.history.enabled": False,
    "browser.shell.checkDefaultBrowser": False,
}


def check_swap():
    for row in Path("/proc/swaps").read_text().splitlines()[1:]:
        device = row.split()[0]
        if not re.fullmatch(r"/dev/zram[0-9]+", device):
            raise SystemExit("Volatile sessions require no disk-backed swap")
        block = Path("/sys/block") / Path(device).name
        if (block / "backing_dev").read_text().strip() != "none":
            raise SystemExit("zram has a backing device")


def command(binary, port=None):
    check_swap()
    wrap = shutil.which("bwrap")
    if not wrap:
        raise SystemExit("Volatile sessions require bubblewrap")
    binary = str(Path(binary).resolve(strict=True))
    home = str(Path.home())
    runtime = f"/run/user/{os.getuid()}"
    sockets = ["pulse", "pipewire-0"]
    display = os.environ.get("WAYLAND_DISPLAY", "")
    if re.fullmatch(r"wayland-[0-9]+", display):
        sockets.append(display)
    elif not port:
        raise SystemExit("Volatile sessions require Wayland")
    # One new mount namespace and PID namespace per launch. Never bind an
    # existing profile as the writable home. No fallback on setup failure.
    result = [
        wrap, "--die-with-parent", "--unshare-user", "--unshare-pid",
        "--ro-bind", "/", "/", "--proc", "/proc", "--dev", "/dev",
        "--dev-bind-try", "/dev/dri", "/dev/dri",
        "--tmpfs", home, "--size", str(2 * 1024**3), "--tmpfs", "/tmp",
        "--perms", "0700", "--dir", ROOT, "--dir", PROFILE, "--chdir", ROOT,
        "--tmpfs", runtime, "--setenv", "GSETTINGS_BACKEND", "memory",
        # Keep desktop services out of reach: they can write to the real disk.
        "--setenv", "DBUS_SESSION_BUS_ADDRESS", "disabled:",
        "--setenv", "MOZ_ENABLE_WAYLAND", "1",
        "--setenv", "HOME", ROOT, "--setenv", "TMPDIR", ROOT,
        "--setenv", "UROX_VOLATILE_PROFILE", "1",
        "--setenv", "MOZ_CRASHREPORTER_DISABLE", "1",
    ]
    for name in ("CACHE", "CONFIG", "DATA", "STATE"):
        result.extend(["--setenv", "XDG_" + name + "_HOME", ROOT + "/" + name.lower()])
    for name in ("MOZ_LOG", "MOZ_LOG_FILE", "MOZ_PROFILE", "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS",
                 "MOZ_MARIONETTE", "MOZ_PROFILER_STARTUP", "SSLKEYLOGFILE",
                 "DISPLAY", "XAUTHORITY", "GTK_USE_PORTAL"):
        result.extend(["--unsetenv", name])
    for name in sockets:
        result.extend(["--ro-bind-try", f"{runtime}/{name}", f"{runtime}/{name}"])
    return [*result, "--", "/usr/bin/python3", "-I", str(Path(__file__).resolve()),
            binary, "--inside", str(port or 0)]


def launch(binary, port):
    # This helper should only be entered on the private tmpfs.
    mount = next(row for row in reversed(Path("/proc/self/mountinfo").read_text().splitlines())
                 if row.split()[4] == "/tmp")
    if (os.getcwd() != ROOT or " - tmpfs " not in mount or
            os.environ.get("UROX_VOLATILE_PROFILE") != "1"):
        raise SystemExit("Missing volatile profile mount")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    prefs = dict(PREFS)
    args = [binary, "-no-remote", "-profile", PROFILE]
    if port:
        prefs["marionette.port"] = port
        os.environ["MOZ_REMOTE_ALLOW_SYSTEM_ACCESS"] = "1"
        args.extend(["--marionette", "-headless"])
    with (Path(PROFILE) / "user.js").open("x") as file:
        for name, value in prefs.items():
            file.write(f'user_pref("{name}", {json.dumps(value)});\n')
    os.execv(binary, args)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("--inside", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inside is not None:
        launch(args.binary, args.inside)
    print("Experimental session. All browser data, including downloads, is temporary.",
          file=sys.stderr, flush=True)
    cmd = command(args.binary)
    os.execv(cmd[0], cmd)
