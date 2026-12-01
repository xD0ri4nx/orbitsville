"""Deck-local Unix datagram fan-out. Each subscriber owns its socket."""
import json
import os
import socket
from pathlib import Path


def emit(topic, **fields):
    root = os.environ.get("ORB_BUS")
    if not root:
        return
    packet = json.dumps(fields, allow_nan=False).encode()
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
        sender.setblocking(False)
        for path in Path(root).glob(f"{topic}-*.sock"):
            try:
                sender.sendto(packet, str(path))
            except OSError:
                continue


class Subscription:
    def __init__(self, topic):
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.socket.setblocking(False)
        base = os.environ.get("ORB_BUS")
        if base:
            self.socket.bind(str(Path(base) / f"{topic}-{os.getpid()}.sock"))

    def latest(self):
        latest = None
        while True:
            try:
                latest = json.loads(self.socket.recv(65535))
            except BlockingIOError:
                return latest
