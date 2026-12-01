"""Current station and debris positions and predicted orbital paths."""
import math
import threading
import time

import ephem

from shared.celestrak import TTL, catalog, satellite as gp_satellite

from shared.ephem_utils import PassTracker, pass_lines
from shared.hud import panel
from shared.render3d import earth, sky_dome

RADIUS = 6371


def footprint(lat, lon, altitude):
    lat, lon = map(math.radians, (lat, lon))
    arc = math.acos(RADIUS/(RADIUS+altitude))
    for angle in range(0,361,6):
        bearing = math.radians(angle)
        b = math.asin(math.sin(lat)*math.cos(arc)+math.cos(lat)*math.sin(arc)*math.cos(bearing))
        a = lon+math.atan2(math.sin(bearing)*math.sin(arc)*math.cos(lat),
                           math.cos(arc)-math.sin(lat)*math.sin(b))
        yield math.degrees(a),math.degrees(b)


class Deck:
    def __init__(self):
        self.stations = [PassTracker(25544),PassTracker(48274)]
        self.debris = {}
        self.notice = {}
        self.paths = {}

    def catalogs(self):
        while True:
            for group in ("cosmos-2251-debris", "fengyun-1c-debris"):
                try:
                    selected = []
                    for row in catalog(group=group):
                        if "DEB" not in row.get("OBJECT_NAME", ""):
                            continue
                        try:
                            satellite = gp_satellite(row)
                            tracker = PassTracker(int(row["NORAD_CAT_ID"]), satellite=satellite)
                        except (KeyError, TypeError, ValueError):
                            continue
                        selected.append(tracker)
                        if len(selected) == 3:
                            break
                    self.debris[group] = selected
                    self.notice[group] = f"{group} / {len(selected)} sampled"
                except (OSError, ValueError) as error:
                    self.notice[group] = f"{group} unavailable: {error}"
            time.sleep(TTL)

    def lines(self):
        globe = earth()
        details,sky = [],[]
        trackers = self.stations + [t for group in self.debris.copy().values() for t in group]
        for tracker in trackers:
            data = tracker.current()
            if "error" in data:
                details.append(f"{tracker.norad}  {data['error']}")
                continue
            sky.append((data["az"],data["el"]))
            altitude = data["altitude_km"]
            scale = 1+altitude/RADIUS
            point = globe.project(data["lon"],data["lat"],scale)
            if point:
                globe.canvas.circle(*point,1.3)
            if tracker in self.stations and altitude > 0:
                outline = list(footprint(data["lat"], data["lon"], altitude))
                globe.path(outline)
                if point:
                    for coordinates in outline[::15]:
                        edge = globe.project(*coordinates)
                        if edge:
                            globe.canvas.line(*point, *edge)
            sat = tracker.satellite.copy()
            bucket = int(time.time()/60)
            key = tracker.norad
            if self.paths.get(key,(None,))[0] != bucket:
                path = []
                epoch = ephem.now()
                for i in range(61):
                    try:
                        sat.compute(epoch+i/(60*sat._n))
                    except (ValueError, RuntimeError):
                        break
                    path.append((math.degrees(sat.sublong),math.degrees(sat.sublat),1+sat.elevation/6371000))
                self.paths[key] = bucket,path
            globe.path(self.paths[key][1])
            visibility = "VISIBLE" if data["el"] > 0 else "OCCLUDED"
            details.append(f"{data['name']}  EL {data['el']:+.1f}°  {visibility}  {pass_lines(data)[-1]}")
        return [*globe.canvas.rows(), *details,*self.notice.copy().values(),
                "Sky above QTH / north up",*sky_dome(sky)]


if __name__ == "__main__":
    deck = Deck()
    threading.Thread(target=deck.catalogs,daemon=True).start()
    panel("// CONJUNCTION / STATIONS AND DEBRIS",deck.lines)
