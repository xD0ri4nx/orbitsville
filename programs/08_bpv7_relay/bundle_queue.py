"""Durable BPv7 spool and ISS-gated HTTP convergence-layer handoff."""

import argparse
import contextlib
import fcntl
import os
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

from bpv7 import dtn_milliseconds, encode, endpoint
from shared.ephem_utils import ISS, PassTracker, pass_lines
from shared.hud import panel
from shared.paths import publish, read_snapshot, state_dir

SNAPSHOT = "dtn.json"
MAX_PAYLOAD = 1024 * 1024


@contextlib.contextmanager
def database():
    with contextlib.closing(sqlite3.connect(state_dir() / "bundles.sqlite3", timeout=5)) as db:
        with db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS bundles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    destination TEXT NOT NULL,
                    expires INTEGER NOT NULL,
                    wire BLOB NOT NULL
                )
            """)
            yield db


def enqueue(source, destination, lifetime, payload):
    endpoint(source)
    endpoint(destination)
    if not 1 <= lifetime <= 30 * 24 * 3600:
        raise ValueError("Lifetime must be between 1 second and 30 days")
    created = dtn_milliseconds()
    with database() as db:
        cursor = db.execute("INSERT INTO bundles(destination, expires, wire) VALUES (?, ?, ?)",
                            (destination, created + lifetime * 1000, b""))
        key = cursor.lastrowid
        wire = encode(source, destination, created, key, lifetime * 1000, payload)
        db.execute("UPDATE bundles SET wire = ? WHERE id = ?", (wire, key))
    return key


def peer_url():
    peer = os.environ.get("ORB_DTN_PEER", "").rstrip("/")
    if not peer:
        return None
    parsed = urlsplit(peer)
    if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.query
            or parsed.fragment or parsed.username):
        raise ValueError("ORB_DTN_PEER must be the HTTP(S) base URL of a dtn7-rs peer")
    return f"{peer}/push"


def read_queue():
    with database() as db:
        expired = db.execute("DELETE FROM bundles WHERE expires <= ?", (dtn_milliseconds(),)).rowcount
        bundle = db.execute("SELECT id, wire FROM bundles ORDER BY id LIMIT 1").fetchone()
        return bundle, expired


def forward(peer, bundle):
    key, wire = bundle
    response = requests.post(peer, data=wire, headers={"Content-Type": "application/cbor"},
                             timeout=10, allow_redirects=False)
    response.raise_for_status()
    if not 200 <= response.status_code < 300:
        raise requests.RequestException(f"Unexpected peer HTTP status {response.status_code}")
    with database() as db:
        db.execute("DELETE FROM bundles WHERE id = ?", (key,))
    return f"Bundle {key} accepted by configured peer"


class Forwarder:
    def __init__(self, peer):
        self.peer = peer
        self.tracker = PassTracker(ISS)
        self.retry_at = 0
        self.result = ""

    def lines(self):
        bundle, expired = read_queue()
        orbit = self.tracker.current()
        if expired:
            self.result = f"Expired bundles removed: {expired}"
        if "error" in orbit or orbit["el"] <= 0:
            gate = "HOLD / ISS PASS UNAVAILABLE" if "error" in orbit else "HOLD / OCCLUDED"
        elif not self.peer:
            gate = "HOLD / SET ORB_DTN_PEER"
        else:
            gate = "PASS OPEN"
            if bundle and time.monotonic() >= self.retry_at:
                try:
                    self.result = forward(self.peer, bundle)
                except requests.RequestException as error:
                    self.result = f"Peer unavailable: {error}"
                    self.retry_at = time.monotonic() + 15
        publish(SNAPSHOT, gate=gate, result=self.result)
        return pass_lines(orbit) + [gate]


def queue_lines():
    with database() as db:
        rows = db.execute("SELECT id, destination, expires FROM bundles ORDER BY id LIMIT 100").fetchall()
    return [f"#{key} {destination}  {max(0, (expires - dtn_milliseconds()) // 1000)}s left"
            for key, destination, expires in rows] or ["QUEUE EMPTY"]


def peer_lines():
    snapshot = read_snapshot(SNAPSHOT, 30)
    return [peer_url() or "SET ORB_DTN_PEER", snapshot.get("gate", snapshot.get("error")),
            snapshot.get("result") or "NO HANDOFF YET"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("enqueue")
    add.add_argument("source")
    add.add_argument("destination")
    add.add_argument("file", type=Path)
    add.add_argument("--lifetime", type=int, default=86400, metavar="SECONDS")
    for mode in ("orbit", "queue", "peer"):
        commands.add_parser(mode)
    args = parser.parse_args()
    try:
        if args.command == "enqueue":
            with args.file.open("rb") as handle:
                payload = handle.read(MAX_PAYLOAD + 1)
            if len(payload) > MAX_PAYLOAD:
                raise ValueError("Payload exceeds 1 MiB")
            print(f"Queued BPv7 bundle {enqueue(args.source, args.destination, args.lifetime, payload)}")
        elif args.command == "orbit":
            with (state_dir() / "forwarder.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                panel("// BPV7 / ISS PASS GATE", Forwarder(peer_url()).lines)
        elif args.command == "queue":
            panel("// BPV7 / PERSISTENT QUEUE", queue_lines)
        else:
            panel("// BPV7 / PEER HANDOFF", peer_lines)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
