"""Fetch received telemetry and decoded fields from SatNOGS DB."""

import datetime as dt
import fcntl
import os
import time
from email.utils import parsedate_to_datetime

import requests

from shared.hud import panel
from shared.paths import cache_dir, publish, read_snapshot

URL = "https://db.satnogs.org/api/telemetry/"
SNAPSHOT = "satnogs.json"
DEFAULT_NORAD = 44881


def fetch(session, norad, *, decoded=False):
    start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)
    params = {"satellite": norad, "start": start.isoformat(), "format": "json"}
    if decoded:
        params["is_decoded"] = "true"
    with (cache_dir() / "satnogs-rate.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lock.seek(0)
        time.sleep(max(0, float(lock.read() or 0) - time.time()))
        delay = 12
        try:
            response = session.get(URL, params=params, timeout=10)
            if response.status_code == 429:
                delay = retry_after(response.headers.get("Retry-After"))
        finally:
            lock.seek(0)
            lock.truncate()
            lock.write(str(time.time() + delay))
            lock.flush()
    response.raise_for_status()
    payload = response.json()
    frames = payload["results"] if isinstance(payload, dict) else payload
    if not isinstance(frames, list) or not all(isinstance(frame, dict) for frame in frames):
        raise ValueError("Unexpected SatNOGS telemetry schema")
    return frames[:50]


def retry_after(value):
    if not value:
        return 60
    try:
        seconds = int(value)
    except ValueError:
        try:
            seconds = parsedate_to_datetime(value).timestamp() - time.time()
        except (TypeError, ValueError, OverflowError):
            return 60
    return max(12, seconds)


def poll(token):
    fallback = int(os.environ.get("ORB_NORAD", DEFAULT_NORAD))
    with requests.Session() as session:
        session.headers["Authorization"] = f"Token {token}"
        while True:
            try:
                norad = read_snapshot("satnogs-target.json", 10).get("norad", fallback)
                frames = fetch(session, norad)
                decoded = fetch(session, norad, decoded=True)
                publish(SNAPSHOT, norad=norad, frames=frames, decoded=decoded)
            except (requests.RequestException, ValueError, KeyError) as error:
                publish(SNAPSHOT, error=f"SATNOGS DB UNAVAILABLE  {error}")
            time.sleep(20)


def lines():
    snapshot = read_snapshot(SNAPSHOT, 45)
    if "error" in snapshot:
        return [snapshot["error"]]
    rows = [f"NORAD {snapshot['norad']} / last 24h / newest first"]
    for frame in snapshot["decoded"]:
        decoded = frame.get("decoded")
        if decoded:
            rows.append(f"STN {frame.get('station_id') or '--'}  OBS {frame.get('observation_id') or '--'}")
            rows += str(decoded).splitlines()
    return rows if len(rows) > 1 else rows + ["NO DECODED FRAMES"]


if __name__ == "__main__":
    import threading

    token = (os.getenv("SATNOGS_DB_API_TOKEN") or os.getenv("SATNOGS_DB_TOKEN", "")).strip()
    if token:
        threading.Thread(target=poll, args=(token,), daemon=True).start()
    else:
        publish(SNAPSHOT, error="[AUTH REQUIRED: SET SATNOGS_DB_API_TOKEN IN .env]")
    panel("// SATNOGS / DECODED TELEMETRY", lines)
