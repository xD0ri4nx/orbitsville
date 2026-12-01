"""FO-29 CW beacon tracking at the receiving station."""
import asyncio
import math
import threading
import time
from collections import deque

import numpy as np

from shared.canvas import sparkline
from shared.ephem_utils import DWINGELOO, PassTracker, pass_lines
from shared.hud import panel
from shared.render3d import sky_dome
from shared.websdr import Tuning, audio_chunks

BEACON = 435795000
AUDIO_HZ = 1000


class Receiver:
    def __init__(self):
        self.tracker = PassTracker(24278, DWINGELOO)
        self.position = {"error": "WAITING FOR TLE"}
        self.status = "WAITING FOR PASS"
        self.frequency = None
        self.levels = deque(maxlen=50)

    def dial(self):
        self.position = self.tracker.current()
        self.frequency = None
        if self.position.get("el", -90) > 0:
            velocity = self.position["velocity"]
            self.frequency = (BEACON*(1-velocity/299792458)-AUDIO_HZ)/1000
        return self.frequency

    def report(self, status):
        self.status = "WebSDR connected" if status.startswith("CONNECTED") else status

    async def receive(self):
        last = 0
        tuning = Tuning("70cm sat", BEACON/1000-1, 0.7, 1.3)
        async for pcm in audio_chunks(tuning,self.report,self.dial):
            if not pcm:
                self.levels.clear()
            elif time.monotonic()-last >= 0.5:
                audio = np.frombuffer(pcm,dtype="<i2").astype(float)/32768
                rms = math.sqrt(float(np.mean(audio**2)))
                self.levels.append(20*math.log10(max(rms,1e-8)))
                last = time.monotonic()

    def lines(self):
        pos = self.position
        lines = pass_lines(pos) + [self.status]
        if self.frequency is not None:
            lines += [f"V radial {pos['velocity']:+.1f} m/s   USB {self.frequency:.4f} kHz"]
        levels = list(self.levels)
        if levels:
            lines += [f"Receiver audio {levels[-1]:.1f} dBFS", sparkline(levels,-90,0)]
        return lines + sky_dome([(pos["az"],pos["el"])] if "az" in pos else [])


if __name__ == "__main__":
    receiver = Receiver()
    threading.Thread(target=lambda: asyncio.run(receiver.receive()), daemon=True).start()
    panel("// DOPPLER LOCK / FO-29 / DWINGELOO",receiver.lines)
