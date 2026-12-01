"""Render received RF audio and track candidate Doppler echoes."""

import asyncio
import collections
import statistics
import threading
import time

import numpy as np

from shared.canvas import DENSITY
from shared.hud import panel
from shared.paths import publish, read_snapshot, state_dir
from shared.websdr import RATE, Tuning, audio_chunks, receiver_urls

FFT_SIZE = 2048
SYMBOLS = DENSITY
SNAPSHOT = "graves.json"
LOW_HZ, HIGH_HZ = 300, 2700
# Place the 143.050 MHz carrier at +1.5 kHz in the USB passband.
TUNING = Tuning("graves", 143048.5, LOW_HZ / 1000, HIGH_HZ / 1000)
CARRIER_HZ = 1500


class Scatter:
    def __init__(self):
        self.rows = collections.deque(maxlen=80)
        self.events = collections.deque(maxlen=30)
        self.track = []
        self.status = "CONNECTING"
        self.last_publish = 0.0
        self.last_pcm = 0.0
        self.window = np.hanning(FFT_SIZE)
        bins = np.fft.rfftfreq(FFT_SIZE, 1 / RATE)
        self.passband = (bins >= LOW_HZ) & (bins <= HIGH_HZ)
        self.bins = bins[self.passband]

    def report(self, status):
        self.status = status
        if status.startswith("NO CARRIER"):
            self.rows.clear()
            self.last_pcm = 0
            self.finish_echo()
        self.snapshot()

    def snapshot(self):
        publish(SNAPSHOT, status=self.status, events=list(self.events),
                rows=list(self.rows), pcm_at=self.last_pcm)
        self.last_publish = time.monotonic()

    def finish_echo(self):
        if len(self.track) >= 2:
            duration = len(self.track) * FFT_SIZE / RATE
            shift = statistics.median(self.track)
            span = max(self.track) - min(self.track)
            if duration <= 2 and span < 30:
                kind = "meteor-like transient"
            elif duration >= 3 and abs(self.track[-1] - self.track[0]) >= max(30, 0.7 * span):
                kind = "satellite-like drift"
            else:
                kind = "unclassified echo"
            self.events.appendleft(f"{time.strftime('%H:%M:%S', time.gmtime())} "
                                   f"{shift:+.0f} Hz  {duration:.1f}s  {kind}")
            with (state_dir()/"graves_echoes.log").open("a") as log:
                log.write(self.events[0]+"\n")
        self.track.clear()

    def process(self, block):
        audio = np.frombuffer(block, dtype="<i2").astype(float)
        power = np.abs(np.fft.rfft((audio - audio.mean()) * self.window))[self.passband]
        db = 20 * np.log10(np.maximum(power, 1.0))
        floor = np.median(db)
        row = np.array_split(db, 60)
        levels = np.clip((np.array([part.max() for part in row]) - floor) / 4, 0, len(SYMBOLS) - 1)
        self.rows.appendleft("".join(SYMBOLS[int(level)] for level in levels))
        peak = int(np.argmax(db))
        shift = float(self.bins[peak] - CARRIER_HZ)
        above_floor = db[peak] - floor >= 16
        if above_floor and abs(shift) >= 20:
            if self.track and abs(self.track[-1] - shift) > 160:
                self.finish_echo()
            self.track.append(shift)
            self.status = f"ECHO CANDIDATE  {shift:+.0f} Hz"
            if len(self.track) >= 240:
                self.finish_echo()
        else:
            self.finish_echo()
            self.status = "CARRIER DETECTED" if above_floor else "NO CARRIER"
        self.last_pcm = time.time()
        if time.monotonic() - self.last_publish >= 0.3:
            self.snapshot()

    async def run(self):
        pending = bytearray()
        async for chunk in audio_chunks(TUNING, self.report, endpoints=receiver_urls("ORBITSVILLE_GRAVES_SDRS")):
            if not chunk:
                pending.clear()
                continue
            pending.extend(chunk)
            while len(pending) >= FFT_SIZE * 2:
                self.process(pending[:FFT_SIZE * 2])
                del pending[:FFT_SIZE * 2]


def main():
    radar = Scatter()
    threading.Thread(target=lambda: asyncio.run(radar.run()), daemon=True).start()

    def lines():
        data = read_snapshot(SNAPSHOT, 30)
        if "error" in data:
            return [data["error"]]
        rows = data["rows"]
        return [data["status"], "300 Hz           +1500 Hz carrier           2700 Hz", *rows]

    panel("// GRAVES / AUDIO WATERFALL", lines, interval=0.25)


if __name__ == "__main__":
    main()
