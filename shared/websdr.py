"""CAMRAS WebSDR audio framing and signed 16-bit PCM output."""

import asyncio
import re
import sys
from array import array
from dataclasses import dataclass
from urllib.parse import urlencode

import requests
from websockets.exceptions import WebSocketException
from websockets.asyncio.client import connect

BASE = "http://websdr.camras.nl:8901"
STREAM = "ws://websdr.camras.nl:8901/~~stream"
RATE = 8000
BLOCK = 128
THRESHOLDS = (999, 999, 8, 4, 2, 1)
CONTROL_BYTES = {128: BLOCK, 129: 2, 130: 2, 131: 1, 132: 0, 133: 6, 134: 0, 135: 6}
RETRY_SECONDS = 5


def alaw(byte):
    code = byte ^ 0x55
    exponent = (code >> 4) & 7
    value = ((code & 15) << 4) + (264 if exponent else 8)
    if exponent:
        value <<= exponent - 1
    return value if code & 0x80 else -value


def signed(value, bits):
    sign = 1 << (bits - 1)
    return ((int(value) & (2 * sign - 1)) ^ sign) - sign


class AudioDecoder:
    """Decode WebSDR A-law, silence and adaptive differential audio blocks."""

    def __init__(self):
        self.rate = None
        self.scale = 0
        self.filter = 0
        self.width = 5
        self.reset_predictor()

    def reset_predictor(self):
        self.weights = [0] * 20
        self.history = [0] * 20
        self.integrator = 0

    def compressed(self, data, offset, prefix, width, samples):
        bit = offset * 8 + prefix
        lossless = bool(self.filter & 16)
        adaptation = 12 if lossless else 14
        for _ in range(BLOCK):
            index, shift = divmod(bit, 8)
            chunk = int.from_bytes(data[index:index + 4].ljust(4, b"\0"), "big")
            word = (chunk << shift) & 0xffffffff
            limit = 15 - width
            zeros = min(limit, 32 - word.bit_length()) if word else 0
            word = (word << zeros) & 0xffffffff
            if zeros < limit:
                quotient = zeros
                word = (word << 1) & 0xffffffff
                used = zeros + 1
            else:
                quotient = word >> 24
                word = (word << 8) & 0xffffffff
                used = zeros + 8
            shrink = min(width - 1, int(quotient >= THRESHOLDS[width])
                         + int(quotient >= THRESHOLDS[width - 1]))
            residual = ((word >> (33 - width)) & -(1 << shrink)) + (quotient << (width - 1))
            sign_at = (32 - width + shrink) % 32
            if word & (1 << sign_at):
                residual = ~(residual | ((1 << shrink) - 1))
            bit += used + width - shrink
            if bit > len(data) * 8:
                raise ValueError("truncated WebSDR differential block")
            prediction = signed(sum(a * b for a, b in zip(self.weights, self.history)), 32)
            prediction = (abs(prediction) >> 12) * (-1 if prediction < 0 else 1)
            scaled = (residual + 0.5) * self.scale
            gradient = signed(scaled, 32) >> 4
            for tap in range(20):
                weight = signed(self.weights[tap], 32)
                product = signed(self.history[tap] * gradient, 32)
                self.weights[tap] += -(weight >> 7) + (product >> adaptation)
            sample = prediction + scaled
            self.history[1:] = self.history[:-1]
            self.history[0] = sample
            samples.append(signed(sample + (signed(self.integrator, 32) >> 4), 16))
            self.integrator = 0 if lossless else self.integrator + (signed(signed(sample, 32) << 4, 32) >> 3)
        return (bit + 7) // 8

    def decode(self, data):
        samples = array("h")
        offset = 0
        while offset < len(data):
            tag = data[offset]
            if tag < 128 or 144 <= tag <= 223:
                if self.rate is None:
                    raise ValueError("WebSDR audio arrived before sample rate")
                prefix = 1
                if tag >= 144:
                    prefix = 4
                    self.width = 14 - (tag >> 4)
                offset = self.compressed(data, offset, prefix, self.width, samples)
                continue
            size = 1 if tag >= 240 else CONTROL_BYTES.get(tag)
            if size is None or offset + size >= len(data):
                raise ValueError(f"invalid WebSDR record 0x{tag:02x}")
            value = data[offset + 1:offset + 1 + size]
            offset += size + 1
            if tag == 129:
                self.rate = int.from_bytes(value, "big")
                if self.rate != RATE:
                    raise ValueError(f"WebSDR sample rate {self.rate} Hz, expected {RATE} Hz")
            elif tag == 130:
                self.scale = int.from_bytes(value, "big")
            elif tag == 131:
                self.filter = value[0]
            elif tag in (128, 132):
                if self.rate is None:
                    raise ValueError("WebSDR audio arrived before sample rate")
                samples.extend(map(alaw, value) if tag == 128 else [0] * BLOCK)
                self.reset_predictor()
        if sys.byteorder != "little":
            samples.byteswap()
        return samples.tobytes()


@dataclass(frozen=True)
class Tuning:
    band: str
    khz: float
    low: float
    high: float


def receiver_settings(tuning):
    with requests.Session() as session:
        session.headers["User-Agent"] = "Orbitsville"
        response = session.get(f"{BASE}/", timeout=10)
        response.raise_for_status()
        bands = session.get(f"{BASE}/tmp/bandinfo.js", timeout=10)
        bands.raise_for_status()
        names = re.findall(r"^\s*name:\s*'([^']+)'", bands.text, re.MULTILINE)
        band = next((index for index, name in enumerate(names)
                     if name.strip().casefold() == tuning.band.casefold()), None)
        if band is None:
            raise ValueError(f"CAMRAS receiver band unavailable: {tuning.band}")
        cookie = "; ".join(f"{c.name}={c.value}" for c in session.cookies)
        params = urlencode(dict(f=f"{tuning.khz:.3f}", band=band, lo=tuning.low,
                                hi=tuning.high, mode=0, name="Orbitsville"))
        return {"Cookie": cookie}, params


async def audio_chunks(tuning, report):
    while True:
        try:
            headers, params = await asyncio.to_thread(receiver_settings, tuning)
            async with connect(STREAM, origin=BASE, additional_headers=headers,
                               open_timeout=10, ping_interval=20, ping_timeout=10) as socket:
                await socket.send(f"GET /~~param?{params}")
                decoder = AudioDecoder()
                report(f"CONNECTED  {tuning.khz:.3f} kHz USB")
                while True:
                    frame = await asyncio.wait_for(socket.recv(), timeout=10)
                    if isinstance(frame, bytes):
                        pcm = decoder.decode(frame)
                        if pcm:
                            yield pcm
        except (WebSocketException, requests.RequestException, OSError, ValueError) as error:
            report(f"NO CARRIER  {error}  |  retry in {RETRY_SECONDS}s")
            # Mark stream discontinuities for consumers maintaining FFT state.
            yield b""
            await asyncio.sleep(RETRY_SECONDS)


def pipe_audio(tuning):
    async def stream():
        async for pcm in audio_chunks(tuning, lambda status: print(status, file=sys.stderr)):
            sys.stdout.buffer.write(pcm)
            sys.stdout.buffer.flush()

    try:
        asyncio.run(stream())
    except KeyboardInterrupt:
        pass
    except BrokenPipeError:
        sys.stdout = None
