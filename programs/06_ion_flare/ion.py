"""Compare the DHO38 carrier band with the contemporaneous GOES long channel."""
import asyncio
import math
import threading
import time
from collections import deque

import numpy as np

from shared.canvas import BrailleCanvas
from shared.hud import panel
from shared.paths import cache_dir, read_snapshot
from shared.space_wx import CACHE, solar_class
from shared.websdr import RATE, Tuning, audio_chunks, receiver_urls


class Monitor:
    def __init__(self):
        self.history = deque(maxlen=90)
        self.status = "CONNECTING"

    def report(self,status):
        self.status = status

    async def receive(self):
        buffer = bytearray()
        window = np.hanning(RATE)
        endpoints = receiver_urls("ORBITSVILLE_VLF_SDRS", default="")
        kiwi = bool(endpoints[0])
        tuning = Tuning("VLF", 22.4, 0.7, 1.3)
        async for pcm in audio_chunks(tuning, self.report, endpoints=endpoints if kiwi else None,
                                      kiwi=kiwi):
            if not pcm:
                buffer.clear()
                self.history.clear()
                continue
            buffer.extend(pcm)
            while len(buffer) >= RATE*2:
                samples = np.frombuffer(buffer[:RATE*2],dtype="<i2")/32768
                del buffer[:RATE*2]
                spectrum = np.fft.rfft(window*samples)
                bins = abs(spectrum)**2
                signal = bins[900:1101]
                noise = np.mean(np.r_[bins[740:850], bins[1150:1260]])
                carrier = signal.mean() > 4 * noise
                power = signal.sum()*2/(RATE*np.sum(window**2))
                db = 10*math.log10(max(power,1e-16))
                weather = read_snapshot(CACHE, 610, cache_dir())
                minute = int(time.time() // 60)
                point = (minute, db, weather.get("flux"), carrier)
                if self.history and self.history[-1][0] == minute:
                    self.history[-1] = point
                else:
                    self.history.append(point)

    def lines(self):
        rows = list(self.history)
        if not rows:
            return [self.status,"Waiting for 23.4 kHz receiver audio"]
        canvas = BrailleCanvas(46,8)
        previous = None
        for i,(_,db,flux,_) in enumerate(rows):
            y = min(31,max(0,-db*31/100))
            if previous is not None:
                canvas.line(i-1,previous,i,y)
            previous = y
            if flux and i%2 == 0:
                canvas.dot(i,min(31,max(0,(-4-math.log10(flux))*31/4)))
        _,db,flux,carrier = rows[-1]
        baseline = [value for _,value,_,detected in rows[:-5] if detected]
        candidate = carrier and flux and flux >= 1e-5 and len(baseline) >= 5 and abs(db-np.median(baseline)) >= 3
        return [f"DHO38 band {db:.1f} dBFS   GOES {solar_class(flux)}",
                "Solid VLF (0 .. -100 dBFS) / dotted GOES (X1 .. A1)",
                *canvas.rows(),"1 minute per dot",
                "NO CARRIER" if not carrier else "SID CANDIDATE" if candidate else "Monitoring DHO38 band"]


if __name__ == "__main__":
    monitor = Monitor()
    threading.Thread(target=lambda: asyncio.run(monitor.receive()), daemon=True).start()
    panel("// ION FLARE / DHO38 VLF", monitor.lines)
