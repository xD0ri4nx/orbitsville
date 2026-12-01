"""Display and archive WSJT-X UDP telemetry from the local decoder."""

import curses
import datetime
import os
import shutil
import socket
import struct
import time
from collections import deque

from shared.hud import header, init, quitting, safe_addstr
from shared.paths import state_dir, read_snapshot
from shared.bus import emit
from grid import grid_bearing
from shared.hud import panel

ADDRESS = ("127.0.0.1", 2237)
MAGIC = b"\xad\xbc\xcb\xda"
LINK_TIMEOUT = 45


def read_utf8(data, offset):
    length = struct.unpack_from(">I", data, offset)[0]
    offset += 4
    if length == 0xffffffff:
        return "", offset
    end = offset + length
    if end > len(data):
        raise ValueError("Truncated WSJT-X string")
    return data[offset:end].decode("utf-8", errors="replace"), end


def parse_packet(data):
    if len(data) < 12 or data[:4] != MAGIC:
        return None
    schema, kind = struct.unpack_from(">II", data, 4)
    if schema < 2 or kind not in (0, 1, 2, 6):
        return None
    client, offset = read_utf8(data, 12)
    if kind == 0:
        maximum = struct.unpack_from(">I", data, offset)[0] if len(data) >= offset + 4 else 2
        return kind, client, min(3, maximum)
    if kind == 1:
        dial = struct.unpack_from(">Q", data, offset)[0]
        mode, _ = read_utf8(data, offset + 8)
        return kind, client, (dial, mode)
    if kind == 2:
        is_new, _, snr, _, delta_f = struct.unpack_from(">?IidI", data, offset)
        mode, offset = read_utf8(data, offset + 21)
        message, _ = read_utf8(data, offset)
        return kind, client, (is_new, snr, delta_f, mode, " ".join(message.split()))
    return kind, client, None


def heartbeat(client, schema):
    def utf8(value):
        data = value.encode("utf-8")
        return struct.pack(">I", len(data)) + data

    payload = utf8(client) + struct.pack(">I", 3)
    return MAGIC + struct.pack(">II", schema, 0) + payload + utf8("Orbitsville") + utf8("")


def monitor(screen, sock, log_path):
    init(screen)
    decodes = deque(maxlen=200)
    statuses = {}
    last_seen = {}
    notice = ""
    while not quitting(screen):
        try:
            data, address = sock.recvfrom(65535)
            packet = parse_packet(data)
            if packet:
                kind, client, body = packet
                key = (address, client)
                last_seen[key] = time.monotonic()
                if kind == 0 and body >= 2:
                    sock.sendto(heartbeat(client, body), address)
                elif kind == 1:
                    statuses[key] = body
                elif kind == 6:
                    last_seen.pop(key, None)
                    statuses.pop(key, None)
                elif kind == 2:
                    is_new, snr, delta_f, mode, message = body
                    if is_new and message:
                        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
                        line = f"[{now}] [{mode}] {snr:+d} dB | {delta_f} Hz | {message}"
                        line += grid_bearing(message)
                        if mode in (":", "Q65"):
                            emit("echo",source=client)
                        decodes.append(line)
                        with log_path.open("a", encoding="utf-8") as log:
                            log.write(line + "\n")
                        notice = ""
        except (TimeoutError, ValueError, struct.error):
            pass
        except OSError as error:
            notice = str(error)

        active = {key for key, seen in last_seen.items() if time.monotonic() - seen <= LINK_TIMEOUT}
        for key in last_seen.keys() - active:
            last_seen.pop(key)
            statuses.pop(key, None)

        screen.erase()
        header(screen, "// DWINGELOO EME / WSJT-X")
        if active:
            key = max(active, key=lambda source: (source in statuses, last_seen[source]))
            dial, mode = statuses.get(key, (0, ""))
            dial_text = f"{dial / 1e6:.6f} MHz" if dial else "dial pending"
            safe_addstr(screen, 3, 1, f"LINK UP  {dial_text}  {mode or 'mode pending'}")
        else:
            safe_addstr(screen, 3, 1, f"LINK DOWN  Waiting on UDP :{ADDRESS[1]}")
        safe_addstr(screen, 4, 1, notice or ("NO DECODES YET" if not decodes else "RECENT DECODES"))
        height, _ = screen.getmaxyx()
        for row, line in enumerate(list(decodes)[-max(1, height - 6):], 6):
            safe_addstr(screen, row, 1, line)
        screen.refresh()


def headless_lines():
    if not shutil.which("jt9"):
        return ["jt9 unavailable / install WSJT-X and add jt9 to PATH"]
    data = read_snapshot("jt9.json", 150)
    return [data.get("status", "Waiting for a complete UTC minute"), *data.get("decodes", [])]


def main():
    if os.getenv("ORBITSVILLE_JT9") == "1":
        panel("// Q65-B / HEADLESS JT9", headless_lines)
        return
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(ADDRESS)
        sock.settimeout(0.25)
        curses.wrapper(monitor, sock, state_dir() / "lunar_decodes.log")


if __name__ == "__main__":
    main()
