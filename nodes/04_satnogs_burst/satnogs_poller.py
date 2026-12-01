"""Fetch received telemetry and decoded fields from SatNOGS DB."""

import datetime as dt
import os
import time

import requests

from shared.hud import panel
from shared.paths import publish, read_snapshot

URL = "https://db.satnogs.org/api/telemetry/"
SNAPSHOT = "satnogs.json"
DEFAULT_NORAD = 44881


def fetch(session, norad, *, decoded=False):
    start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)
    params = {"satellite": norad, "start": start.isoformat(), "format": "json"}
    if decoded:
        params["is_decoded"] = "true"
    response = session.get(URL, params=params, timeout=10)
    response.raise_for_status()
    payload = response.json()
    frames = payload["results"] if isinstance(payload, dict) else payload
    if not isinstance(frames, list) or not all(isinstance(frame, dict) for frame in frames):
        raise ValueError("Unexpected SatNOGS telemetry schema")
    return frames[:50]


def poll(token):
    norad = int(os.environ.get("ORB_NORAD", DEFAULT_NORAD))
    with requests.Session() as session:
        session.headers["Authorization"] = f"Token {token}"
        while True:
            try:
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

    token = os.environ.get("SATNOGS_DB_TOKEN")
    if token:
        threading.Thread(target=poll, args=(token,), daemon=True).start()
    else:
        publish(SNAPSHOT, error="Set SATNOGS_DB_TOKEN to access the SatNOGS DB telemetry API.")
    panel("// SATNOGS / DECODED TELEMETRY", lines)
