"""CAMRAS WebSDR audio framing and signed 16-bit PCM output."""

import asyncio
import fcntl
import hashlib
import os
import re
import sys
import time
from array import array
from contextlib import aclosing
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit, urlunsplit

import numpy as np
import requests
from websockets.exceptions import WebSocketException
from websockets.asyncio.client import connect

from shared.paths import cache_dir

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
        self.previous = None
        self.phase = 0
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

    def pcm(self, samples):
        """Interpolate to RATE, retaining fractional phase across network frames."""
        if not samples:
            return b""
        if self.rate == RATE:
            return np.asarray(samples, dtype="<i2").tobytes()
        data = np.asarray(samples, dtype=np.int32)
        if self.previous is not None:
            data = np.concatenate(([self.previous], data))
        last = (len(data) - 1) * RATE
        positions = np.arange(self.phase, last + 1, self.rate, dtype=np.int64)
        index, fraction = np.divmod(positions, RATE)
        left = data[index]
        right = data[np.minimum(index + 1, len(data) - 1)]
        output = left + ((right - left) * fraction + RATE // 2) // RATE
        self.phase = self.phase + len(positions) * self.rate - last
        self.previous = data[-1]
        return output.astype("<i2").tobytes()

    def decode(self, data):
        samples = array("h")
        output = bytearray()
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
                rate = int.from_bytes(value, "big")
                if not 4000 <= rate <= 48000:
                    raise ValueError(f"Unsupported WebSDR audio rate {rate} Hz")
                if rate != self.rate:
                    output.extend(self.pcm(samples))
                    samples = array("h")
                    self.rate, self.phase, self.previous = rate, 0, None
            elif tag == 130:
                self.scale = int.from_bytes(value, "big")
            elif tag == 131:
                self.filter = value[0]
            elif tag in (128, 132):
                if self.rate is None:
                    raise ValueError("WebSDR audio arrived before sample rate")
                samples.extend(map(alaw, value) if tag == 128 else [0] * BLOCK)
                self.reset_predictor()
        output.extend(self.pcm(samples))
        return bytes(output)


@dataclass(frozen=True)
class Tuning:
    band: str
    khz: float
    low: float
    high: float


def receiver_settings(tuning, base=BASE):
    with requests.Session() as session:
        session.headers["User-Agent"] = "Orbitsville"
        response = session.get(f"{base}/", timeout=10)
        response.raise_for_status()
        bands = session.get(f"{base}/tmp/bandinfo.js", timeout=10)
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


def receiver_urls(variable=None, default=BASE):
    return [endpoint.strip() for endpoint in os.getenv(variable or "", "").split(",")
            if endpoint.strip()] or [default]


def receiver_url(endpoint):
    url = urlsplit(endpoint if "://" in endpoint else f"http://{endpoint}")
    if url.scheme not in ("http", "https") or not url.hostname or url.username:
        raise ValueError(f"Invalid receiver endpoint: {endpoint}")
    return url


def socket_url(endpoint, path):
    return urlunsplit(("wss" if endpoint.scheme == "https" else "ws",
                       endpoint.netloc, path, "", ""))


async def websdr_stream(endpoint, tuning, report, dial):
    base = endpoint.geturl().rstrip("/")
    headers, params = await asyncio.to_thread(receiver_settings, tuning, base)
    async with connect(socket_url(endpoint, "/~~stream"), origin=base, additional_headers=headers,
                       open_timeout=10, ping_interval=20, ping_timeout=10) as socket:
        await socket.send(f"GET /~~param?{params}")
        decoder = AudioDecoder()
        report(f"CONNECTED  {tuning.khz:.3f} kHz USB")
        next_update = 0
        while True:
            if dial is not None and time.monotonic() >= next_update:
                frequency = dial()
                if frequency is None:
                    return
                await socket.send(f"GET /~~param?f={frequency:.4f}")
                next_update = time.monotonic() + 1
            frame = await asyncio.wait_for(socket.recv(), timeout=10)
            if isinstance(frame, bytes):
                pcm = decoder.decode(frame)
                if pcm:
                    yield pcm


async def kiwi_stream(endpoint, tuning, report, dial):
    """Receive uncompressed mono PCM using the KiwiSDR sound stream."""
    decoder = AudioDecoder()
    path = f"/{int(time.time() * 1000)}/SND"
    async with connect(socket_url(endpoint, path), open_timeout=10, ping_interval=20,
                       ping_timeout=10) as socket:
        await socket.send("SET auth t=kiwi p=")
        next_keepalive = 0
        last_audio = time.monotonic()
        receiving = False
        while True:
            now = time.monotonic()
            if now - last_audio >= 10:
                raise TimeoutError("KiwiSDR audio timeout")
            if now >= next_keepalive:
                await socket.send("SET keepalive")
                next_keepalive = now + 5
            frame = await asyncio.wait_for(socket.recv(), timeout=10)
            if isinstance(frame, str):
                frame = frame.encode()
            if frame.startswith(b"MSG"):
                for item in frame[3:].decode(errors="replace").split():
                    key, _, value = item.partition("=")
                    if (key == "badp" and value != "0") or key in ("too_busy", "down"):
                        raise ValueError(f"KiwiSDR rejected connection ({key}={value})")
                    if key == "audio_rate":
                        await socket.send(f"SET AR OK in={int(value)} out=44100")
                    if key == "sample_rate":
                        rate = int(float(value))
                        if not 4000 <= rate <= 48000:
                            raise ValueError("Unsupported KiwiSDR sample rate")
                        decoder.rate = rate
                        await socket.send("SET ident_user=Orbitsville")
                        await socket.send("SET compression=0")
                        await socket.send("SET agc=0 hang=0 thresh=-100 slope=6 decay=1000 manGain=50")
                        await socket.send(f"SET mod=usb low_cut={round(tuning.low * 1000)} "
                                          f"high_cut={round(tuning.high * 1000)} freq={tuning.khz:.3f}")
                continue
            if frame.startswith(b"SND") and decoder.rate and len(frame) > 10:
                if frame[3] & 0x10:
                    continue
                if not receiving:
                    report(f"CONNECTED  {tuning.khz:.3f} kHz USB")
                    receiving = True
                last_audio = now
                yield decoder.pcm(np.frombuffer(frame[10:], dtype=">i2").tolist())


async def audio_chunks(tuning, report, dial=None, *, endpoints=None, kiwi=False):
    delay = RETRY_SECONDS
    endpoints = endpoints or [BASE]
    stream = kiwi_stream if kiwi else websdr_stream
    while True:
        if dial is not None and dial() is None:
            report("OCCLUDED / WAITING FOR PASS")
            yield b""
            await asyncio.sleep(1)
            continue
        for address in endpoints:
            try:
                endpoint = receiver_url(address)
                host_key = hashlib.sha256(endpoint.hostname.encode()).hexdigest()
                with (cache_dir() / f"sdr-{host_key}.lock").open("a") as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError as error:
                        raise ValueError(f"receiver in use: {endpoint.hostname}") from error
                    async with aclosing(stream(endpoint, tuning, report, dial)) as audio:
                        async for pcm in audio:
                            delay = RETRY_SECONDS
                            yield pcm
                yield b""
                break
            except (WebSocketException, requests.RequestException, OSError, ValueError) as error:
                report(f"NO CARRIER  {error}")
                yield b""
        else:
            await asyncio.sleep(delay)
            delay = min(60, delay * 2)


def pipe_audio(tuning, *, endpoints=None):
    async def stream():
        async for pcm in audio_chunks(tuning, lambda status: print(status, file=sys.stderr),
                                      endpoints=endpoints):
            sys.stdout.buffer.write(pcm)
            sys.stdout.buffer.flush()

    try:
        asyncio.run(stream())
    except KeyboardInterrupt:
        pass
    except BrokenPipeError:
        sys.stdout = None
