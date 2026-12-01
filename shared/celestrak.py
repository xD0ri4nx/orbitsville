"""Shared CelesTrak GP cache and adapter for PyEphem's TLE interface."""

import csv
import datetime as dt
import fcntl
import json
import sys
import time

import ephem
import requests

from shared.paths import cache_dir, write_json

URL = "https://celestrak.org/NORAD/elements/gp.php"
TTL = 7200


def read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def catalog(*, norad=None, group=None):
    key, value = ("CATNR", norad) if group is None else ("GROUP", group)
    directory = cache_dir()
    path = directory / f"gp-{key}-{value}.json"
    cooldown = directory / "gp-cooldown.json"
    with (directory / "gp.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cached = read(path)
        now = time.time()
        rows = cached.get("rows", [])
        if rows and 0 <= now - cached["fetched"] < TTL:
            return rows
        if now < max(read(cooldown).get("until", 0), cached.get("retry_at", 0)):
            if rows:
                return rows
            raise ValueError(f"CelesTrak retry deferred for {value}")

        try:
            response = requests.get(URL, params={key: value, "FORMAT": "csv"},
                                    headers={"Accept-Encoding": "gzip"}, timeout=10)
            response.raise_for_status()
            fresh = list(csv.DictReader(response.text.lstrip("\ufeff").splitlines()))
            if not fresh or not all(row.get("NORAD_CAT_ID") and row.get("EPOCH") for row in fresh):
                raise ValueError("Invalid or empty GP catalog")
            write_json(path, {"fetched": time.time(), "rows": fresh})
            return fresh
        except (requests.RequestException, ValueError) as error:
            status = getattr(getattr(error, "response", None), "status_code", None)
            if status in (403, 429):
                write_json(cooldown, {"until": time.time() + 3600})
            else:
                write_json(path, {**cached, "retry_at": time.time() + 300})
            print(f"[WARN] CelesTrak {value}: {error}", file=sys.stderr)
            if rows:
                return rows
            raise ValueError(f"CelesTrak GP unavailable for {value}: {error}") from error


def tle_exponent(value):
    mantissa, exponent = f"{float(value):.4e}".split("e")
    digits = mantissa.lstrip("-").replace(".", "")
    return f"{'-' if mantissa.startswith('-') else ' '}{digits}{int(exponent) + 1:+d}"


def checksummed(line):
    if len(line) != 68 or not line.isascii():
        raise ValueError("GP elements exceed PyEphem's TLE field limits")
    return line + str(sum(int(c) if c.isdigit() else c == "-" for c in line) % 10)


def satellite(row):
    """Adapt GP CSV fields into PyEphem's fixed-width orbital element input."""
    norad = int(row["NORAD_CAT_ID"])
    if not 0 < norad < 100000:
        raise ValueError("Catalog ID exceeds PyEphem's TLE field limits")
    epoch = dt.datetime.fromisoformat(row["EPOCH"])
    day = 1 + (epoch - epoch.replace(month=1, day=1, hour=0, minute=0,
                                    second=0, microsecond=0)).total_seconds() / 86400
    designator = row.get("OBJECT_ID") or ""
    if designator:
        designator = designator[2:].replace("-", "")
    motion_dot = f"{float(row['MEAN_MOTION_DOT']): .8f}".replace("0.", ".", 1)
    line1 = (
        f"1 {norad:05d}{row['CLASSIFICATION_TYPE']} {designator:<8} {epoch:%y}{day:012.8f}"
        f" {motion_dot} {tle_exponent(row['MEAN_MOTION_DDOT'])} {tle_exponent(row['BSTAR'])}"
        f" {int(row['EPHEMERIS_TYPE'])} {int(row['ELEMENT_SET_NO']):4d}"
    )
    eccentricity = round(float(row["ECCENTRICITY"]) * 10**7)
    line2 = (
        f"2 {norad:05d} {float(row['INCLINATION']):8.4f} {float(row['RA_OF_ASC_NODE']):8.4f}"
        f" {eccentricity:07d} {float(row['ARG_OF_PERICENTER']):8.4f}"
        f" {float(row['MEAN_ANOMALY']):8.4f} {float(row['MEAN_MOTION']):11.8f}"
        f"{int(row['REV_AT_EPOCH']):5d}"
    )
    result = ephem.readtle(row["OBJECT_NAME"], checksummed(line1), checksummed(line2))
    if abs(ephem.now() - result._epoch) > 7:
        raise ValueError("Orbital epoch is more than seven days from current UTC")
    return result
