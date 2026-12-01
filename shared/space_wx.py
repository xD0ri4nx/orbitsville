"""Shared five-minute SWPC and SNTP cache, displayed by the tmux supervisor."""
import datetime as dt
import fcntl
import math
import os
import socket
import struct
import subprocess
import sys
import time

import requests

from shared.paths import cache_dir, read_snapshot, write_json

ROOT = "https://services.swpc.noaa.gov"
CACHE = "space-weather.json"
EPOCH = 2208988800


def recent(stamp, hours):
    date = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if date.tzinfo is None:
        date = date.replace(tzinfo=dt.timezone.utc)
    return 0 <= time.time()-date.timestamp() <= hours*3600


def get(path):
    response = requests.get(ROOT+path, timeout=10)
    response.raise_for_status()
    return response.json()


def xray():
    records = get("/json/goes/primary/xrays-6-hour.json")
    for row in reversed(records):
        if row["energy"] == "0.1-0.8nm" and recent(row["time_tag"], 0.5):
            flux = float(row["flux"])
            if flux > 0 and math.isfinite(flux):
                return flux


def kp():
    rows = get("/products/noaa-planetary-k-index.json")
    for row in reversed(rows):
        if isinstance(row, dict):
            stamp, value = row["time_tag"], row["Kp"]
        elif row[0] != "time_tag":
            stamp, value = row[:2]
        else:
            continue
        if recent(stamp, 6) and 0 <= float(value) <= 9:
            return float(value)


def offset():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(3)
        sock.connect((os.getenv("ORB_NTP_SERVER", "time.cloudflare.com"), 123))
        sent = time.time() + EPOCH
        token = struct.pack(">Q", int(sent * 2**32))
        sock.send(b"\x23" + bytes(39) + token)
        packet = sock.recv(512)
        arrived = time.time() + EPOCH
    if (len(packet) < 48 or packet[0] & 7 != 4 or packet[0] >> 6 == 3
            or not 1 <= packet[1] <= 15 or packet[24:32] != token):
        raise ValueError("Invalid NTP response")
    received, transmitted = struct.unpack_from(">QQ", packet, 32)
    return ((received/2**32-sent) + (transmitted/2**32-arrived))/2


def refresh():
    directory = cache_dir()
    with (directory/"weather.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read_snapshot(CACHE, 300, directory)
        if "error" in data:
            data = {}
            for name, fetch in (("flux", xray), ("kp", kp), ("offset", offset)):
                try:
                    data[name] = fetch()
                except (OSError, ValueError, IndexError, TypeError, KeyError, requests.RequestException):
                    data[name] = None
            data["updated"] = time.time()
            write_json(directory/CACHE, data)
        return data


def solar_class(flux):
    if flux is None:
        return "--"
    for label, floor in zip("XMCBA", (1e-4, 1e-5, 1e-6, 1e-7, 1e-8)):
        if flux >= floor or label == "A":
            return f"{label}{flux/floor:.1f}"


def main():
    tmux = [os.environ["ORB_TMUX"], "-S", sys.argv[1]]
    while True:
        data = refresh()
        solar = solar_class(data["flux"])
        drift = data["offset"]
        alert = solar[0] in "MX" or drift is not None and abs(drift) > 1
        color = "yellow" if alert else sys.argv[2]
        text = f"GOES {solar}  Kp {data['kp'] if data['kp'] is not None else '--'}  NTP "
        text += "--" if drift is None else f"{drift:+.3f}s"
        subprocess.run([*tmux, "set-option", "status-right", text,
                        ";", "set-option", "pane-active-border-style", f"fg={color}"], check=True)
        time.sleep(max(1, data["updated"]+300-time.time()))


if __name__ == "__main__":
    main()
