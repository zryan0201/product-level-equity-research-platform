"""Install or run the local ProductIntel snapshot on Windows, macOS and Linux."""

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
VITE = FRONTEND / "node_modules/vite/bin/vite.js"
HOST = "127.0.0.1"
HTTP = build_opener(ProxyHandler({}))  # Local checks must not go through a corporate proxy.


def free_port(start, end):
    for port in range(start, end + 1):
        with socket.socket() as sock:
            try:
                sock.bind((HOST, port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"No free local port in {start}-{end}.")


def ready(url, process=None):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError(f"Server exited before {url} became ready. See the log above.")
        try:
            with HTTP.open(url, timeout=2) as response:
                return response.read()
        except HTTPError as error:
            raise RuntimeError(f"Startup check failed for {url}: {error}") from error
        except (URLError, ConnectionError, TimeoutError):
            # Docker may bind the host port before the container accepts connections.
            time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url}.")


def check_api(base, process=None):
    health = json.loads(ready(base + "/health", process))
    count = health["counts"]["companies"]
    if health["status"] != "ok" or not count:
        raise RuntimeError("The SQLite snapshot is empty or unavailable.")
    search = json.loads(ready(base + "/search?q=CIEN", process))
    if not any(r["ticker"] == "CIEN" for r in search["results"]):
        raise RuntimeError("Search failed. Check SQLite FTS5 support and product_intel.db.")
    # Health alone doesn't validate the independently checksummed JSON snapshots.
    for ticker, path, status in (
        ("CIEN", "information", "evidence_available"),
        ("PLTR", "offerings", "available"),
        ("MSFT", "product-revenue", "named_revenue_available"),
        ("PLTR", "quarterly-update", "verified"),
    ):
        data = json.loads(ready(f"{base}/companies/{ticker}/{path}", process))
        if data.get("ticker") != ticker or data.get("status") != status:
            raise RuntimeError(f"Could not verify {ticker}/{path}. Check the committed data files.")
    print(f"Verified {count} companies, search and all four evidence stores.", flush=True)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Prepare .venv and reinstall locked frontend dependencies")
    parser.add_argument("--check", action="store_true", help="Start both servers, check the snapshot, then exit")
    parser.add_argument("--browser-test", action="store_true", help="Replay the Chrome demo and exit (requires Chrome)")
    args = parser.parse_args()
    node = shutil.which("node")
    if sys.version_info < (3, 11) or not node:
        raise RuntimeError("Install Python 3.11+ and Node.js 22.12+ with npm.")
    version = subprocess.check_output([node, "-p", "process.versions.node"], text=True)
    if tuple(map(int, version.strip().split(".")[:2])) < (22, 12):
        raise RuntimeError("Install Node.js 22.12 or later.")
    if args.install:
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            raise RuntimeError("Install npm with Node.js.")
        if not PYTHON.is_file():
            subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
        subprocess.run([PYTHON, "-m", "pip", "install", "-r", "requirements-serve.txt"], cwd=ROOT, check=True)
        subprocess.run([npm, "ci", "--no-fund", "--no-audit"], cwd=FRONTEND, check=True)
    if not PYTHON.is_file() or not VITE.is_file():
        raise RuntimeError("First run: add --install to prepare the local dependencies.")

    api_port, web_port = free_port(8000, 8099), free_port(5173, 5199)
    api, web = f"http://{HOST}:{api_port}", f"http://{HOST}:{web_port}"
    env = dict(os.environ, VITE_API_BASE=api, UI_BASE=web, API_BASE=api, PYTHONUTF8="1")
    children = []
    try:
        backend = subprocess.Popen([PYTHON, "-m", "uvicorn", "app.main:app", "--host", HOST,
                                    "--port", str(api_port), "--log-level", "warning"], cwd=ROOT, env=env)
        children.append(backend)
        check_api(api, backend)
        frontend = subprocess.Popen([node, VITE, "--host", HOST, "--port", str(web_port),
                                     "--strictPort"], cwd=FRONTEND, env=env)
        children.append(frontend)
        if b'id="root"' not in ready(web, frontend):
            raise RuntimeError("The web server did not return the app.")
        print(f"ProductIntel: {web}   API: {api}/docs", flush=True)
        if args.browser_test:
            subprocess.run([node, "scripts/verify-demo.mjs"], cwd=FRONTEND, env=env, check=True)
        elif not args.check:
            print("Press Ctrl+C here to stop both servers.", flush=True)
            while all(p.poll() is None for p in children):
                time.sleep(0.5)
            raise RuntimeError("A server exited unexpectedly.")
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        pass
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ProductIntel: {exc}")
