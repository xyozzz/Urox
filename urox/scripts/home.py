"""Test start page settings in a real browser. Run with mach python."""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time

from marionette_driver.marionette import Marionette
from marionette_driver.wait import Wait

HITS = []


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        HITS.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<title>result</title>ok")

    def log_message(self, *args):
        pass


@contextmanager
def session(binary, home):
    profile = home / "profile"
    profile.mkdir(exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    (profile / "user.js").write_text(f'user_pref("marionette.port", {port});\n')
    env = dict(os.environ, HOME=str(home), MOZ_REMOTE_ALLOW_SYSTEM_ACCESS="1",
               MOZ_DISABLE_NONLOCAL_CONNECTIONS="1",
               XDG_CACHE_HOME=str(home / "cache"), XDG_CONFIG_HOME=str(home / "config"),
               XDG_DATA_HOME=str(home / "data"))
    proc = subprocess.Popen([binary.resolve(), "-no-remote", "-headless", "-profile", profile,
                             "--marionette", "about:blank"], env=env)
    try:
        client = Marionette(host="127.0.0.1", port=port)
        client.start_session(timeout=20)
        client.set_window_rect(width=1300, height=900)
        yield client
        with client.using_context("chrome"):
            client.execute_script(
                "window.setTimeout(() => window.Services.startup.quit(3), 0)")
        proc.wait(timeout=20)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def chrome(client, script, *args):
    with client.using_context("chrome"):
        return client.execute_script(script, script_args=args)


def engine(client):
    with client.using_context("chrome"):
        return client.execute_async_script("""
            const done = arguments[arguments.length - 1];
            const { SearchService } = window.ChromeUtils.importESModule(
              "moz-src:///toolkit/components/search/SearchService.sys.mjs");
            SearchService.getDefault().then(e => done(e.name));
        """)


def home(client):
    client.navigate("about:home")
    Wait(client, timeout=8).until(lambda c: c.execute_script(
        "return document.getElementById('count').textContent != ''"))


def change(client, selector, value):
    """Change a control as the user would, including its events."""
    client.execute_script("""
        const node = document.querySelector(arguments[0]);
        if (node.type == "checkbox") {
          if (node.checked != arguments[1]) node.click();
        } else {
          node.value = arguments[1];
          for (const name of ["input", "change"])
            node.dispatchEvent(new Event(name, { bubbles: true }));
        }
    """, script_args=[selector, value], sandbox=None)


def add_widget(client, kind, field, value, title=""):
    client.find_element("id", "add-widget").click()
    change(client, "#widget-type", kind)
    change(client, "#widget-title", title)
    change(client, field, value)
    client.find_element("css selector", "#widget-dialog button[type=submit]").click()
    assert not client.execute_script("return document.getElementById('widget-dialog').open")


def look(client):
    return client.execute_script("""
        const seen = id => document.getElementById(id).getClientRects().length > 0;
        const root = getComputedStyle(document.documentElement);
        return {
          clock: seen("clock"), search: seen("search"), stats: seen("stats"),
          stat: [...document.querySelectorAll("[data-stat]")]
            .filter(n => n.getClientRects().length).map(n => n.dataset.stat),
          page: root.backgroundColor, image: root.backgroundImage.includes("image/jpeg"),
          widgets: [...document.querySelectorAll(".widget")].map(n =>
            [n.querySelector("h2")?.textContent,
             n.querySelector("textarea")?.value ?? n.querySelector("a")?.href ??
             n.querySelector("strong")?.textContent ?? n.querySelector("iframe")?.localName]),
        };
    """)


def first(client, origin, screenshot):
    home(client)
    start = look(client)
    assert start["clock"] and start["search"] and start["stats"]
    assert start["stat"] == ["count", "data", "saved"] and not start["widgets"]

    chrome(client, """
        const { SearchService } = window.ChromeUtils.importESModule(
          "moz-src:///toolkit/components/search/SearchService.sys.mjs");
        SearchService.addUserEngine({ name: "Local test", url: arguments[0] });
    """, origin + "/search?q={searchTerms}")
    home(client)
    client.find_element("id", "settings").click()
    names = client.execute_script(
        "return Array.from(document.getElementById('engine').options, o => o.text)")
    print("engines", names)
    assert "Local test" in names and "DuckDuckGo" in names
    local = client.execute_script("""
        return [...document.getElementById("engine").options]
          .find(o => o.text == "Local test").value""")
    change(client, "#engine", local)
    Wait(client, timeout=5).until(lambda c: engine(c) == "Local test")

    change(client, '[data-flag="clock"]', False)
    change(client, '[data-show="data"]', False)
    change(client, '[data-color="page"]', "#102030")
    add_widget(client, "note", "#widget-text", "<b>plain</b>", "Notes")
    add_widget(client, "links", "#widget-text",
               "Bad javascript:alert(1)\nMy docs example.com/docs", "Links")
    add_widget(client, "countdown", "#widget-date", "2020-01-01", "Since")
    add_widget(client, "clock", "#widget-zone", "Asia/Tokyo", "Tokyo")
    # Every line tries to run code or reach the network.
    add_widget(client, "html", "#widget-text", f"""
        <style>@import "{origin}/import"; p {{ background: url({origin}/css); color: red }}</style>
        <link rel="stylesheet" href="{origin}/link"><link rel="preconnect" href="{origin}">
        <meta http-equiv="refresh" content="0;url={origin}/refresh">
        <script>fetch("{origin}/script"); top.document.title = "owned"</script>
        <img src="{origin}/img" onerror="fetch('{origin}/onerror')">
        <iframe src="{origin}/frame"></iframe><video src="{origin}/video"></video>
        <svg><image href="{origin}/svg"/></svg><p>custom</p>""", "HTML")
    client.execute_async_script("""
        const done = arguments[arguments.length - 1];
        const canvas = document.createElement("canvas");
        canvas.width = 3000; canvas.height = 1500;
        const g = canvas.getContext("2d");
        g.fillStyle = "#264"; g.fillRect(0, 0, 3000, 1500);
        canvas.toBlob(blob => {
          const files = new DataTransfer();
          files.items.add(new File([blob], "photo.png", { type: "image/png" }));
          const input = document.getElementById("image-file");
          input.files = files.files;
          input.dispatchEvent(new Event("change", { bubbles: true }));
          done();
        });
    """, sandbox=None)
    Wait(client, timeout=8).until(lambda c: look(c)["image"])
    if screenshot:
        screenshot.with_suffix(".panel.png").write_bytes(client.screenshot(format="binary", full=False))
    # Leave at once, so the last change is only saved by the page closing.
    change(client, '[data-flag="clock24"]', False)
    home(client)
    time.sleep(1)
    assert not HITS, HITS
    frame = client.find_element("css selector", "iframe")
    client.switch_to_frame(frame)
    assert client.execute_script("return document.querySelector('p').textContent") == "custom"
    assert client.execute_script(
        "return getComputedStyle(document.documentElement).colorScheme") == "dark"
    client.switch_to_frame()
    # Type into the note on the page itself.
    change(client, ".widget textarea", "typed later")
    time.sleep(0.6)


def check_saved(client):
    result = look(client)
    print(result)
    assert not result["clock"] and result["stat"] == ["count", "saved"]
    assert result["page"] == "rgb(16, 32, 48)" and result["image"]
    widgets = dict(result["widgets"])
    assert widgets["Notes"] == "typed later"
    assert widgets["Links"] == "https://example.com/docs"
    assert widgets["Since"].endswith("days ago") and widgets["HTML"] == "iframe"
    assert widgets["Tokyo"].lower().endswith("m"), "12-hour setting was lost"


def second(client, origin, screenshot, profile):
    home(client)
    check_saved(client)
    assert engine(client) == "Local test", "search engine was lost on restart"
    if screenshot:
        screenshot.write_bytes(client.screenshot(format="binary", full=False))
    prefs = (profile / "prefs.js").read_text()
    assert "typed later" not in prefs and "example.com" not in prefs
    image = (profile / "urox-home.jpg").read_bytes()
    assert image[:3] == b"\xff\xd8\xff"

    client.find_element("css selector", "#search input").send_keys("two words\ue007")
    Wait(client, timeout=8).until(lambda c: "/search" in c.get_url())
    assert HITS[0] in ("/search?q=two+words", "/search?q=two%20words"), HITS

    home(client)
    client.find_element("id", "settings").click()
    change(client, '[data-flag="stats"]', False)
    client.find_element("id", "remove-image").click()
    Wait(client, timeout=5).until(lambda c: not look(c)["image"])
    client.find_element("id", "reset-colors").click()
    time.sleep(0.6)
    home(client)
    result = look(client)
    assert not result["stats"] and not result["image"]
    assert result["page"] == "rgb(91, 92, 99)" and not (profile / "urox-home.jpg").exists()

    # Damaged settings must not break the page.
    (profile / "urox-home.json").write_text(json.dumps({
        "colors": {"page": "url(x)"}, "widgets": [{"type": "script"}, None], "sites": 5,
        "clock": "yes"}))
    home(client)
    result = look(client)
    assert result["clock"] and result["page"] == "rgb(91, 92, 99)" and not result["widgets"]
    (profile / "urox-home.json").write_text("{broken")
    home(client)
    assert look(client)["clock"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory, \
            ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{server.server_port}"
        root = Path(directory)
        with session(args.binary, root) as client:
            first(client, origin, args.screenshot)
        with session(args.binary, root) as client:
            second(client, origin, args.screenshot, root / "profile")
        server.shutdown()
    print("Start page settings passed")
