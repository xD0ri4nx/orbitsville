"""Orthographic projections. Geographic angles are degrees, east positive."""
import math

import ephem

from shared.canvas import BrailleCanvas

# Generalized continental outlines in longitude, latitude.
COASTS = [
    [(-168,66),(-145,60),(-125,49),(-117,32),(-105,21),(-80,9),(-87,22),(-81,25),(-66,45),(-54,51),(-82,71),(-145,70),(-168,66)],
    [(-81,10),(-78,-10),(-71,-18),(-75,-46),(-66,-55),(-59,-39),(-50,-29),(-35,-6),(-51,4),(-67,11),(-81,10)],
    [(-17,15),(-10,30),(10,37),(32,31),(44,12),(51,11),(40,-16),(20,-35),(12,-18),(9,3),(-17,15)],
    [(-10,36),(-5,48),(10,56),(26,71),(65,69),(105,77),(180,66),(160,57),(135,43),(119,25),(105,10),(95,17),(80,8),(68,24),(55,25),(45,12),(35,30),(-10,36)],
    [(113,-22),(130,-12),(142,-11),(153,-28),(146,-39),(129,-32),(115,-35),(113,-22)],
    [(-52,60),(-42,65),(-20,80),(-40,84),(-65,76),(-52,60)],
]


class Globe:
    def __init__(self, width=36, height=12, center=0, margin=0.82):
        self.canvas = BrailleCanvas(width,height)
        self.x, self.y = (self.canvas.width-1)/2, (self.canvas.height-1)/2
        self.r = min(self.x,self.y)*margin
        self.center = center
        self.canvas.circle(self.x,self.y,self.r)

    def project(self, lon, lat, scale=1):
        a,b = map(math.radians,(lon-self.center,lat))
        depth = scale*math.cos(b)*math.cos(a)
        x = scale*math.cos(b)*math.sin(a)
        y = scale*math.sin(b)
        if depth >= -1e-8 or x*x+y*y > 1.0001:
            return self.x+self.r*x,self.y-self.r*y

    def path(self, points):
        previous = None
        for coords in points:
            point = self.project(*coords)
            if point and previous:
                self.canvas.line(*previous,*point)
            previous = point

    def grid(self):
        for lat in (-60,-30,0,30,60):
            self.path([(lon,lat) for lon in range(-180,181,4)])
        for lon in range(-180,180,30):
            self.path([(lon,lat) for lat in range(-90,91,4)])


def earth(date=None):
    observer = ephem.Observer()
    observer.date = date or ephem.now()
    gmst = math.degrees(observer.sidereal_time())
    sun = ephem.Sun(observer.date)
    globe = Globe(center=-gmst)
    for coast in COASTS:
        globe.path(coast)
    # Great circle perpendicular to the subsolar vector.
    subsolar = math.degrees(sun.ra)-gmst
    decl = float(sun.dec)
    points = []
    for deg in range(361):
        t = math.radians(deg)
        lon = math.atan2(math.cos(t), -math.sin(decl)*math.sin(t))
        lat = math.asin(math.cos(decl)*math.sin(t))
        points.append((subsolar+math.degrees(lon), math.degrees(lat)))
    globe.path(points)
    return globe


def moon(illumination, limb_angle, libration):
    """North-up disk with celestial east left, lit toward the Sun."""
    globe = Globe(center=libration)
    globe.grid()
    sun_x, sun_y = -math.sin(limb_angle), -math.cos(limb_angle)
    phase_cos = 2 * illumination - 1
    phase_sin = math.sqrt(max(0, 1 - phase_cos**2))
    radius = int(globe.r)
    for y in range(-radius, radius+1):
        chord = math.sqrt(globe.r**2 - y*y)
        x = -phase_cos * chord
        globe.canvas.dot(globe.x + x*sun_x - y*sun_y, globe.y + x*sun_y + y*sun_x)
    for y in range(-radius, radius+1, 3):
        for x in range(-radius, radius+1, 3):
            depth_sq = globe.r**2 - x*x - y*y
            if depth_sq >= 0 and phase_sin*(x*sun_x+y*sun_y) + phase_cos*math.sqrt(depth_sq) > 0:
                globe.canvas.dot(globe.x+x, globe.y+y)
    return globe.canvas.rows()


def sky_dome(targets):
    globe = Globe(24,8)
    for az,el in targets:
        if el >= 0:
            radius = globe.r*(1-el/90)
            angle = math.radians(az)
            globe.canvas.circle(globe.x+radius*math.sin(angle),globe.y-radius*math.cos(angle),1)
    return globe.canvas.rows()
