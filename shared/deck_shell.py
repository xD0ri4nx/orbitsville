"""Manifest-driven program selector with a bounded live endpoint check."""
import argparse
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from shared.celestrak import TTL, read
from shared.paths import cache_dir
from shared.space_wx import offset
from shared.websdr import receiver_url, receiver_urls

PROGRAMS = Path(__file__).resolve().parents[1] / "programs"


def receiver_status():
    url = receiver_url(receiver_urls("ORBITSVILLE_EME_SDR")[0])
    with socket.create_connection((url.hostname, url.port or (443 if url.scheme == "https" else 80)),
                                  timeout=0.8):
        return "REACHABLE"


def cache_status():
    now = time.time()
    fresh = sum(0 <= now - read(path).get("fetched", 0) < TTL
                for path in cache_dir().glob("gp-*.json"))
    return f"{fresh} FRESH" if fresh else "EMPTY OR STALE"


def audio_status():
    pactl = shutil.which("pactl")
    if sys.platform == "darwin" or not pactl:
        return "PCM"
    result = subprocess.run([pactl, "info"], capture_output=True, timeout=0.8)
    return "PULSE COMPATIBLE" if result.returncode == 0 else "PCM"


def post():
    checks = {"NTP": lambda: f"{offset():+.3f}s", "CELESTRAK": cache_status,
              "WEBSDR": receiver_status, "AUDIO": audio_status}
    results = queue.Queue()
    def probe(name, check):
        try:
            status = check()
        except (OSError, ValueError, subprocess.SubprocessError):
            status = "UNAVAILABLE"
        results.put((name, status))
    deadline = time.monotonic() + 1
    status = dict.fromkeys(checks, "TIMEOUT")
    for item in checks.items():
        threading.Thread(target=probe, args=item, daemon=True).start()
    for _ in checks:
        try:
            name, result = results.get(timeout=max(0, deadline-time.monotonic()))
            status[name] = result
        except queue.Empty:
            break
    return "  ".join(f"{key} {value}" for key,value in status.items())


def main():
    manifests = [json.loads(p.read_text()) for p in sorted(PROGRAMS.glob("*/manifest.json"))]
    parser = argparse.ArgumentParser(description="Orbitsville cyberdeck program loader")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--crt", action="store_true")
    group.add_argument("--no-crt", action="store_true")
    parser.add_argument("--skip-post", action="store_true", help="skip endpoint and runtime checks")
    args = parser.parse_args()
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        parser.exit(2, "The program loader requires an interactive terminal.\n")
    print("ORBITSVILLE / PROGRAM LOADER", flush=True)
    if not args.skip_post:
        print(post())
    for i, m in enumerate(manifests, 1):
        print(f"{i}  {m['id']:14} {m['class']:15} {m['mu']} MU  {m['protocol']}")
    while True:
        try:
            choice = input(f"Load program [1–{len(manifests)} / q] > ").strip().lower()
        except EOFError:
            return
        if choice == "q":
            return
        for i, m in enumerate(manifests, 1):
            if choice in (str(i), m["slug"]):
                app = "orbitsville-" + m["slug"]
                terminal = ["--crt"] if args.crt else ["--no-crt"] if args.no_crt else []
                os.execvp(app, [app, *terminal])


if __name__ == "__main__":
    main()
