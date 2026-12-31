"""Run with mach python against the Linux artifact launcher."""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import tempfile

from marionette_driver.marionette import Marionette


def verify(client):
    client.set_context("chrome")
    result = client.execute_script("""
        const { Services } = window;
        const prefs = Services.prefs;
        return {
          name: Services.appinfo.name,
          vendor: Services.appinfo.vendor,
          title: document.title,
          labs: Services.policies.isAllowed("FirefoxLabs"),
          fission: Services.appinfo.fissionAutostart,
          failures: arguments[0].filter(key =>
            prefs.getBoolPref(key, true) || !prefs.prefIsLocked(key)),
        };
    """, script_args=[LOCKED_OFF])
    print(result)
    assert result["name"] == NAME and result["vendor"] == NAME + " Project"
    assert not result["labs"] and result["fission"]
    assert not result["failures"], result["failures"]


def check(binary, home):
    profile = home / "profile"
    profile.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    (profile / "user.js").write_text(f'user_pref("marionette.port", {port});\n')
    env = dict(os.environ, HOME=str(home), MOZ_REMOTE_ALLOW_SYSTEM_ACCESS="1", XDG_CACHE_HOME=str(home / "cache"),
               XDG_CONFIG_HOME=str(home / "config"), XDG_DATA_HOME=str(home / "data"))
    command = [binary.resolve(), "-no-remote", "-profile", profile,
               "--marionette", "about:robots"]
    with subprocess.Popen(command, env=env) as proc:
        try:
            client = Marionette(host="127.0.0.1", port=port)
            client.start_session(timeout=20)
            verify(client)
            client.delete_session()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from brand import NAME
    LOCKED_OFF = [
        "datareporting.healthreport.uploadEnabled",
        "datareporting.usage.uploadEnabled",
        "datareporting.policy.dataSubmissionEnabled",
        "toolkit.telemetry.enabled",
        "toolkit.telemetry.unified",
        "toolkit.telemetry.archive.enabled",
        "app.shield.optoutstudies.enabled",
        "nimbus.rollouts.enabled",
        "browser.topsites.contile.enabled",
        "browser.urlbar.suggest.quicksuggest.sponsored",
        "browser.urlbar.sponsoredTopSites",
        "browser.newtabpage.activity-stream.showSponsored",
        "browser.newtabpage.activity-stream.showSponsoredTopSites",
        "browser.newtabpage.activity-stream.unifiedAds.adsFeed.enabled",
    ]
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    with tempfile.TemporaryDirectory() as directory:
        check(parser.parse_args().binary, Path(directory))
