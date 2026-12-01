"""Project DSN sites and active line-of-sight vectors onto the rotating globe."""
import math

from dsn_poller import live_feed
from shared.hud import panel
from shared.render3d import earth

SITES = {"gdscc": ("Goldstone",35.425,-116.889), "mdscc": ("Madrid",40.427,-4.25),
         "cdscc": ("Canberra",-35.402,148.982)}


def lines():
    globe = earth()
    feed = live_feed()
    details = []
    for key,(name,lat,lon) in SITES.items():
        p = globe.project(lon,lat)
        if p:
            globe.canvas.circle(*p,1.3)
        station = feed.get("stations",{}).get(key)
        active = [d for d in station["dishes"] if d["targets"]] if station else []
        details.append(f"{name}  {len(active) if station else '--'} active")
        for dish in active:
            details.append(f"  {dish['name']}  {', '.join(dish['targets'])}")
            if p and dish["az"] is not None and dish["el"] is not None:
                az,el,b,l = map(math.radians,(dish["az"],dish["el"],lat,lon-globe.center))
                north = math.cos(az)*math.cos(el)
                east = math.sin(az)*math.cos(el)
                up = math.sin(el)
                dx = east*math.cos(l)+(up*math.cos(b)-north*math.sin(b))*math.sin(l)
                dy = north*math.cos(b)+up*math.sin(b)
                globe.canvas.line(*p,p[0]+7*dx,p[1]-7*dy)
            if dish["az"] is not None and dish["el"] is not None:
                details.append(f"    AZ {dish['az']:.1f}°  EL {dish['el']:.1f}°")
    return [*globe.canvas.rows(), *([feed["error"]] if "error" in feed else []), *details]


if __name__ == "__main__":
    panel("// DSN NOW / EARTH VECTOR",lines)
