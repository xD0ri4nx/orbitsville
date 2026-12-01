"""Collect complete UTC minutes of contiguous WebSDR audio for jt9."""
import asyncio
import datetime as dt
import os
import re
import time
import wave
from pathlib import Path

import numpy as np

from grid import grid_bearing
from shared.bus import emit
from shared.paths import publish, state_dir
from shared.websdr import RATE


async def decode(pcm, start):
    root = Path(os.environ["ORB_RUNTIME"])
    name = dt.datetime.fromtimestamp(start,dt.timezone.utc).strftime("%y%m%d_%H%M%S.wav")
    path = root/name
    # jt9 expects 12 kHz mono. Interpolate the band-limited WebSDR audio.
    audio = np.frombuffer(pcm,dtype="<i2")
    samples = np.interp(np.arange(720000)*2/3,np.arange(len(audio)),audio)
    with wave.open(str(path),"wb") as wav:
        wav.setparams((1,2,12000,0,"NONE","not compressed"))
        wav.writeframes(samples.astype("<i2").tobytes())
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec("jt9","--q65","-b","B","-p","60",str(path),
                         cwd=root, stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT)
        output,_ = await asyncio.wait_for(proc.communicate(),55)
        if proc.returncode:
            raise ValueError(f"jt9 exit {proc.returncode}: {output.decode(errors='replace')[-160:]}")
        decoded = []
        for line in output.decode(errors="replace").splitlines():
            if re.match(r"^\s*\d{4,6}\s+[-+]?\d+\s+[-+.\d]+\s+\d+\s+:\s+\S",line):
                line += grid_bearing(line)
                decoded.append(line)
                emit("echo",source="jt9")
        if decoded:
            with (state_dir()/"lunar_decodes.log").open("a") as log:
                log.write("\n".join(decoded)+"\n")
        publish("jt9.json", status=f"{name} / {len(decoded)} decodes", decodes=decoded)
    except (OSError,ValueError,TimeoutError) as error:
        publish("jt9.json",status=f"Decoder unavailable: {error}",decodes=[])
    finally:
        if proc and proc.returncode is None:
            proc.kill()
            await proc.wait()
        path.unlink(missing_ok=True)


class Minutes:
    def __init__(self):
        self.start = None
        self.buffer = bytearray()
        self.task = None

    def feed(self, pcm):
        if not pcm:
            self.start = None
            self.buffer.clear()
            return
        if self.start is None:
            first = time.time()-len(pcm)/(2*RATE)
            self.start = (int(first)//60+1)*60
            self.skip = round((self.start-first)*RATE)*2
        skip = min(self.skip,len(pcm))
        self.skip -= skip
        self.buffer.extend(pcm[skip:])
        size = RATE*60*2
        if len(self.buffer)>=size:
            if abs(time.time()-(self.start+60))>2:
                self.feed(b"")
                return
            if self.task is None or self.task.done():
                self.task = asyncio.create_task(decode(bytes(self.buffer[:size]),self.start))
            del self.buffer[:size]
            self.start += 60
