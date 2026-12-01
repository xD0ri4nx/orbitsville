import math
import re

from shared.ephem_utils import DWINGELOO


def grid_bearing(message):
    match = re.search(r"\b([A-R]{2})(\d{2})([A-X]{2})?\b", message.upper())
    if not match or match[0] == "RR73":
        return ""
    field,digits,sub = match.groups()
    lon = -180 + 20*(ord(field[0])-65) + 2*int(digits[0])
    lat = -90 + 10*(ord(field[1])-65) + int(digits[1])
    lon += (ord(sub[0])-65+0.5)/12 if sub else 1
    lat += (ord(sub[1])-65+0.5)/24 if sub else 0.5
    start,end,delta = map(math.radians,(DWINGELOO[0],lat,lon-DWINGELOO[1]))
    y = math.sin(delta)*math.cos(end)
    x = math.cos(start)*math.sin(end)-math.sin(start)*math.cos(end)*math.cos(delta)
    dot = math.sin(start)*math.sin(end)+math.cos(start)*math.cos(end)*math.cos(delta)
    distance = 6371*math.atan2(math.hypot(x,y),dot)
    return f"  {match[0]} {distance:.0f} km / {math.degrees(math.atan2(y,x))%360:.0f}°"
