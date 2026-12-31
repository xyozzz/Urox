"""Run the upstream 164 container regression tests and reject missing coverage."""
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BROWSER = Path("browser/components/contextualidentity/test/browser")
UNIT = Path("toolkit/components/contextualidentity/tests/unit")

# Check the individual cases as well as each file's result. An upstream rename
# requires a coverage review before the next merge can pass.
SUITES = {
    "xpcshell-test": {
        UNIT / "test_siteAssociations.js": ["includeSubdomains", "toggleSubdomains"],
    },
    "mochitest": {
        BROWSER / "browser_siteContainer_referrer.js": [
            "test_referrer_kept_without_switch",
            "test_referrer_dropped_on_switch",
            "test_referrer_dropped_on_switching_redirect",
        ],
        BROWSER / "browser_siteContainer_redirect.js": [
            "test_redirect_chain_per_container_cookies",
            "test_redirect_to_unbound_site_keeps_the_container",
        ],
        BROWSER / "browser_siteContainer_serviceworker.js": [
            "test_service_worker_registers_in_bound_container",
            "test_service_worker_controls_after_redirect_switch",
            "test_service_worker_intercepts_in_bound_container",
        ],
    },
}


def run(suite, files, logfile):
    for path, cases in files.items():
        source = (ROOT / path).read_text()
        for case in cases:
            if f"function {case}(" not in source:
                raise SystemExit(f"Review missing case {case} in {path}")
    options = []
    if suite == "mochitest":
        # The redirect fixture downloads two files. Keep the visible toolbar
        # button from opening a persistent panel during the headless test only.
        options = ["--setpref", "browser.download.alwaysOpenPanel=false"]
    subprocess.run(
        ["./mach", suite, "--headless", *options, "--log-raw", logfile, *files],
        cwd=ROOT, check=True,
    )
    passed = set()
    pending = {case for cases in files.values() for case in cases}
    with logfile.open() as stream:
        for line in stream:
            event = json.loads(line)
            if suite == "xpcshell-test" and event.get("action") == "test_status":
                if event.get("status") == "PASS":
                    pending.discard(event["subtest"])
            elif suite == "mochitest" and event.get("action") == "log":
                prefix = "Leaving test "
                message = event.get("message", "")
                if message.startswith(prefix):
                    pending.discard(message[len(prefix):])
            if event.get("action") != "test_end":
                continue
            if event["status"] not in ("OK", "PASS"):
                raise SystemExit(f"Isolation regression: {event['test']} {event['status']}")
            passed.add(Path(event["test"]).name)
    missing = {path.name for path in files} - passed
    if missing:
        raise SystemExit(f"Tests missing from {suite} results: {sorted(missing)}")
    if pending:
        raise SystemExit(f"Cases missing from {suite} results: {sorted(pending)}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as logs:
        for suite, files in SUITES.items():
            run(suite, files, Path(logs) / f"{suite}.jsonl")
    print("Container routing, referrer and service worker regressions passed.")
