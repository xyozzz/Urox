"""Run with mach python against the Linux browser binary or artifact launcher."""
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
        const { Utils } = window.ChromeUtils.importESModule(
          "resource://services-settings/Utils.sys.mjs"
        );
        return {
          packagedSettings: Utils.LOAD_DUMPS,
          homeCache: prefs.getBoolPref("browser.startup.homepage.abouthome_cache.enabled"),
          siteRouting: prefs.getBoolPref("privacy.containers.switchDuringNavigation.enabled"),
          contentSandbox: window.Cc["@mozilla.org/sandbox/sandbox-settings;1"]
            .getService(window.Ci.mozISandboxSettings).effectiveContentSandboxLevel,
          name: Services.appinfo.name,
          id: Services.appinfo.ID,
          vendor: Services.appinfo.vendor,
          title: document.title,
          recording: Services.telemetry.canRecordBase || Services.telemetry.canRecordExtended,
          labs: Services.policies.isAllowed("FirefoxLabs"),
          fission: Services.appinfo.fissionAutostart,
          failures: arguments[0].filter(key =>
            prefs.getBoolPref(key, true) || !prefs.prefIsLocked(key)),
        };
    """, script_args=[LOCKED_OFF])
    print(result)
    assert result["name"] == NAME and result["vendor"] == NAME + " Project"
    assert result["id"] == "urox@xyozzz.github.io"
    assert result["packagedSettings"] and not result["homeCache"]
    assert result["siteRouting"] and result["contentSandbox"] > 0
    assert not result["recording"]
    assert not result["labs"] and result["fission"]
    assert not result["failures"], result["failures"]


def check_menu(client, screenshot):
    from marionette_driver.wait import Wait

    wait = Wait(client, timeout=6)
    button = client.find_element("id", "container-tab-button")
    assert button.is_displayed()
    assert client.execute_script("""
        const button = document.getElementById("container-tab-button");
        return [button.previousElementSibling, button.nextElementSibling]
                .some(node => node?.id == "star-button-box") &&
               getComputedStyle(button, "::before").borderTopStyle == "solid";
    """)
    assert client.execute_async_script("""
        const done = arguments[0];
        const { SearchService } = window.ChromeUtils.importESModule(
          "moz-src:///toolkit/components/search/SearchService.sys.mjs"
        );
        SearchService.init().then(() => {
          const engine = SearchService.defaultEngine;
          const ids = ["back-button", "forward-button", "stop-reload-button",
                       "star-button-box", "container-tab-button", "urlbar",
                       "downloads-button", "PanelUI-menu-button"];
          const rects = ids.map(id => document.getElementById(id).getBoundingClientRect());
          done(engine.name == "DuckDuckGo" &&
               document.documentElement.getAttribute("uidensity") == "compact" &&
               rects.every((r, i) => r.width > 0 && (!i || rects[i - 1].left < r.left)));
        });
    """)
    assert client.execute_script("""
        const color = id => getComputedStyle(document.getElementById(id)).backgroundColor;
        return color("nav-bar") == "rgb(27, 27, 28)" &&
          getComputedStyle(document.querySelector(".tab-background[selected]"))
            .borderTopLeftRadius == "8px";
    """), "Urox toolbar theme is not applied"
    if screenshot:
        screenshot.write_bytes(client.screenshot(format="binary", full=False))
    button.click()
    wait.until(lambda c: c.execute_script(
        'return document.getElementById("container-tab-menu").state == "open"'))
    entries = client.execute_script("""
        const menu = document.getElementById("container-tab-menu");
        return Array.from(menu.querySelectorAll("menuitem"), item => [
          item.getAttribute("data-usercontextid"), item.getAttribute("aria-current"),
          item.getAttribute("data-l10n-id")
        ]);
    """)
    assert entries[0][:2] == ["0", "true"]
    assert entries[-2][2] == "user-context-add-container2"
    assert entries[-1][2] == "user-context-manage-containers2"
    identity = int(entries[1][0])
    assert identity > 0
    with client.using_context("content"):
        original = set(client.window_handles)
    client.execute_script("""
        const menu = document.getElementById("container-tab-menu");
        menu.activateItem(menu.querySelector('[data-usercontextid="' + arguments[0] + '"]'));
    """, script_args=[identity])
    with client.using_context("content"):
        new_tab = wait.until(lambda c: set(c.window_handles) - original)
        client.switch_to_window(new_tab.pop())
    assert client.execute_script("return window.gBrowser.selectedTab.userContextId") == identity
    wait.until(lambda c: c.execute_script("""
        return document.getElementById("container-tab-menu").state == "closed";
    """))
    button.click()
    wait.until(lambda c: c.execute_script("""
        const selected = document.querySelector('#container-tab-menu [aria-current]');
        return selected?.dataset.usercontextid == window.gBrowser.selectedTab.userContextId;
    """))
    client.execute_script('document.getElementById("container-tab-menu").hidePopup()')
    with client.using_context("content"):
        for uri in ("about:newtab", "about:home"):
            if uri == "about:home":
                client.navigate(uri)
            print(client.execute_script("return [location.href, document.title]"))
            wait.until(lambda c: c.execute_script("""
                return document.querySelector("time")?.textContent.length >= 4 &&
                       document.getElementById("count")?.textContent.length > 0;
            """))
            assert client.execute_script("""
                const form = document.querySelector("form");
                return form.action == "https://duckduckgo.com/" &&
                       form.elements.q.type == "search" &&
                       document.links.length == 1 &&
                       document.querySelectorAll("img, iframe").length == 0 &&
                       performance.getEntriesByType("resource").every(r =>
                         !/^https?:/.test(r.name));
            """)
        # Add a shortcut, reload, then remove it.
        client.find_element("id", "add").click()
        client.find_element("id", "site-name").send_keys("Example")
        client.find_element("id", "site-url").send_keys("example.com")
        client.find_element("css selector", "dialog button[type=submit]").click()
        client.navigate("about:home")
        wait.until(lambda c: c.execute_script("""
            return document.links[1]?.href == "https://example.com/";
        """))
        client.execute_script('document.querySelectorAll(".site button")[1].click()')
        client.navigate("about:home")
        wait.until(lambda c: c.execute_script("return document.links.length == 1"))
    if screenshot:
        screenshot.with_suffix(".home.png").write_bytes(
            client.screenshot(format="binary", full=False))
    from marionette_driver.keys import Keys
    client.set_window_rect(width=520, height=620)
    client.execute_script("""
        window.Services.prefs.setIntPref("browser.display.document_color_use", 2);
    """)
    with client.using_context("content"):
        wait.until(lambda c: c.execute_script("""
            return matchMedia("(forced-colors: active)").matches &&
                   document.documentElement.scrollWidth <= innerWidth;
        """))
        field = client.find_element("css selector", "input")
        field.send_keys("local test", Keys.TAB)
        assert client.execute_script("return document.activeElement.tagName == 'BUTTON'")
    print("Container selection, narrow layout, high contrast and keyboard passed")


def check(binary, home, screenshot):
    profile = home / "profile"
    profile.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    (profile / "user.js").write_text(f'user_pref("marionette.port", {port});\n')
    env = dict(
        os.environ,
        HOME=str(home),
        MOZ_REMOTE_ALLOW_SYSTEM_ACCESS="1",
        MOZ_DISABLE_NONLOCAL_CONNECTIONS="1",
        XDG_CACHE_HOME=str(home / "cache"),
        XDG_CONFIG_HOME=str(home / "config"),
        XDG_DATA_HOME=str(home / "data"),
    )
    command = [binary.resolve(), "-no-remote", "-profile", profile,
               "--marionette", "about:robots"]
    with subprocess.Popen(command, env=env) as proc:
        try:
            client = Marionette(host="127.0.0.1", port=port)
            client.start_session(timeout=20)
            verify(client)
            check_menu(client, screenshot)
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
    parser.add_argument('--screenshot', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        check(args.binary, Path(directory), args.screenshot)
