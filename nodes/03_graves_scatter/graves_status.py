"""Display GRAVES receiver state or recent echo candidates."""

import sys
import time

from graves_fft import SNAPSHOT
from graves_pull import TUNING
from shared.hud import panel
from shared.paths import read_snapshot


def lines():
    data = read_snapshot(SNAPSHOT, 30)
    if "error" in data:
        return [data["error"]]
    if sys.argv[1] == "echoes":
        return data["events"] or ["NO COMPLETED ECHO CANDIDATES"]
    age = time.time() - data["pcm_at"]
    return [
        "CAMRAS / 143.050 MHz GRAVES carrier",
        f"Dial {TUNING.khz:.3f} kHz USB / 8 kHz PCM",
        data["status"],
        f"Audio received {age:.1f}s ago" if data["pcm_at"] else "NO AUDIO",
        "Echo labels are estimates from duration and drift.",
    ]


if __name__ == "__main__":
    panel("// GRAVES / ECHOES" if sys.argv[1] == "echoes" else "// GRAVES / RECEIVER", lines)
