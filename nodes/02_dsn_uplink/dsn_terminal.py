"""Scrolling matrix of live DSN uplinks and downlinks."""

import threading
import time

from dsn_poller import live_feed, poll
from shared.hud import panel


def lines():
    feed = live_feed()
    if "error" in feed:
        return [feed["error"]]
    links = feed["links"]
    if not links:
        return ["NO CARRIER"]
    offset = int(time.monotonic() / 3) % len(links)
    rows = []
    for link in links[offset:] + links[:offset]:
        freq = f" {link['frequency']:g} MHz" if link["frequency"] else ""
        unit = "kW" if link["direction"] == "UP" else "dBm"
        power = f"{link['power']:g} {unit}" if link["power"] is not None else "--"
        snr = f"{link['snr']:g} dB" if link["snr"] is not None else "--"
        rows.append(f"{link['dish']} {link['direction']} {link['target']}  "
                    f"{link['band']}{freq}  {power}  SNR {snr}")
    return rows


if __name__ == "__main__":
    threading.Thread(target=poll, daemon=True).start()
    panel("// DSN NOW / LINK MATRIX", lines)
