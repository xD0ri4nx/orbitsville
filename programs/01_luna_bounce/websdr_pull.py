"""Tee a single CAMRAS connection to PCM, FFT, and optional Q65 decoding."""
import asyncio
import os
import signal
import sys

import numpy as np

from headless import Minutes
from shared.bus import emit
from shared.canvas import DENSITY
from shared.websdr import Tuning, audio_chunks, receiver_urls


async def stream():
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM,asyncio.current_task().cancel)
    minutes = Minutes() if os.getenv("ORBITSVILLE_JT9") == "1" else None
    window = np.hanning(512)
    pending = bytearray()
    async for pcm in audio_chunks(Tuning("70cm EME",432065,0.1,3.0),
                                  lambda status: print(status,file=sys.stderr,flush=True),
                                  endpoints=receiver_urls("ORBITSVILLE_EME_SDR")):
        if minutes:
            minutes.feed(pcm)
        if not pcm:
            pending.clear()
            continue
        sys.stdout.buffer.write(pcm)
        sys.stdout.buffer.flush()
        pending.extend(pcm)
        while len(pending)>=1024:
            samples = np.frombuffer(pending[:1024],dtype="<i2")/32768
            del pending[:1024]
            power = np.abs(np.fft.rfft(samples*window))[:256].reshape(64,4).max(axis=1)
            db = 20*np.log10(np.maximum(power/(window.sum()/2),1e-10))
            levels = np.clip((db+90)/15,0,4).astype(int)
            emit("spectrum",row="".join(DENSITY[v] for v in levels))


if __name__ == "__main__":
    try:
        asyncio.run(stream())
    except (asyncio.CancelledError,KeyboardInterrupt,BrokenPipeError):
        pass
