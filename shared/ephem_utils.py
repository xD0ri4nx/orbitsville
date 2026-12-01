"""Observer configuration and bounded-age CelesTrak TLE caching."""

import datetime as dt
import json
import math
import os
import threading
import time

import ephem
import requests

from shared.paths import state_dir, write_json

DWINGELOO = (52.812, 6.396, 25)
LIGHT_KM_SEC = 299792.458
ISS = 25544


def observer(coordinates=None):
    if coordinates is None:
        coordinates = (
            float(os.environ.get("ORB_LAT", DWINGELOO[0])),
            float(os.environ.get("ORB_LON", DWINGELOO[1])),
            float(os.environ.get("ORB_ELEV_M", DWINGELOO[2])),
        )
    lat, lon, elevation = coordinates
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and math.isfinite(elevation)):
        raise ValueError("Invalid observer coordinates")
    station = ephem.Observer()
    station.lat, station.lon = str(lat), str(lon)
    station.elevation = elevation
    station.pressure = 0
    return station


def light_round_trip(distance_km):
    return 2 * distance_km / LIGHT_KM_SEC


def _read_tle(path, norad):
    data = json.loads(path.read_text(encoding="utf-8"))
    lines = data["lines"]
    if int(lines[1][2:7]) != norad:
        raise ValueError("TLE catalog ID mismatch")
    satellite = ephem.readtle(*lines)
    if abs(ephem.now() - satellite._epoch) > 7:
        raise ValueError("TLE epoch is more than seven days from current UTC")
    return satellite, data["fetched"]


def load_tle(norad):
    """Read fresh elements, falling back only to a usable cached orbital epoch."""
    path = state_dir() / f"tle-{norad}.json"
    try:
        cached, fetched = _read_tle(path, norad)
        if 0 <= time.time() - fetched < 6 * 3600:
            return cached
    except (OSError, KeyError, ValueError, TypeError, IndexError):
        cached = None

    try:
        response = requests.get("https://celestrak.org/NORAD/elements/gp.php",
                                params={"CATNR": norad, "FORMAT": "TLE"}, timeout=10)
        response.raise_for_status()
        lines = response.text.strip().splitlines()
        if len(lines) != 3 or int(lines[1][2:7]) != norad:
            raise ValueError("No matching CelesTrak TLE")
        satellite = ephem.readtle(*lines)
        if abs(ephem.now() - satellite._epoch) > 7:
            raise ValueError("CelesTrak TLE is too old for pass tracking")
        write_json(path, {"lines": lines, "fetched": time.time()})
        return satellite
    except (requests.RequestException, OSError, ValueError) as error:
        if cached is None:
            raise ValueError(f"TLE unavailable for NORAD {norad}: {error}") from error
        return cached


def pass_lines(data):
    if "error" in data:
        return [data["error"]]
    remaining = data["event_at"] - time.time() if data["event_at"] else None
    return [
        f"{data['name']}  NORAD {data['norad']}",
        f"AZ {data['az']:06.2f}°   EL {data['el']:+06.2f}°",
        "ABOVE HORIZON" if data["el"] > 0 else "OCCLUDED",
        f"{data['event']} in {max(0, round(remaining))} s" if remaining is not None
        else f"{data['event']} unavailable",
    ]


def next_event(station, satellite, above_horizon):
    now = ephem.now()
    # next_pass starts at the next rise, so start one orbit back for an active pass.
    station.date = now - 1 / satellite._n if above_horizon else now
    try:
        for _ in range(4):
            rise, _, _, _, setting, _ = station.next_pass(satellite)
            if setting is None:
                break
            in_pass = rise is not None and rise <= now < setting
            before_pass = rise is not None and now < rise
            if (above_horizon and in_pass) or (not above_horizon and before_pass):
                event = setting if above_horizon else rise
                return event.datetime().replace(tzinfo=dt.timezone.utc).timestamp()
            station.date = setting + ephem.second
    except (ValueError, RuntimeError):
        pass
    finally:
        station.date = now
    return None


class PassTracker:
    def __init__(self, norad):
        self.norad = norad
        self.station = observer()
        self.satellite = None
        self.error = "WAITING FOR CELESTRAK TLE"
        self.worker = None
        self.refresh_at = 0
        self.prediction_at = 0
        self.above_horizon = None
        self.event_at = None

    def refresh(self):
        try:
            self.satellite = load_tle(self.norad)
        except ValueError as error:
            self.error = str(error)

    def current(self):
        clock = time.monotonic()
        if clock >= self.refresh_at and (self.worker is None or not self.worker.is_alive()):
            self.worker = threading.Thread(target=self.refresh, daemon=True)
            self.worker.start()
            self.refresh_at = clock + (3600 if self.satellite is not None else 60)

        satellite = self.satellite
        if satellite is None or abs(ephem.now() - satellite._epoch) > 7:
            return {"error": self.error if satellite is None else "TLE EPOCH STALE"}

        self.station.date = ephem.now()
        satellite.compute(self.station)
        az, el = math.degrees(satellite.az), math.degrees(satellite.alt)
        above_horizon = el > 0
        if clock >= self.prediction_at or above_horizon != self.above_horizon:
            self.event_at = next_event(self.station, satellite, above_horizon)
            self.prediction_at = clock + 30
            self.above_horizon = above_horizon
        return dict(name=satellite.name, norad=self.norad, az=az, el=el,
                    event="LOS" if above_horizon else "AOS", event_at=self.event_at)
