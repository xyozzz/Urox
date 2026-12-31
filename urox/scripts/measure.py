"""Alternate native Linux builds on matching loopback pages. Requires psutil."""
import argparse
import json
import os
import queue
from statistics import median
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/":
            body = """<!doctype html><title>Start</title><script>
            onload = async () => {
              await fetch('/ready');
              setTimeout(() => location.replace('/page'), 1000);
            };
            </script>"""
        elif self.path == "/page":
            body = "<!doctype html><title>Load</title>" + "<p>Local fixture</p>" * 2000
            body += """<script>
            onload = () => setTimeout(() => {
              const entry = performance.getEntriesByType('navigation')[0];
              fetch('/done/' + entry.loadEventEnd);
            }, 0);
            </script>"""
        elif self.path == "/ready":
            self.server.events.put(time.monotonic())
            body = ""
        elif self.path.startswith("/done/"):
            self.server.events.put(float(self.path.split("/")[-1]))
            body = ""
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode())


def tree(root):
    return [root, *root.children(recursive=True)]


def cpu(root):
    samples = {}
    for proc in tree(root):
        try:
            times = proc.cpu_times()
            samples[proc.pid] = times.user + times.system
        except psutil.NoSuchProcess:
            continue
    return samples


def sample(binary, server, home):
    profile = home / "profile"
    profile.mkdir()
    env = dict(os.environ, HOME=str(home), XDG_CACHE_HOME=str(home / "cache"),
               XDG_CONFIG_HOME=str(home / "config"), XDG_DATA_HOME=str(home / "data"))
    start_url = f"http://127.0.0.1:{server.server_port}/"
    # Same initial navigation and startup surfaces, no remote welcome or preload.
    prefs = {
        "datareporting.policy.dataSubmissionEnabled": False,
        "datareporting.healthreport.uploadEnabled": False,
        "datareporting.usage.uploadEnabled": False,
        "browser.startup.homepage": start_url,
        "browser.startup.page": 1,
        "browser.newtabpage.enabled": True,
        "browser.newtab.preload": False,
        "browser.aboutwelcome.enabled": False,
        "browser.shell.checkDefaultBrowser": False,
        "browser.startup.homepage.abouthome_cache.enabled": False,
        "startup.homepage_welcome_url": "",
        "startup.homepage_welcome_url.additional": "",
    }
    (profile / "user.js").write_text("".join(
        f'user_pref("{key}", {json.dumps(value)});\n' for key, value in prefs.items()
    ))
    env["TMPDIR"] = str(home)
    args = [binary, "-headless", "-no-remote", "-profile", profile, start_url]
    server.events = queue.Queue()
    start = time.monotonic()
    with subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL) as child:
        try:
            ready = server.events.get(timeout=40)
            load = server.events.get(timeout=15)
            root = psutil.Process(child.pid)
            time.sleep(5)
            before = cpu(root)
            idle_start = time.monotonic()
            time.sleep(10)
            after = cpu(root)
            elapsed = time.monotonic() - idle_start
            seconds = sum(t - before.get(pid, 0) for pid, t in after.items())
            pss = 0
            for proc in tree(root):
                try:
                    pss += proc.memory_full_info().pss
                except psutil.NoSuchProcess:
                    continue
            if not server.events.empty() or child.poll() is not None or not load > 0:
                raise RuntimeError("Duplicate navigation, early exit or missing load event")
            return dict(startup_ms=round(1000 * (ready - start), 1),
                        page_ms=load, idle_core_pct=round(100 * seconds / elapsed, 2),
                        pss_mib=round(pss / 2**20, 1))
        finally:
            child.terminate()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("upstream", type=Path)
    parser.add_argument("urox", type=Path)
    parser.add_argument("--runs", type=int, default=10)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        if args.runs < 10:
            parser.error("Use at least ten measured pairs")
        results = {"upstream": [], "urox": []}
        for pair in range(args.runs + 1):
            for label in results:
                with tempfile.TemporaryDirectory() as directory:
                    row = sample(getattr(args, label).resolve(), server, Path(directory))
                if pair:
                    results[label].append(row)
                print(json.dumps(dict(build=label, pair=pair, **row)), flush=True)
        server.shutdown()
        for label, rows in results.items():
            for key in rows[0]:
                values = [row[key] for row in rows]
                print(json.dumps(dict(build=label, metric=key, n=len(values),
                                      low=min(values), median=median(values), high=max(values))))
