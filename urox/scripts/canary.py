"""Exercise a synthetic volatile profile. Never point this at a user profile."""
import argparse
from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psutil
from marionette_driver.marionette import Marionette
from marionette_driver.wait import Wait

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporary import command

TAGS = ("url", "cookie", "local", "session", "body", "permission", "idb", "blob",
        "cache", "opfs", "file", "worker", "favicon", "form", "download")


def scan(root, tokens):
    """Report classes and paths only. Include names, UTF-16, WALs and mozLz4."""
    found = {}
    lz4 = ctypes.CDLL("liblz4.so.1").LZ4_decompress_safe
    lz4.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    lz4.restype = ctypes.c_int
    patterns = {k: (v.encode(), v.encode("utf-16le"), v.encode("utf-16be"))
                for k, v in tokens.items()}
    for path in root.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        name = str(path.relative_to(root))
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            continue
        if data.startswith(b"mozLz40\x00"):
            size = int.from_bytes(data[8:12], "little")
            if size > 64 * 1024**2:
                raise ValueError("Oversized session data")
            buf = ctypes.create_string_buffer(size)
            if lz4(data[12:], buf, len(data)-12, size) != size:
                raise ValueError("Invalid session data")
            data = buf.raw
        hits = [k for k, values in patterns.items()
                if tokens[k] in name or any(v in data for v in values)]
        if hits:
            for k, token in tokens.items():
                name = name.replace(token, "<" + k + ">")
            found[name] = hits
    return found


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.do_GET()

    def do_GET(self):
        port = self.server.server_port
        tokens = self.server.tokens
        mime = "text/html"
        if self.path.startswith(("/login", "/payment", "/hop")):
            payment = self.command == "POST"
            self.send_response(307 if payment else 302)
            if self.path.startswith("/hop"):
                if payment:
                    assert self.rfile.read(int(self.headers["Content-Length"])) == b"amount=1"
                location = f"http://localhost:{port}/callback"
            else:
                location = f"http://127.0.0.1:{port}/hop"
            self.send_header("Location", location)
            self.end_headers()
            return
        if self.path == "/callback":
            body = f"<title>{self.command}</title>Returned"
        elif self.path == "/icon.svg":
            mime = "image/svg+xml"
            body = ('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
                    '<title>' + tokens["favicon"] + '</title><rect width="16" height="16"/></svg>')
        elif self.path == "/worker.js":
            mime = "text/javascript"
            body = 'self.addEventListener("install", () => self.skipWaiting()); //' + tokens["worker"]
        elif self.path == "/download":
            mime = "application/octet-stream"
            body = tokens["download"]
        else:
            body = ('<!doctype html><link rel="icon" href="/icon.svg">'
                    '<title>' + tokens["body"] + '</title><input id="entry">'
                    '<a href="/login" id="login">Login</a>'
                    '<a href="http://127.0.0.1:' + str(port) + '/other" id="cross">Other site</a>'
                    '<form method="post" action="/payment"><input name="amount" value="1">'
                    '<button id="pay">Pay</button></form>'
                    '<a href="/download" download="' + tokens["file"] + '.bin" id="save">Save</a>')
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "max-age=3600")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body.encode())


def chrome(client, script, *args):
    with client.using_context("chrome"):
        return client.execute_script(script, script_args=list(args))


def tab_id(client):
    return chrome(client, "return window.gBrowser.selectedTab.userContextId")


def state(client, identity, origin, permission, seed=False):
    return chrome(client, """
        const [id, origin, permission, seed] = arguments;
        const { Services, Cc, Ci } = window;
        const attrs = {userContextId: id};
        const principal = Services.scriptSecurityManager.createContentPrincipal(
            Services.io.newURI(origin), attrs);
        if (seed) {
            Services.perms.addFromPrincipal(principal, permission, Ci.nsIPermissionManager.ALLOW_ACTION);
        }
        const regs = Cc["@mozilla.org/serviceworkers/manager;1"]
            .getService(Ci.nsIServiceWorkerManager).getAllRegistrations();
        const { ContextualIdentityService: cis } = window.ChromeUtils.importESModule(
            "moz-src:///toolkit/components/contextualidentity/ContextualIdentityService.sys.mjs");
        let workers = 0;
        for (let i=0; i<regs.length; i++) {
            const reg = regs.queryElementAt(i, Ci.nsIServiceWorkerRegistrationInfo);
            if (reg.principal.originAttributes.userContextId == id) workers++;
        }
        return {
            identity: !!cis.getPublicIdentityFromId(id),
            cookies: Services.cookies.getCookiesFromHost("localhost", attrs).length,
            permission: Services.perms.testPermissionFromPrincipal(principal, permission),
            workers,
        };
    """, identity, origin, permission, seed)


def seed(client, tokens):
    result = client.execute_async_script("""
        const [t, done] = arguments;
        (async () => {
          document.cookie = "marker=" + t.cookie + "; Path=/; Max-Age=3600; SameSite=Lax";
          localStorage.marker = t.local;
          sessionStorage.marker = t.session;
          await new Promise((resolve, reject) => {
            const req = indexedDB.open(t.idb, 1);
            req.onupgradeneeded = () => req.result.createObjectStore("test")
              .put(new Blob([t.blob]), "example");
            req.onerror = () => reject(req.error);
            req.onsuccess = () => { req.result.close(); resolve(); };
          });
          await (await caches.open("test")).put("/item", new Response(t.cache));
          const dir = await navigator.storage.getDirectory();
          const file = await dir.getFileHandle(t.file, {create:true});
          const writer = await file.createWritable();
          await writer.write(t.opfs);
          await writer.close();
          await navigator.serviceWorker.register("/worker.js");
          await navigator.serviceWorker.ready;
          return document.cookie.includes(t.cookie) && localStorage.marker == t.local;
        })().then(done, err => done(String(err)));
    """, script_args=[tokens])
    assert result is True, result
    client.find_element("id", "entry").send_keys(tokens["form"])


def browser_pid(child):
    for p in psutil.Process(child.pid).children(recursive=True):
        try:
            if p.name() in ("urox", "urox-bin") and "-profile" in p.cmdline():
                return p.pid
        except psutil.NoSuchProcess:
            pass
    raise RuntimeError("No volatile browser parent")


@contextmanager
def session(binary):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with subprocess.Popen(command(binary, port)) as proc:
        try:
            client = Marionette(host="127.0.0.1", port=port)
            client.start_session(timeout=25)
            pid = browser_pid(proc)
            protection = chrome(client, """
                return [
                  window.Services.appinfo.fissionAutostart,
                  window.Cc["@mozilla.org/sandbox/sandbox-settings;1"]
                    .getService(window.Ci.mozISandboxSettings).effectiveContentSandboxLevel,
                  window.Services.dirsvc.get("ProfD", window.Ci.nsIFile).path,
                  window.Services.prefs.getBoolPref("permissions.isolateBy.userContext")
                ];
            """)
            assert protection == [True, 6, "/tmp/urox/profile", True], protection
            mounts = Path(f"/proc/{pid}/mountinfo").read_text().splitlines()
            writable = {row.split(" - ")[1].split()[0] for row in mounts
                        if "rw" in row.split()[5].split(",")}
            assert writable <= {"tmpfs", "devtmpfs", "devpts", "proc"}, writable
            print("writable", sorted(writable), "protection", protection)
            yield client, proc, pid
        finally:
            if proc.poll() is None:
                proc.kill()


def typed(client, url):
    """Load as the address bar does."""
    chrome(client, "window.openTrustedLinkIn(arguments[0], 'current')", url)


def settled(client, identity, origin, permission):
    """Wait for every record to go. Cleanup runs twice, ten seconds apart."""
    start = time.monotonic()
    while True:
        left = state(client, identity, origin, permission)
        waited = round(time.monotonic() - start, 1)
        if not any(left.values()) or waited > 20:
            print("records", left, "after", waited, "s", flush=True)
            return left
        time.sleep(0.5)


def tabs(client):
    return chrome(client, """
        return window.gBrowser.tabs.map(
          tab => [tab.userContextId, tab.linkedBrowser.currentURI.spec]);
    """)


def temporaries(client):
    return chrome(client, """
        const { ContextualIdentityService: cis } = window.ChromeUtils.importESModule(
          "moz-src:///toolkit/components/contextualidentity/ContextualIdentityService.sys.mjs");
        return [...cis._temporary.keys()];
    """)


def routes(binary, server):
    """Check which container each way of opening a page uses."""
    server.tokens = {tag: "ux" + secrets.token_hex(12) for tag in TAGS}
    first = f"http://localhost:{server.server_port}/first"
    other = f"http://127.0.0.1:{server.server_port}/other"
    with session(binary) as (client, proc, pid):
        wait = Wait(client, timeout=12)

        def opened(before, url):
            def find(_):
                new = [t for t in tabs(client) if t not in before and t[1] == url]
                return new[0][0] if new else None
            return wait.until(find)

        def select(identity):
            chrome(client, """
                const g = window.gBrowser;
                g.selectedTab = g.tabs.find(tab => tab.userContextId == arguments[0]);
            """, identity)
            client.switch_to_window(next(
                h for h in client.window_handles
                if (client.switch_to_window(h), tab_id(client))[1] == identity
                and client.execute_script("return document.visibilityState") == "visible"))

        client.navigate(first)
        a = tab_id(client)
        seed(client, server.tokens)

        client.find_element("id", "cross").click()
        wait.until(lambda c: c.get_url() == other)
        assert tab_id(client) == a, "link left its container"
        client.go_back()
        wait.until(lambda c: c.get_url() == first)

        used = {a}
        for button in ("middle", "typed", "home", "popup"):
            select(a)
            before = tabs(client)
            if button == "middle":
                client.actions.sequence("pointer", "mouse", {"pointerType": "mouse"}).click(
                    client.find_element("id", "cross"), 1).perform()
            elif button == "home":
                client.navigate("about:home")
                typed(client, other)
            else:
                if button == "popup":
                    client.navigate(first)
                    before = tabs(client)
                    client.execute_script("window.pop = window.open('/popup', '', 'popup')",
                                          sandbox=None)
                    wait.until(lambda c: chrome(c, """
                        return [...window.Services.wm.getEnumerator("navigator:browser")].some(
                          w => w != window && w.gBrowser?.selectedTab.userContextId == arguments[0]);
                    """, a))
                typed(client, other)
            new = opened(before, other)
            print("route", button, a, "->", new)
            assert new and new not in used, f"{button} shared a container"
            used.add(new)

        # A download which never gets a tab must not keep a container.
        select(a)
        typed(client, other.replace("/other", "/download"))
        time.sleep(1)
        storage = Path(f"/proc/{pid}/root/tmp/urox/profile/storage/default")
        assert list(storage.glob(f"*userContextId={a}*"))
        chrome(client, """
            for (const w of window.Services.wm.getEnumerator("navigator:browser")) {
              if (w != window) w.close();
            }
            const g = window.gBrowser;
            g.addTrustedTab("about:blank");
            for (const tab of g.tabs.filter(t => t.userContextId == arguments[0])) {
              g.removeTab(tab);
            }
        """, a)
        client.switch_to_window(client.window_handles[-1])
        Wait(client, timeout=20).until(lambda c: a not in temporaries(c))
        time.sleep(2)
        left = [p.name for p in storage.glob(f"*userContextId={a}*")]
        gone = settled(client, a, first.rsplit("/", 1)[0], server.tokens["permission"])
        print("closed", gone, "storage", left)
        assert not left and not any(gone.values())
        names = Path(f"/proc/{pid}/root/tmp/urox/profile/containers.json")
        assert not names.exists() or "Temporary" not in names.read_text()
        stop(client, proc, pid, False)


def stop(client, proc, pid, kill):
    if kill:
        os.kill(pid, 9)
    else:
        chrome(client, """
            window.setTimeout(() => window.Services.startup.quit(
              window.Ci.nsIAppStartup.eForceQuit), 100);
        """)
    result = proc.wait(timeout=30)
    print("exit", result)
    assert (result != 0) == kill
    assert not psutil.pid_exists(pid)


def exercise(binary, server, kill):
    tokens = {tag: "ux" + secrets.token_hex(12) for tag in TAGS}
    server.tokens = tokens
    origin = f"http://localhost:{server.server_port}"
    url = origin + "/" + tokens["url"]
    with session(binary) as (client, proc, pid):
        wait = Wait(client, timeout=12)
        client.navigate(url)
        initial = tab_id(client)
        print("initial", initial)
        assert initial
        seed(client, tokens)
        seeded = state(client, initial, origin, tokens["permission"], True)
        print("seeded", seeded)
        assert all(seeded.values())
        # Pin only the disposable tmpfs for post-exit forensics. Close the
        # extra reference before launching a fresh process.
        fd = os.open(f"/proc/{pid}/root/tmp", os.O_DIRECTORY)
        try:
            root = Path(f"/proc/self/fd/{fd}")
            client.find_element("id", "save").click()
            time.sleep(2)
            print("live", scan(root, tokens))
            chrome(client, 'window.DownloadsPanel?.hidePanel()')
            for element, method in (("login", "GET"), ("pay", "POST")):
                client.find_element("id", element).click()
                wait.until(lambda c: c.title == method)
                assert tab_id(client) == initial
                assert tokens["cookie"] in client.execute_script("return document.cookie")
                client.navigate(url)
            print("302 login and 307 payment returned")
            if not kill:
                first = client.current_window_handle
                handles = set(client.window_handles)
                chrome(client, """
                    const g = window.gBrowser;
                    g.selectedTab = g.addTrustedTab("about:blank");
                """)
                second = wait.until(lambda c: set(c.window_handles) - handles).pop()
                client.switch_to_window(second)
                wait.until(lambda c: c.get_url() == "about:blank")
                client.navigate(url)
                print("sibling origin", client.execute_script("return location.origin"))
                wait.until(lambda c: c.get_url() == url)
                fresh = tab_id(client)
                print("fresh", fresh)
                assert fresh and fresh != initial
                assert client.execute_script("""
                    document.cookie = "sibling=alive; Path=/";
                    return !document.cookie.includes("marker=") && !localStorage.marker;
                """)
                client.switch_to_window(first)
                client.close()
                client.switch_to_window(second)
                cleared = settled(client, initial, origin, tokens["permission"])
                print("closed", cleared, "residue", scan(root, tokens))
                assert "sibling=alive" in client.execute_script("return document.cookie")
                print("sibling intact")
            stop(client, proc, pid, kill)
            print("held mount after", "kill" if kill else "exit", scan(root, tokens))
        finally:
            os.close(fd)
    with session(binary) as (client, proc, pid):
        residue = scan(Path(f"/proc/{pid}/root/tmp"), tokens)
        print("restart", residue)
        assert not residue
        client.navigate(origin + "/fresh")
        assert client.execute_async_script("""
            const done = arguments[0];
            (async () => !document.cookie && !localStorage.marker && !sessionStorage.marker &&
              !(await navigator.serviceWorker.getRegistrations()).length &&
              !(await indexedDB.databases()).length && !(await caches.keys()).length &&
              !(await (await navigator.storage.getDirectory()).keys().next()).value
            )().then(done);
        """)
        stop(client, proc, pid, False)
    if not kill:
        assert not any(cleared.values()), cleared


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--case", choices=("routes", "close", "kill"), action="append")
    args = parser.parse_args()
    failed = []
    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for case in args.case or ("routes", "close", "kill"):
            print("CASE", case, flush=True)
            try:
                if case == "routes":
                    routes(args.binary, server)
                else:
                    exercise(args.binary, server, case == "kill")
            except Exception:
                import traceback
                traceback.print_exc()
                failed.append(case)
        server.shutdown()
    if failed:
        sys.exit(f"Canary failure: {failed}")
    print("Assertions passed. Review reported residue.")
