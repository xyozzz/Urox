"""Check official train heads, build an isolated integration and open a draft."""
import argparse
from datetime import date
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

REPO = "xyozzz/Urox"
UPSTREAM = "mozilla-firefox/firefox"
OWNER = "xyozzz <252383598+xyozzz@users.noreply.github.com>"
FORMAT = "%h | %an <%ae> | %cn <%ce> | %B"
VERSION = "browser/config/version.txt"


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def git(*args):
    return output("git", *args)


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def select_train():
    heads = {}
    for line in git("ls-remote", "--heads", "upstream", "release", "beta", "main").splitlines():
        sha, ref = line.split()
        heads[ref.split("/")[-1]] = sha
    for train in ("release", "beta", "main"):
        sha = heads[train]
        url = f"https://raw.githubusercontent.com/{UPSTREAM}/{sha}/{VERSION}"
        version = output("curl", "--fail", "--silent", "--show-error", "--max-time", "30", url)
        if version.startswith("164."):
            return train, sha, version
    raise SystemExit("No official branch carries 164. Stop for support review.")


def test_merge(work, base, sha):
    # Keep the developer's current checkout, profiles and build separate.
    source = work / "src"
    if not source.exists():
        if shutil.disk_usage(work).free < 55 * 1024**3:
            raise SystemExit("Insufficient headroom for another native build")
        run("git", "worktree", "add", "--detach", source, base)
        run("git", "-C", source, "sparse-checkout", "disable")
    if git("-C", source, "status", "--porcelain") or git("-C", source, "branch", "--show-current"):
        raise SystemExit("Tracking checkout requires review")
    run("git", "-C", source, "switch", "--detach", base)
    run("git", "-C", source, "merge", "--no-ff", "--no-commit", sha)
    if not (source / VERSION).read_text().strip().startswith("164."):
        raise SystemExit("Unexpected version in merge")
    tree = git("-C", source, "write-tree")
    run("python3", "urox/scripts/build.py", cwd=source)
    env = dict(os.environ, MOZCONFIG=str(source / "urox/native.mozconfig"),
               MOZBUILD_STATE_PATH=str(work / "state"), TMPDIR=str(work / "tmp"),
               MACH_TELEMETRY_NO_SUBMIT="1", MOZ_HEADLESS="1")
    run("python3", "urox/scripts/isolation.py", cwd=source, env=env)
    run("./mach", "python", "urox/scripts/smoke.py", work / "native/dist/bin/urox",
        cwd=source, env=env)
    if git("-C", source, "write-tree") != tree:
        raise SystemExit("Index changed during verification")
    run("git", "-C", source, "diff", "--exit-code")
    run("git", "-C", source, "commit", "-m", f"Merge upstream 164 at {sha[:12]}")
    return git("-C", source, "rev-parse", "HEAD")


def publish(source, base, commit, sha, version):
    branch = f"urox/sync-164-{sha[:12]}"
    # Preserve upstream history. Check only newly authored fork commits for credit.
    run("git", "log", "origin/urox/dev..HEAD", f"--format={FORMAT}", cwd=source)
    local = git("log", commit, "^origin/urox/dev", f"^{sha}", "--format=%an <%ae> | %cn <%ce>")
    if any(line != f"{OWNER} | {OWNER}" for line in local.splitlines()):
        raise SystemExit("Unexpected fork author or committer")
    run("git", "push", "origin", f"{commit}:refs/heads/{branch}")
    body = (f"Depends on {base}. Tracks upstream {version} at {sha}. "
            "The optimized build, container regression suite and desktop smoke test passed.")
    run("gh", "pr", "create", "--repo", REPO, "--base", base, "--head", branch,
        "--draft", "--title", f"Track upstream {version} at {sha[:12]}", "--body", body)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    work = args.work.resolve()
    if git("remote", "get-url", "upstream") != f"https://github.com/{UPSTREAM}.git":
        raise SystemExit("Review upstream remote")
    if git("remote", "get-url", "--push", "upstream") != "DISABLED":
        raise SystemExit("Review upstream push configuration")
    if git("remote", "get-url", "--push", "origin") != f"https://github.com/{REPO}.git":
        raise SystemExit("Review fork remote")
    train, sha, version = select_train()
    print(train, version, sha, flush=True)
    if args.check:
        return
    if not work.is_dir() or shutil.disk_usage(work).free < 35 * 1024**3:
        raise SystemExit("Review tracking workspace and disk reserve")
    last_check = work / "last-main"
    if train == "main" and last_check.exists():
        last = date.fromisoformat(last_check.read_text().strip())
        if (date.today() - last).days < 6:
            return
    state = work / "base"
    base = state.read_text().strip()
    run("git", "fetch", "--no-tags", "origin", "refs/heads/urox/dev:refs/remotes/origin/urox/dev")
    if base != "urox/dev":
        status = output("gh", "pr", "view", base, "--repo", REPO, "--json", "state", "--jq", ".state")
        if status == "MERGED":
            base = "urox/dev"
        elif status != "OPEN":
            raise SystemExit("Review closed dependency")
        else:
            run("git", "fetch", "--no-tags", "origin", f"refs/heads/{base}:refs/remotes/origin/{base}")
    tip = git("rev-parse", f"origin/{base}")
    included = subprocess.run(["git", "merge-base", "--is-ancestor", sha, tip],
                              stderr=subprocess.DEVNULL)
    if included.returncode == 0:
        if train == "main":
            last_check.write_text(date.today().isoformat())
        return
    run("git", "fetch", "--no-tags", "--shallow-since=2026-12-30T00:00:00Z", "upstream", sha)
    run("git", "merge-base", "--is-ancestor", "9daa6d541590e6429e0c7479999f485ef509bc89", sha)
    if not git("show", f"{sha}:{VERSION}").startswith("164."):
        raise SystemExit("Train moved")
    for key in ("GIT_AUTHOR", "GIT_COMMITTER"):
        os.environ[key + "_NAME"] = "xyozzz"
        os.environ[key + "_EMAIL"] = "252383598+xyozzz@users.noreply.github.com"
    commit = test_merge(work, tip, sha)
    publish(work / "src", base, commit, sha, version)
    with tempfile.NamedTemporaryFile(dir=work, mode="w", delete=False) as new:
        new.write(f"urox/sync-164-{sha[:12]}\n")
    os.replace(new.name, state)
    if train == "main":
        last_check.write_text(date.today().isoformat())


if __name__ == "__main__":
    main()
