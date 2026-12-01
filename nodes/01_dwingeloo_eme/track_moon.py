#!/usr/bin/env python3
"""Publish the Dwingeloo topocentric lunar ephemeris once per second."""

import math
import time

import ephem

from shared.ephem_utils import DWINGELOO, light_round_trip, observer
from shared.hud import panel
from shared.paths import cache_dir, write_json

AU_KM = 149597870.7


def main():
    station = observer(DWINGELOO)
    moon = ephem.Moon()
    path = cache_dir() / "luna_ephem.json"

    def lines():
        station.date = ephem.now()
        moon.compute(station)
        az, el = math.degrees(moon.az), math.degrees(moon.alt)
        distance = moon.earth_distance * AU_KM
        delay = light_round_trip(distance)
        write_json(path, dict(updated=time.time(), az=az, el=el, dist_km=distance,
                              rtt_sec=delay, in_beam=el > 0))

        return [
            "CAMRAS  52.812° N  6.396° E",
            f"UTC   {station.date}",
            f"AZ    {az:06.2f}°",
            f"EL    {el:+06.2f}°",
            f"RANGE {distance:,.0f} km",
            f"RTT   {delay:.3f} s",
            "ABOVE HORIZON" if el > 0 else "OCCLUDED",
        ]

    panel("// CELESTIAL TARGET TRACKER / LUNA", lines)


if __name__ == "__main__":
    main()
