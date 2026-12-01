"""Polar projection of the DSN sites and their current dish pointing."""

import math

import ephem

from dsn_poller import live_feed
from shared.hud import panel

SITES = {
    "gdscc": ("G", "Goldstone", 35.425, -116.889),
    "mdscc": ("M", "Madrid", 40.427, -4.25),
    "cdscc": ("C", "Canberra", -35.402, 148.982),
}


def position(angle, radius):
    return round(16 + radius * math.cos(angle)), round(4 - radius / 2 * math.sin(angle))


def sightline(canvas, angle, latitude, dish):
    if dish["az"] is None or dish["el"] is None:
        return
    az, el = map(math.radians, (dish["az"], dish["el"]))
    east = math.cos(el) * math.sin(az)
    north = math.cos(el) * math.cos(az)
    up = math.sin(el)
    radial = up * math.cos(latitude) - north * math.sin(latitude)
    dx = radial * math.cos(angle) - east * math.sin(angle)
    dy = radial * math.sin(angle) + east * math.cos(angle)
    x0 = 16 + 8 * math.cos(latitude) * math.cos(angle)
    y0 = 4 - 4 * math.cos(latitude) * math.sin(angle)
    for step in range(1, 8):
        x = round(x0 + dx * step)
        y = round(y0 - dy * step / 2)
        if 0 <= y < len(canvas) and canvas[y][x] == " ":
            canvas[y][x] = ":"


def lines():
    earth = ephem.Observer()
    earth.date = ephem.now()
    sidereal = float(earth.sidereal_time())
    feed = live_feed()
    canvas = [[" "] * 33 for _ in range(9)]
    for deg in range(0, 360, 10):
        x, y = position(math.radians(deg), 8)
        canvas[y][x] = "."
    canvas[4][16] = "+"
    canvas[4][25] = ">"
    stations = feed.get("stations", {})
    details = []
    markers = []
    for key, (label, name, lat, lon) in SITES.items():
        angle = sidereal + math.radians(lon)
        latitude = math.radians(lat)
        x, y = position(angle, 8 * math.cos(latitude))
        markers.append((x, y, label))
        active = [dish for dish in stations.get(key, {}).get("dishes", []) if dish["targets"]]
        details.append(f"{label} {name}  {len(active)} active" if key in stations else f"{label} {name}  --")
        for dish in active:
            sightline(canvas, angle, latitude, dish)
            pointing = (f"AZ {dish['az']:05.1f} EL {dish['el']:+05.1f}"
                        if dish["az"] is not None and dish["el"] is not None else "AZ/EL unavailable")
            details.append(f"  {dish['name']} {pointing} {','.join(dish['targets'])}")
    for x, y, label in markers:
        canvas[y][x] = label
    return ["".join(row).rstrip() for row in canvas] + [
        f"GMST {sidereal * 12 / math.pi:.2f} h  > RA 0h  : LOS",
    ] + ([feed["error"]] if "error" in feed else []) + details


if __name__ == "__main__":
    panel("// DSN NOW / EARTH VECTOR", lines)
