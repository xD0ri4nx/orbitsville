"""Dwingeloo EME path estimates from the topocentric lunar ephemeris."""
import math
import time

import ephem

from shared.bus import emit
from shared.ephem_utils import DWINGELOO, light_round_trip, observer
from shared.hud import panel
from shared.paths import cache_dir, write_json

AU_KM = 149597870.7
WAVELENGTH = 299792458 / 432065000
RADIUS_M = 1737400


def main():
    station = observer(DWINGELOO)
    def lines():
        now = ephem.now()
        station.date = now-30*ephem.second
        before = ephem.Moon(station)
        station.date = now+30*ephem.second
        after = ephem.Moon(station)
        station.date = now
        moon = ephem.Moon(station)
        az,el = map(math.degrees,(moon.az,moon.alt))
        distance = moon.earth_distance*AU_KM
        velocity = (after.earth_distance-before.earth_distance)*AU_KM*1000/60
        doppler = -2*velocity/WAVELENGTH
        # Monostatic radar equation, lunar cross-section = 7% of projected disk.
        cross_section = 0.07*math.pi*RADIUS_M**2
        loss = 10*math.log10((4*math.pi)**3*(distance*1000)**4/(WAVELENGTH**2*cross_section))
        angular_rate = math.hypot((after.libration_long-before.libration_long)*math.cos(moon.libration_lat),
                                  after.libration_lat-before.libration_lat)/60
        spread = 4*RADIUS_M*angular_rate/WAVELENGTH
        sun = ephem.Sun(station)
        delta_ra = sun.ra - moon.ra
        limb_angle = math.atan2(math.cos(sun.dec) * math.sin(delta_ra),
                                math.sin(sun.dec) * math.cos(moon.dec)
                                - math.cos(sun.dec) * math.sin(moon.dec) * math.cos(delta_ra))
        data = dict(updated=time.time(), az=az, el=el, dist_km=distance,
                    rtt_sec=light_round_trip(distance), in_beam=el>0,
                    illumination=moon.moon_phase, limb_angle=limb_angle,
                    libration=math.degrees(moon.libration_long))
        emit("moon", **data)
        write_json(cache_dir()/"luna_ephem.json", data)
        return ["CAMRAS  52.812° N  6.396° E", f"UTC   {now}",
                f"AZ {az:.2f}°  EL {el:+.2f}°", f"Range {distance:,.0f} km",
                f"RTT {data['rtt_sec']:.3f} s   Doppler {doppler:+.1f} Hz",
                f"EME path loss {loss:.1f} dB",
                f"Libration spread (geocentric est.) {spread:.1f} Hz",
                "Galactic plane / elevated sky noise" if abs(math.degrees(ephem.Galactic(moon).lat))<10
                else "Outside galactic plane", "ABOVE HORIZON" if el>0 else "OCCLUDED"]
    panel("// LUNA / LINK BUDGET",lines)


if __name__ == "__main__":
    main()
