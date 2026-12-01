"""Poll the NASA/JPL DSN Now XML feed and publish station/link snapshots."""

import fcntl
import math
import time
import xml.etree.ElementTree as ET

import requests

from shared.paths import cache_dir, read_snapshot, write_json

URL = "https://eyes.nasa.gov/dsn/data/dsn.xml"
SNAPSHOT = "dsn.json"


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def parse_feed(xml):
    root = ET.fromstring(xml)
    stations, links = {}, []
    station = None
    for element in root:
        if element.tag == "station":
            station = stations.setdefault(element.attrib["name"], {
                "name": element.attrib["friendlyName"],
                "dishes": [],
            })
        elif element.tag == "dish" and station is not None:
            dish = {
                "name": element.attrib["name"],
                "az": number(element.get("azimuthAngle")),
                "el": number(element.get("elevationAngle")),
                "targets": [],
            }
            station["dishes"].append(dish)
            targets = {target.get("name"): target for target in element.findall("target")}
            for signal in element:
                if signal.tag not in ("upSignal", "downSignal") or signal.get("active") != "true":
                    continue
                name = signal.get("spacecraft", "?")
                if name not in dish["targets"]:
                    dish["targets"].append(name)
                target = targets.get(name)
                rtlt = number(target.get("rtlt")) if target is not None else None
                links.append({
                    "station": station["name"], "dish": dish["name"], "target": name,
                    "direction": "UP" if signal.tag == "upSignal" else "DN",
                    "band": signal.get("band", "?"), "frequency": number(signal.get("frequency")),
                    "power": number(signal.get("power")), "rate": number(signal.get("dataRate")),
                    "snr": number(signal.get("snr") or signal.get("SNR")),
                    "rtlt": rtlt if rtlt is not None and rtlt >= 0 else None,
                })
    if not stations:
        raise ValueError("DSN feed contains no stations")
    timestamp = float(root.findtext("timestamp")) / 1000
    if not math.isfinite(timestamp):
        raise ValueError("DSN feed contains an invalid timestamp")
    return {"stations": stations, "links": links, "timestamp": timestamp}


def poll():
    directory = cache_dir()
    with requests.Session() as session:
        while True:
            with (directory / "dsn.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                data = read_snapshot(SNAPSHOT, 5, directory)
                if "updated" not in data:
                    try:
                        response = session.get(URL, params={"r": int(time.time())}, timeout=10)
                        response.raise_for_status()
                        data = parse_feed(response.content)
                    except (requests.RequestException, ET.ParseError, KeyError, TypeError, ValueError) as error:
                        data = {"error": f"DSN FEED UNAVAILABLE  {error}"}
                    data["updated"] = time.time()
                    write_json(directory / SNAPSHOT, data)
            time.sleep(max(0.1, data["updated"] + 5 - time.time()))


def live_feed():
    data = read_snapshot(SNAPSHOT, 30, cache_dir())
    if "timestamp" in data and abs(time.time() - data["timestamp"]) > 120:
        return {"error": "DSN FEED STALE"}
    return data


if __name__ == "__main__":
    poll()
